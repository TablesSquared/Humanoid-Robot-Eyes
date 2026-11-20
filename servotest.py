import tkinter as tk
from tkinter import ttk

import serial
from serial.tools import list_ports

KEYS = ["LR", "UD", "TL", "BX", "TR", "BY"]
BAUD = 115200


class App:
    def __init__(self, root):
        self.root = root
        root.title("Servo Serial Test")
        root.protocol("WM_DELETE_WINDOW", self.quit)

        self.ser = None
        self.rx_buf = ""
        self.vars = {k: tk.IntVar(value=90) for k in KEYS}
        self.out = tk.StringVar()
        self.status = tk.StringVar(value="Disconnected")

        top = ttk.Frame(root, padding=8)
        top.pack(fill="x")
        self.port = ttk.Combobox(top, width=10, postcommand=self.refresh_ports)
        self.port.pack(side="left")
        self.refresh_ports()
        self.conn_btn = ttk.Button(top, text="Connect", command=self.toggle)
        self.conn_btn.pack(side="left", padx=4)
        ttk.Button(top, text="Center all", command=self.center).pack(side="left")

        sliders = ttk.Frame(root, padding=8)
        sliders.pack(fill="x")
        for row, key in enumerate(KEYS):
            ttk.Label(sliders, text=key, width=4).grid(row=row, column=0)
            tk.Scale(
                sliders, from_=0, to=180, orient="horizontal", length=360,
                variable=self.vars[key], command=lambda _: self.send(),
            ).grid(row=row, column=1)

        ttk.Label(root, text="Sent:", padding=(8, 0)).pack(anchor="w")
        ttk.Entry(root, textvariable=self.out, state="readonly", width=50).pack(fill="x", padx=8)

        ttk.Label(root, textvariable=self.status, padding=(8, 4)).pack(anchor="w")
        self.log = tk.Text(root, height=8, width=60, state="disabled")
        self.log.pack(fill="both", padx=8, pady=(0, 8))

        self.send()
        self.poll()

    def refresh_ports(self):
        ports = [p.device for p in list_ports.comports()]
        self.port.config(values=ports)
        if ports and self.port.get() not in ports:
            self.port.set(ports[0])

    def command(self):
        return "cmd," + ",".join(str(self.vars[k].get()) for k in KEYS)

    def send(self):
        cmd = self.command()
        self.out.set(cmd)
        if self.ser:
            try:
                self.ser.write((cmd + "\n").encode())
            except serial.SerialException as e:
                self.status.set(f"Write failed: {e}")
                self.close()

    def center(self):
        for var in self.vars.values():
            var.set(90)
        self.send()

    def toggle(self):
        if self.ser:
            self.close()
        else:
            self.connect()

    def connect(self):
        try:
            self.ser = serial.Serial(self.port.get(), BAUD, timeout=0)
        except serial.SerialException as e:
            self.status.set(f"Open failed: {e}")
            return
        self.conn_btn.config(text="Disconnect")
        self.status.set(f"Connected: {self.port.get()}")
        self.send()

    def close(self):
        if self.ser:
            self.ser.close()
        self.ser = None
        self.conn_btn.config(text="Connect")
        self.status.set("Disconnected")

    def poll(self):
        if self.ser and self.ser.in_waiting:
            self.rx_buf += self.ser.read(self.ser.in_waiting).decode(errors="replace")
            *lines, self.rx_buf = self.rx_buf.split("\n")
            for line in lines:
                self.append(line.strip())
        self.root.after(50, self.poll)

    def append(self, text):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def quit(self):
        self.close()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()