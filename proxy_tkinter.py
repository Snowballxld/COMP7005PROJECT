import tkinter as tk
import re
import os

LOG_FILE = "proxy.log"
UPDATE_INTERVAL_MS = 500

# Regex patterns
PATTERN_PACKET_DELAYED_CS = re.compile(
    r"INFO - Packet DELAYED \(C->S\)\."
)
PATTERN_PACKET_DELAYED_SC = re.compile(
    r"INFO - Packet DELAYED \(S->C\)\."
)

PATTERN_PACKET_DROPPED_CS = re.compile(
    r"INFO - Packet DROPPED \(C->S\)\. Drop chance:\s*(\d+)%\."
)
PATTERN_PACKET_DROPPED_SC = re.compile(
    r"INFO - Packet DROPPED \(S->C\)\. Drop chance:\s*(\d+)%\."
)

PATTERN_PACKET_FORWARDED_CS = re.compile(
    r"INFO - Packet FORWARDED \(C->S\)\."
)

PATTERN_PACKET_FORWARDED_SC = re.compile(
    r"INFO - Packet FORWARDED \(S->C\)\."
)

# GUI
class LogMonitor:
    def __init__(self, root):
        self.root = root
        root.title("Proxy Log Monitor")

        self.packets_processed = 0
        self.packets_delayed_cs = 0
        self.packets_delayed_sc = 0
        self.packets_dropped_cs = 0
        self.packets_dropped_sc = 0
        self.packets_forwarded_total = 0

        # UI LABELS
        tk.Label(root, text="Total Packets Processed:", font=("Arial", 12)).grid(row=0, column=0, sticky="w")
        
        # C->S Metrics
        tk.Label(root, text="C->S Delayed:", font=("Arial", 11)).grid(row=1, column=0, sticky="w", padx=10)
        tk.Label(root, text="C->S Dropped:", font=("Arial", 11)).grid(row=2, column=0, sticky="w", padx=10)
        
        # S->C Metrics
        tk.Label(root, text="S->C Delayed:", font=("Arial", 11)).grid(row=3, column=0, sticky="w", padx=10)
        tk.Label(root, text="S->C Dropped:", font=("Arial", 11)).grid(row=4, column=0, sticky="w", padx=10)
        
        tk.Label(root, text="Total Forwarded:", font=("Arial", 12)).grid(row=5, column=0, sticky="w")


        self.lbl_processed = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_processed.grid(row=0, column=1)

        self.lbl_delayed_cs = tk.Label(root, text="0", font=("Arial", 11, "bold"))
        self.lbl_delayed_cs.grid(row=1, column=1)

        self.lbl_dropped_cs = tk.Label(root, text="0", font=("Arial", 11, "bold"))
        self.lbl_dropped_cs.grid(row=2, column=1)
        
        self.lbl_delayed_sc = tk.Label(root, text="0", font=("Arial", 11, "bold"))
        self.lbl_delayed_sc.grid(row=3, column=1)
        
        self.lbl_dropped_sc = tk.Label(root, text="0", font=("Arial", 11, "bold"))
        self.lbl_dropped_sc.grid(row=4, column=1)

        self.lbl_forwarded_total = tk.Label(root, text="0", font=("Arial", 12, "bold"))
        self.lbl_forwarded_total.grid(row=5, column=1)

        self.last_size = 0
        self.update_loop()

    def read_new_lines(self):
        if not os.path.exists(LOG_FILE):
            return []
        
        current_size = os.path.getsize(LOG_FILE)
        
        if self.last_size == 0:
            self.last_size = current_size
            with open(LOG_FILE, "r") as f:
                return f.readlines()
        
        if current_size == self.last_size:
            return []
        
        with open(LOG_FILE, "r") as f:
            f.seek(self.last_size)
            new_lines = f.readlines()
            
        self.last_size = current_size
        return new_lines

    # Main update logic
    def update_loop(self):
        new_lines = self.read_new_lines()

        for line in new_lines:

            # 1. Count C->S Delayed packets
            if PATTERN_PACKET_DELAYED_CS.search(line):
                self.packets_delayed_cs += 1
                self.packets_processed += 1
                self.lbl_delayed_cs.config(text=str(self.packets_delayed_cs))

            # 2. Count S->C Delayed packets
            if PATTERN_PACKET_DELAYED_SC.search(line):
                self.packets_delayed_sc += 1
                self.packets_processed += 1
                self.lbl_delayed_sc.config(text=str(self.packets_delayed_sc))
            
            # 3. Count C->S Dropped packets
            if PATTERN_PACKET_DROPPED_CS.search(line):
                self.packets_dropped_cs += 1
                self.packets_processed += 1
                self.lbl_dropped_cs.config(text=str(self.packets_dropped_cs))

            # 4. Count S->C Dropped packets
            if PATTERN_PACKET_DROPPED_SC.search(line):
                self.packets_dropped_sc += 1
                self.packets_processed += 1
                self.lbl_dropped_sc.config(text=str(self.packets_dropped_sc))

            # 5. Count FORWARDED packets (C->S)
            if PATTERN_PACKET_FORWARDED_CS.search(line):
                self.packets_processed += 1
                self.packets_forwarded_total += 1
                
            # 6. Count FORWARDED packets (S->C)
            if PATTERN_PACKET_FORWARDED_SC.search(line):
                self.packets_processed += 1
                self.packets_forwarded_total += 1
            
            # Update Total Labels
            self.lbl_processed.config(text=str(self.packets_processed))
            self.lbl_forwarded_total.config(text=str(self.packets_forwarded_total))


        self.root.after(UPDATE_INTERVAL_MS, self.update_loop)


if __name__ == "__main__":
    root = tk.Tk()
    app = LogMonitor(root)
    root.mainloop()