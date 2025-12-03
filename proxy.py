import socket
import argparse
import sys
import logging
import random
import select
import signal
from datetime import datetime, timedelta
from typing import Tuple

# Constant
MAX_PACKET_SIZE = 2048

#Handle program interrupt
def signal_handler(sig, frame, logger, socks):
    logger.info("Interrupt received. Shutting down gracefully...")

    for sock in socks:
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

# An object to hold a packet waiting for their scheduled release time
class DelayedPacket:
    def __init__(self, data, target_addr, send_time, target_socket, direction):
        self.data = data
        self.target_addr = target_addr
        self.send_time = send_time
        self.target_socket = target_socket
        self.direction = direction

# Argument Parsing 
def parse_args():
    parser = argparse.ArgumentParser(description="Unreliable UDP Proxy Server.")
    parser.add_argument('--listen-ip', required=True, help="IP address to bind for client packets.")
    parser.add_argument('--listen-port', required=True, type=int, help="Port to listen on for client packets.")
    parser.add_argument('--target-ip', required=True, help="Server IP address to forward packets to.")
    parser.add_argument('--target-port', required=True, type=int, help="Server port number.")
    
    parser.add_argument('--client-drop', type=int, default=0, help="Drop chance (%%) for C->S packets.")
    parser.add_argument('--server-drop', type=int, default=0, help="Drop chance (%%) for S->C packets.")
    parser.add_argument('--client-delay', type=int, default=0, help="Delay chance (%%) for C->S packets.")
    parser.add_argument('--server-delay', type=int, default=0, help="Delay chance (%%) for S->C packets.")
    parser.add_argument('--client-delay-time-min', type=int, default=0, help="Minimum delay time (ms) for C->S packets.")
    parser.add_argument('--client-delay-time-max', type=int, default=0, help="Maximum delay time (ms) for C->S packets.")
    parser.add_argument('--server-delay-time-min', type=int, default=0, help="Minimum delay time (ms) for S->C packets.")
    parser.add_argument('--server-delay-time-max', type=int, default=0, help="Maximum delay time (ms) for S->C packets.")
    
    parser.add_argument('--log-file', default='proxy.log', help="File to write logging output.")

    args = parser.parse_args()

    # Helper to check if a value is within the 0-100% range
    def check_percentage(value, name):
        if not (0 <= value <= 100):
            parser.error(f"{name} must be a percentage between 0 and 100. Received: {value}")

    # Helper to check if a port is in the valid 1-65535 range
    def check_port(value, name):
        if not (1 <= value <= 65535):
            parser.error(f"{name} port must be between 1 and 65535. Received: {value}")

    # Helper to check if an IP address is valid
    def check_ip(value, name):
        try:
            socket.inet_pton(socket.AF_INET, value)
        except socket.error:
            parser.error(f"{name} address format is invalid: {value}")
    
    check_ip(args.listen_ip, "--listen-ip")
    check_port(args.listen_port, "--listen-port")
    check_ip(args.target_ip, "--target-ip")
    check_port(args.target_port, "--target-port")

    check_percentage(args.client_drop, "--client-drop")
    check_percentage(args.server_drop, "--server-drop")
    check_percentage(args.client_delay, "--client-delay")
    check_percentage(args.server_delay, "--server-delay")

    # Delay Time Range Validation (Min/Max and Non-negative)
    def check_delay_range(min_val, max_val, min_name, max_name):
        if min_val < 0 or max_val < 0:
            parser.error("Delay times cannot be negative.")
        if min_val > max_val:
            parser.error(f"Minimum delay time ({min_name}) cannot be greater than maximum delay time ({max_name}).")

    check_delay_range(
        args.client_delay_time_min, 
        args.client_delay_time_max, 
        "--client-delay-time-min", 
        "--client-delay-time-max"
    )
    check_delay_range(
        args.server_delay_time_min, 
        args.server_delay_time_max, 
        "--server-delay-time-min", 
        "--server-delay-time-max"
    )

    return args

# Processes incoming data from a socket, and then calls unreliability function
def process_packets(sock, proxy_logger, args, client_listener_sock, server_comm_sock, server_target_addr, client_addr_map, delayed_queue):
    try:
        data, addr = sock.recvfrom(MAX_PACKET_SIZE)
    except Exception as e:
        proxy_logger.error(f"Error receiving data: {e}")
        return

    is_client_to_server = (sock == client_listener_sock)
    
    # The target for forwarding is always the server's fixed address
    target = server_target_addr
    
    apply_unreliability(
        data, addr, target, is_client_to_server, args, proxy_logger, 
        client_listener_sock, server_comm_sock, client_addr_map, delayed_queue
    )

# Applies unreliability (drop/delay) to a packet
def apply_unreliability(data, source_addr, target_addr_override, is_client_to_server, args, proxy_logger, client_listener_sock, server_comm_sock, client_map, delayed_queue):
    
    # 1. Determine Configuration based on direction
    if is_client_to_server:
        # Client -> Server Path
        # Store client's source address for S->C response lookup
        client_map[target_addr_override] = source_addr 
        drop = args.client_drop
        delay = args.client_delay
        delay_min, delay_max = args.client_delay_time_min, args.client_delay_time_max
        forward_addr = target_addr_override
        forward_sock = server_comm_sock
        direction_str = "C->S"
    else:
        # Server -> Client Path (target_addr_override is the server's known address)
        # Lookup client's return address
        forward_addr = client_map.get(source_addr) 
        if not forward_addr:
            proxy_logger.warning("Received S->C packet, but client address is unknown. Dropping.")
            return
            
        drop = args.server_drop
        delay = args.server_delay
        delay_min, delay_max = args.server_delay_time_min, args.server_delay_time_max
        forward_sock = client_listener_sock
        direction_str = "S->C"

    # 2. Drop
    if random.randint(1, 100) <= drop:
        proxy_logger.info(f"Packet DROPPED ({direction_str}). Drop chance: {drop}%.")
        return

    # 3. Delay
    if random.randint(1, 100) <= delay:
        delay_ms = random.randint(delay_min, delay_max)
        send_time = datetime.now() + timedelta(milliseconds=delay_ms)
        
        # Queue the packet
        delayed_packet = DelayedPacket(data, forward_addr, send_time, forward_sock, direction_str)
        delayed_queue.append(delayed_packet)
        proxy_logger.info(f"Packet DELAYED ({direction_str}). Delay: {delay_ms}ms (Chance: {delay}%).")
        return
        
    # 4. Immediate Forward
    forward_sock.sendto(data, forward_addr)
    proxy_logger.info(f"Packet FORWARDED ({direction_str}).")
    
def main():
    args = parse_args()
    proxy_logger = setup_logging("PROXY", args.log_file)
    
    # Create and bind sockets
    client_listen_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client_listen_sock.bind((args.listen_ip, args.listen_port))
    server_comm_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) 
    
    sockets_to_close = [client_listen_sock, server_comm_sock]

    signal.signal(signal.SIGINT, lambda sig, frame: signal_handler(sig, frame, proxy_logger, sockets_to_close))

    server_target_addr = (args.target_ip, args.target_port)
    client_addr_map = {} 
    delayed_queue = []

    proxy_logger.info(f"Proxy started. Listening on {args.listen_port}, forwarding to {server_target_addr}.")
    
    while True:
        now = datetime.now()
        
        # Process Delayed Queue
        i = 0
        while i < len(delayed_queue):
            packet = delayed_queue[i]
            if now >= packet.send_time:
                try:
                    packet.target_socket.sendto(packet.data, packet.target_addr)
                    proxy_logger.debug(f"Released delayed packet ({packet.direction}).")
                except Exception as e:
                    proxy_logger.error(f"Error releasing packet: {e}")

                delayed_queue.pop(i)
            else:
                i += 1
        
        # Use select() to poll for incoming packets
        readable, _, _ = select.select(
            [client_listen_sock, server_comm_sock], [], [], 0.01 
        )
        
        # Process incoming packets (Delegated)
        for sock in readable:
            # Call the new function to handle all receiving and forwarding logic
            process_packets(
                sock, proxy_logger, args, client_listen_sock, 
                server_comm_sock, server_target_addr, client_addr_map, delayed_queue
            )

if __name__ == '__main__':
    main()
