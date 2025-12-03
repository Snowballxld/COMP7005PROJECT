import socket
import argparse
import sys
import struct
import logging
import signal
from typing import Tuple

# Constants
HEADER_FORMAT = '!I B H'
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
MAX_PAYLOAD_SIZE = 1024
MAX_PACKET_SIZE = HEADER_SIZE + MAX_PAYLOAD_SIZE
MSG_TYPE_DATA = 0
MSG_TYPE_ACK = 1

# Global State
expected_seq_num = 0

# Handle program interrupt
def signal_handler(sig, frame, logger, sock):
    logger.info("Interrupt received. Shutting down gracefully...")
    
    if sock:
        sock.close()
    
    sys.exit(0)

# Logging setup
def setup_logging(program_name, log_file):
    logger = logging.getLogger(program_name)
    logger.setLevel(logging.DEBUG)
    
    file_handler = logging.FileHandler(log_file)
    file_handler.setLevel(logging.INFO)
    file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_formatter)
    
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.DEBUG)
    console_formatter = logging.Formatter('[%(name)s] %(levelname)s: %(message)s')
    console_handler.setFormatter(console_formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger

# Unpacks the sequence number, type, and payload from a packet
def parse_packet(packet):
    if len(packet) < HEADER_SIZE:
        raise ValueError("Packet too short to contain header.")
    
    seq_num, msg_type, payload_len = struct.unpack(HEADER_FORMAT, packet[:HEADER_SIZE])
    payload = packet[HEADER_SIZE:HEADER_SIZE + payload_len]
    return seq_num, msg_type, payload

# Argument Parsing 
def parse_args():
    parser = argparse.ArgumentParser(description="UDP Server.")
    parser.add_argument('--listen-ip', required=True, help="IP address to bind to.")
    parser.add_argument('--listen-port', required=True, type=int, help="UDP port to listen on.")
    parser.add_argument('--log-file', default='server.log', help="File to write logging output.")

    args = parser.parse_args()

    # Check for valid port number
    if not (1 <= args.listen_port <= 65535):
        parser.error(f"Target port must be between 1 and 65535. Received: {args.target_port}")

    try:
        # Test if valid IP
        socket.inet_pton(socket.AF_INET, args.listen_ip)
    except socket.error:
        parser.error(f"Target IP address format is invalid: {args.listen_ip}")

    return args

# Processes an incoming packet, checks sequence number, prints data, and sends ACK
def handle_packet(packet, client_addr, server_socket, logger):
    global expected_seq_num
    
    try:
        # Parse packet
        seq_num, msg_type, payload_bytes = parse_packet(packet)
        
        # Log receipt
        logger.info(f"Packet RECEIVED (Seq: {seq_num}, Type: {msg_type}) from {client_addr}.")

        # Check for duplicate/out-of-order packets
        ack_needed = False
        
        if seq_num < expected_seq_num:
            # Duplicate packet
            logger.warning(f"--- DUPLICATE detected (Seq: {seq_num}). Resending ACK. ---")
            # Still need to ACK to stop client's retransmission
            ack_needed = True 
        elif seq_num == expected_seq_num:
            # Valid message - print and update expected sequence number
            payload = payload_bytes.decode('utf-8', errors='ignore')
            print(f"[Client Message] Seq {seq_num}: {payload}") # Print to stdout
            logger.debug(f"+++ VALID message received. Payload printed to stdout. +++")
            expected_seq_num += 1
            ack_needed = True
        else:
            # Out-of-order message (seq_num > expected_seq_num). This server uses Stop-and-Wait,
            # so we acknowledge the received sequence number to prevent client timeout, but drop the data.
            logger.warning(f"*** OUT-OF-ORDER (Expected: {expected_seq_num}, Received: {seq_num}). Acknowledging current seq to prevent client timeout. ***")
            ack_needed = True

        # Send ACK
        if ack_needed:
            ack_packet = struct.pack(HEADER_FORMAT, seq_num, MSG_TYPE_ACK, 0)
            server_socket.sendto(ack_packet, client_addr)
            logger.info(f"ACK SENT (Seq: {seq_num}) to {client_addr}.")

    except Exception as e:
        logger.error(f"An unexpected error occurred during packet handling: {e}", exc_info=True)


# Main Logic
def main():
    args = parse_args()
    server_logger = setup_logging("SERVER", args.log_file)
    listen_addr = (args.listen_ip, args.listen_port)

    # Create and bind UDP socket    
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server_socket.bind(listen_addr)

    signal.signal(signal.SIGINT, lambda sig, frame: signal_handler(sig, frame, server_logger, server_socket))

    server_logger.info(f"Server listening on {listen_addr}")

    while True:
        try:
            # Receive message from client
            packet, client_addr = server_socket.recvfrom(MAX_PACKET_SIZE) 
            
            # Handle the received packet
            handle_packet(packet, client_addr, server_socket, server_logger)

        except socket.error as e:
            # This handles errors that occur during the recvfrom call
            server_logger.error(f"Socket error during receive: {e}")
            continue
        except Exception as e:
            # Catch all other unexpected errors in the main loop
            server_logger.error(f"An unexpected error occurred in the main loop: {e}", exc_info=True)
            continue

if __name__ == '__main__':
    main()