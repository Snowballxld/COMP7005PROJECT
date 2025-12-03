import socket
import argparse
import sys
import struct
import logging
import signal
import select
from typing import Tuple

#Constants
HEADER_FORMAT = '!I B H'
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)
MAX_PAYLOAD_SIZE = 1024
MAX_PACKET_SIZE = HEADER_SIZE + MAX_PAYLOAD_SIZE
MSG_TYPE_DATA = 0
MSG_TYPE_ACK = 1

# Global State
next_seq_num = 0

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
    parser = argparse.ArgumentParser(description="Reliable UDP Client.")
    parser.add_argument('--target-ip', required=True, help="IP address of the server or proxy.")
    parser.add_argument('--target-port', required=True, type=int, help="Port number of the server or proxy.")
    parser.add_argument('--timeout', type=float, default=1.0, help="Timeout (in seconds) for waiting for acknowledgments.")
    parser.add_argument('--max-retries', type=int, default=5, help="Maximum number of retries per message.")
    parser.add_argument('--log-file', default='client.log', help="File to write logging output.")

    args = parser.parse_args()

    # Check for valid timeout time
    if args.timeout <= 0:
        parser.error(f"Timeout must be a positive value (seconds). Received: {args.timeout}")

    # Check for valid max retries
    if args.max_retries < 0:
        parser.error(f"Maximum retries cannot be negative. Received: {args.max_retries}")

    # Check for valid port number
    if not (1 <= args.target_port <= 65535):
        parser.error(f"Target port must be between 1 and 65535. Received: {args.target_port}")

    try:
        # Test if valid IP
        socket.inet_pton(socket.AF_INET, args.target_ip)
    except socket.error:
        parser.error(f"Target IP address format is invalid: {args.target_ip}")

    return args

# clears stale packets from buffer
def clear_buffer(sock: socket.socket, logger: logging.Logger):
    timeout = 0.001 
    
    # Check if the socket is immediately readable
    while True:
        # Use select to check if data is available for reading
        rlist, _, _ = select.select([sock], [], [], timeout)
        
        if rlist:
            try:
                # If readable, read the packet but discard the data
                sock.recvfrom(MAX_PACKET_SIZE)
                logger.debug("Cleared a stale packet from the receive buffer.")
            except socket.error:
                # Handle potential errors during a non-blocking read
                break
        else:
            # No more data immediately available, the buffer is clear
            break

# Creates and sends a data packet, waits for ACK, handles retransmissions
def send_message(client_socket, target_addr, message, max_retries, logger):
    global next_seq_num
    
    current_seq = next_seq_num
    payload_bytes = message.encode('utf-8')
    header = struct.pack(HEADER_FORMAT, current_seq, MSG_TYPE_DATA, len(payload_bytes))
    data_packet = header + payload_bytes
    
    retries = 0
    while retries <= max_retries:
        
        # 1. Send or Retransmit
        clear_buffer(client_socket, logger)
        client_socket.sendto(data_packet, target_addr)
        logger.info(f"Message SENT (Seq: {current_seq}, Retries: {retries}).")
        
        try:
            # 2. Wait for ACK with timeout
            ack_packet, _ = client_socket.recvfrom(MAX_PACKET_SIZE) 
            
            # 3. Parse and Validate ACK
            ack_seq, msg_type, _ = parse_packet(ack_packet)
            
            logger.info(f"ACK RECEIVED (Seq: {ack_seq}).")

            if msg_type == MSG_TYPE_ACK and ack_seq == current_seq:
                logger.debug(f"ACK matched for Seq: {current_seq}. Delivery successful.")
                next_seq_num += 1
                return True
            elif msg_type == MSG_TYPE_ACK:
                logger.warning(f"Unexpected ACK received (Expected: {current_seq}, Got: {ack_seq}).")
            else:
                logger.warning(f"Received non-ACK packet type ({msg_type}).")

        except socket.timeout:
            # 4. Handle Timeout and Retransmit
            retries += 1
            if retries <= max_retries:
                logger.warning(f"Timeout occurred (Seq: {current_seq}). Retrying... ({retries}/{max_retries})")
            
    # 5. Failure
    logger.error(f"Failed to deliver message Seq {current_seq} after {max_retries} retries.")
    return False

# Main Logic
def main():
    args = parse_args()
    client_logger = setup_logging("CLIENT", args.log_file)
    target_addr = (args.target_ip, args.target_port)

    # Create UDP socket
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client_socket.settimeout(args.timeout)

    signal.signal(signal.SIGINT, lambda sig, frame: signal_handler(sig, frame, client_logger, client_socket))

    client_logger.info(f"Client started. Targeting {target_addr} with T={args.timeout}s, R={args.max_retries}.")
    
    for line in sys.stdin:
        message = line.strip()
        if message:
            # Sends message and handles retransmission
            send_message(client_socket, target_addr, message, args.max_retries, client_logger)

    client_socket.close()

if __name__ == '__main__':
    main()