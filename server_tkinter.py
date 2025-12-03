import tkinter as tk
import re
import os

LOG_FILE = "server.log"
UPDATE_INTERVAL_MS = 500   

# Regex patterns
PATTERN_PACKET_RECEIVED = re.compile(
    r"INFO - Packet RECEIVED \(Seq:\s*\d+,\s*Type:\s*\d+\) from \('127\.0\.0\.1',\s*(\d+)\)\."
)

PATTERN_ACK_SENT = re.compile(
    r"INFO - ACK SENT \(Seq:\s*\d+\) to \('127\.0\.0\.1',\s*\d+\)\."
)

PATTERN_DUPLICATE_DETECTED = re.compile(
    r"WARNING - --- DUPLICATE detected \(Seq:\s*\d+\)\. Resending ACK\. ---"
)

# GUI
class LogMonitor:
    def __init__(self, root):
        self.root = root
        root.title("Server Log Monitor")

        self.packets_received = 0
        self.acks_sent = 0
        self.duplicates_detected = 0

        # UI labels
        tk.Label(root, text="Packets Received:", font=("Arial", 12)).grid(row=0, column=0, sticky="w")
        tk.Label(root, text="ACKs Sent:", font=("Arial", 12)).grid(row=1, column=0, sticky="w")
        tk.Label(root, text="Duplicate Packets:", font=("Arial", 12)).grid(row=2, column=0, sticky="w")

        self.lbl_received = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_received.grid(row=0, column=1)

        self.lbl_acks = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_acks.grid(row=1, column=1)

        self.lbl_duplicates = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_duplicates.grid(row=2, column=1)

        self.last_size = 0
        self.update_loop()


    def read_new_lines(self):
        if not os.path.exists(LOG_FILE):
            return []

        current_size = os.path.getsize(LOG_FILE)

        # First read
        if self.last_size == 0:
            self.last_size = current_size
            with open(LOG_FILE, "r") as f:
                return f.readlines()

        # No new data
        if current_size == self.last_size:
            return []

        # Read only the new portion of the log
        with open(LOG_FILE, "r") as f:
            f.seek(self.last_size)
            new_lines = f.readlines()

        self.last_size = current_size
        return new_lines


    # Main update logic
    def update_loop(self):
        new_lines = self.read_new_lines()

        for line in new_lines:
            
            # Count received packets and track unique clients
            m_recv = PATTERN_PACKET_RECEIVED.search(line)
            if m_recv:
                self.packets_received += 1
                self.lbl_received.config(text=str(self.packets_received))

            # Count sent ACKs
            if PATTERN_ACK_SENT.search(line):
                self.acks_sent += 1
                self.lbl_acks.config(text=str(self.acks_sent))

            # Count duplicate packets detected
            if PATTERN_DUPLICATE_DETECTED.search(line):
                self.duplicates_detected += 1
                self.lbl_duplicates.config(text=str(self.duplicates_detected))

        self.root.after(UPDATE_INTERVAL_MS, self.update_loop)


if __name__ == "__main__":
    root = tk.Tk()
    app = LogMonitor(root)
    root.mainloop()