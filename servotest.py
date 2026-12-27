import json
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import serial
from serial.tools import list_ports

# [cheesecake] settings
KEYS = ["LR", "UD", "TL", "BX", "TR", "BY"]
NAMES = {
    "LR": "Eyes left/right", "UD": "Eyes up/down", "TL": "Left eyelid",
    "BX": "Neck left/right", "TR": "Right eyelid", "BY": "Neck up/down",
}
BAUD = 115200
TICK_MS = 20                 # [cheesecake] poll + send period
CENTER_MS = 300              # [cheesecake] Center all glide time
LOG_LINES = 200
HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config.json"
PREFS = Path.home() / ".servotest.json"

# [cheesecake] calm dark palette
BG, PANEL, FG, MUTED, ACCENT = "#16181d", "#1f2229", "#e4e6eb", "#8b919c", "#4fb3bf"
OK, BAD = "#5cbf7a", "#d9675f"


def load_limits(path=CONFIG):
    # [cheesecake] lo/hi/center per servo from config.json, 0/180/90 if missing
    limits = {k: (0, 180, 90) for k in KEYS}
    try:
        servos = json.loads(Path(path).read_text())["servos"]
    except (OSError, ValueError, KeyError, TypeError):
        return limits, False
    if not isinstance(servos, dict):
        return limits, False
    for k in KEYS:
        s = servos.get(k) if isinstance(servos.get(k), dict) else {}
        lo, hi = s.get("lo", 0), s.get("hi", 180)
        if not (isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and 0 <= lo < hi <= 180):
            lo, hi = 0, 180
        c = s.get("center", 90)
        c = c if isinstance(c, (int, float)) else 90
        limits[k] = (lo, hi, min(max(c, lo), hi))
    return limits, True


def build_command(angles):
    return "cmd," + ",".join(str(int(round(angles[k]))) for k in KEYS)


def load_prefs():
    try:
        p = json.loads(PREFS.read_text())
        return p if isinstance(p, dict) else {}
    except (OSError, ValueError):
        return {}


def save_prefs(prefs):
    try:
        PREFS.write_text(json.dumps(prefs))
    except OSError:
        pass


def ease(t):
    return t * t * (3 - 2 * t)


class App:
    def __init__(self, root):
        self.root = root
        root.title("Servo Serial Test")
        root.configure(bg=BG)
        root.minsize(520, 0)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self.style()

        self.ser = None
        self.rx_buf = ""
        self.last_sent = None
        self.glide = None
        self.limits, cfg_ok = load_limits()
        self.prefs = load_prefs()
        self.vars = {k: tk.DoubleVar(value=self.limits[k][2]) for k in KEYS}
        self.out = tk.StringVar()
        self.status = tk.StringVar(value="Disconnected")

        # [cheesecake] top bar
        top = ttk.Frame(root, padding=(14, 12, 14, 6))
        top.pack(fill="x")
        self.dot = tk.Canvas(top, width=12, height=12, bg=BG, highlightthickness=0)
        self.dot_id = self.dot.create_oval(2, 2, 11, 11, fill=MUTED, outline="")
        self.dot.pack(side="left", padx=(0, 8))
        self.port = ttk.Combobox(top, width=16, postcommand=self.refresh_ports)
        self.port.pack(side="left")
        self.refresh_ports()
        self.conn_btn = ttk.Button(top, text="Connect", style="Accent.TButton", command=self.toggle)
        self.conn_btn.pack(side="left", padx=8)
        ttk.Button(top, text="Center all", command=self.center).pack(side="left")
        ttk.Label(top, textvariable=self.status, style="Muted.TLabel").pack(side="right")

        # [cheesecake] sliders
        card = ttk.Frame(root, style="Panel.TFrame", padding=14)
        card.pack(fill="x", padx=14, pady=6)
        card.columnconfigure(1, weight=1)
        self.readouts = {}
        for row, key in enumerate(KEYS):
            lo, hi, _ = self.limits[key]
            ttk.Label(card, text=NAMES[key], style="Panel.TLabel", width=16).grid(row=row, column=0, sticky="w", pady=5)
            ttk.Scale(card, from_=lo, to=hi, orient="horizontal", variable=self.vars[key]).grid(
                row=row, column=1, sticky="ew", padx=10)
            ro = ttk.Label(card, style="Value.TLabel", width=5, anchor="e")
            ro.grid(row=row, column=2, sticky="e")
            ttk.Label(card, text=key, style="Key.TLabel", width=3).grid(row=row, column=3, sticky="e", padx=(6, 0))
            self.readouts[key] = ro
        if not cfg_ok:
            ttk.Label(card, text="config.json not found: using 0 to 180 degrees, centre 90",
                      style="Warn.TLabel").grid(row=len(KEYS), column=0, columnspan=4, sticky="w", pady=(8, 0))

        # [cheesecake] sent line + board replies
        bottom = ttk.Frame(root, padding=(14, 6, 14, 14))
        bottom.pack(fill="both", expand=True)
        ttk.Label(bottom, text="Sent", style="Muted.TLabel").pack(anchor="w")
        ttk.Entry(bottom, textvariable=self.out, state="readonly", font=("Consolas", 10)).pack(fill="x", pady=(2, 10))
        ttk.Label(bottom, text="Board replies", style="Muted.TLabel").pack(anchor="w")
        self.log = tk.Text(bottom, height=7, state="disabled", bg=PANEL, fg=FG, insertbackground=FG,
                           relief="flat", font=("Consolas", 10), padx=8, pady=6, highlightthickness=0)
        self.log.pack(fill="both", expand=True, pady=(2, 0))

        self.update_readouts()
        self.tick()

    def style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, bordercolor=PANEL,
                    lightcolor=PANEL, darkcolor=PANEL, font=("Segoe UI", 10))
        s.configure("TFrame", background=BG)
        s.configure("Panel.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=FG)
        s.configure("Muted.TLabel", foreground=MUTED)
        s.configure("Panel.TLabel", background=PANEL)
        s.configure("Value.TLabel", background=PANEL, foreground=ACCENT, font=("Consolas", 11, "bold"))
        s.configure("Key.TLabel", background=PANEL, foreground=MUTED, font=("Consolas", 9))
        s.configure("Warn.TLabel", background=PANEL, foreground=BAD)
        s.configure("TButton", background=PANEL, foreground=FG, padding=(12, 5), borderwidth=0)
        s.map("TButton", background=[("active", "#2a2e37")])
        s.configure("Accent.TButton", background=ACCENT, foreground=BG)
        s.map("Accent.TButton", background=[("active", "#6cc6d0")])
        s.configure("Horizontal.TScale", background=ACCENT, troughcolor="#2a2e37", borderwidth=0)
        s.configure("TCombobox", arrowcolor=FG, padding=4)
        s.configure("TEntry", padding=4)

    def refresh_ports(self):
        ports = [p.device for p in list_ports.comports()]
        self.port.config(values=ports)
        want = self.prefs.get("port")
        if want in ports and self.port.get() not in ports:
            self.port.set(want)
        elif ports and self.port.get() not in ports:
            self.port.set(ports[0])

    def angles(self):
        return {k: v.get() for k, v in self.vars.items()}

    def update_readouts(self):
        for k, ro in self.readouts.items():
            ro.config(text=f"{round(self.vars[k].get())}°")

    def set_state(self, text, colour):
        self.status.set(text)
        self.dot.itemconfig(self.dot_id, fill=colour)

    def send(self, force=False):
        # [cheesecake] only sends when the angles change, so dragging can't flood the port
        cmd = build_command(self.angles())
        self.out.set(cmd)
        if not self.ser or (cmd == self.last_sent and not force):
            return
        try:
            self.ser.write((cmd + "\n").encode())
            self.last_sent = cmd
        except (serial.SerialException, OSError) as e:
            self.close(f"Write failed: {e}", BAD)

    def center(self):
        # [cheesecake] glide every slider to its centre instead of jumping
        start = self.angles()
        goal = {k: self.limits[k][2] for k in KEYS}
        self.glide = (start, goal, self.now())

    def now(self):
        return int(self.root.tk.call("clock", "milliseconds"))

    def step_glide(self):
        start, goal, t0 = self.glide
        t = min(1.0, (self.now() - t0) / CENTER_MS)
        for k in KEYS:
            self.vars[k].set(start[k] + (goal[k] - start[k]) * ease(t))
        if t >= 1.0:
            self.glide = None

    def toggle(self):
        if self.ser:
            self.close()
        else:
            self.connect()

    def connect(self):
        port = self.port.get()
        if not port:
            self.set_state("No serial port found", BAD)
            return
        try:
            self.ser = serial.Serial(port, BAUD, timeout=0)
        except (serial.SerialException, OSError) as e:
            self.set_state(f"Open failed: {e}", BAD)
            return
        self.prefs["port"] = port
        save_prefs(self.prefs)
        self.conn_btn.config(text="Disconnect")
        self.set_state(f"Connected: {port}", OK)
        self.send(force=True)

    def close(self, text="Disconnected", colour=MUTED):
        if self.ser:
            try:
                self.ser.close()
            except (serial.SerialException, OSError):
                pass
        self.ser = None
        self.last_sent = None
        self.conn_btn.config(text="Connect")
        self.set_state(text, colour)

    def read_board(self):
        try:
            waiting = self.ser.in_waiting
            if waiting:
                self.rx_buf += self.ser.read(waiting).decode(errors="replace")
        except (serial.SerialException, OSError):
            # [cheesecake] board unplugged or reset
            self.close("Connection lost", BAD)
            return
        *lines, self.rx_buf = self.rx_buf.split("\n")
        for line in lines:
            self.append(line.strip())

    def tick(self):
        if self.glide:
            self.step_glide()
        self.update_readouts()
        self.send()
        if self.ser:
            self.read_board()
        self.root.after(TICK_MS, self.tick)

    def append(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        extra = int(self.log.index("end-1c").split(".")[0]) - LOG_LINES
        if extra > 0:
            self.log.delete("1.0", f"{extra + 1}.0")
        self.log.see("end")
        self.log.config(state="disabled")

    def quit(self):
        self.close()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
