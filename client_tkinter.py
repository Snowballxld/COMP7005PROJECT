import tkinter as tk
import re
import os

LOG_FILE = "client.log"
UPDATE_INTERVAL_MS = 500

# Regex patterns
PATTERN_SENT_0 = re.compile(
    r"INFO - Message SENT \(Seq:\s*(\d+),\s*Retries:\s*0\)\."
)

PATTERN_ACK = re.compile(
    r"INFO - ACK RECEIVED \(Seq:\s*(\d+)\)\."
)

PATTERN_RETRANS = re.compile(
    r"Message SENT \(Seq:\s*(\d+),\s*Retries:\s*([1-9]\d*)\)\."
)

PATTERN_LOST = re.compile(
    r"ERROR - Failed to deliver message Seq\s+(\d+)"
)

# GUI
class LogMonitor:
    def __init__(self, root):
        self.root = root
        root.title("Client Log Monitor")

        self.msg_attempted = 0
        self.msg_ack = 0
        self.msg_retrans = 0
        self.msg_lost = 0

        # UI labels
        tk.Label(root, text="Messages Attempted:", font=("Arial", 12)).grid(row=0, column=0, sticky="w")
        tk.Label(root, text="Messages Acknowledged:", font=("Arial", 12)).grid(row=1, column=0, sticky="w")
        tk.Label(root, text="Total Retransmissions:", font=("Arial", 12)).grid(row=2, column=0, sticky="w")
        tk.Label(root, text="Messages Lost:", font=("Arial", 12)).grid(row=3, column=0, sticky="w")

        self.lbl_attempted = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_attempted.grid(row=0, column=1)

        self.lbl_ack = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_ack.grid(row=1, column=1)

        self.lbl_retrans = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_retrans.grid(row=2, column=1)

        self.lbl_lost = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_lost.grid(row=3, column=1)

        self.last_size = 0
        self.update_loop()

    # Read only appended content to avoid double counting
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

            # Count attempted messages
            if PATTERN_SENT_0.search(line):
                self.msg_attempted += 1
                self.lbl_attempted.config(text=str(self.msg_attempted))

            # Count acknowledgements
            if PATTERN_ACK.search(line):
                self.msg_ack += 1
                self.lbl_ack.config(text=str(self.msg_ack))

            # Count retransmissions
            m = PATTERN_RETRANS.search(line)
            if m:
                retries = int(m.group(1))
                self.msg_retrans += 1
                self.lbl_retrans.config(text=str(self.msg_retrans))

            # Count lost messages
            if PATTERN_LOST.search(line):
                self.msg_lost += 1
                self.lbl_lost.config(text=str(self.msg_lost))

        self.root.after(UPDATE_INTERVAL_MS, self.update_loop)


if __name__ == "__main__":
    root = tk.Tk()
    app = LogMonitor(root)
    root.mainloop()
