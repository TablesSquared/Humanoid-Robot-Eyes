# [cheesecake] runs main.py on a PC with fake machine/uselect modules
import io
import os
import runpy
import sys
import types
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_firmware(lines, config=None):
    duty = {}

    class Pin:
        def __init__(self, n):
            self.n = n

    class PWM:
        def __init__(self, pin):
            self.pin = pin.n

        def freq(self, f):
            pass

        def duty_ns(self, v):
            duty[self.pin] = v

        def deinit(self):
            pass

    class Poll:
        def register(self, *a):
            pass

        def poll(self):
            pass

    machine = types.ModuleType("machine")
    machine.Pin, machine.PWM = Pin, PWM
    uselect = types.ModuleType("uselect")
    uselect.poll, uselect.POLLIN = Poll, 1

    class Stdin:
        def __init__(self):
            self.lines = list(lines)

        def readline(self):
            if not self.lines:
                raise KeyboardInterrupt
            return self.lines.pop(0) + "\n"

    old = dict(sys.modules), sys.stdin, os.getcwd()
    sys.modules.update(machine=machine, uselect=uselect)
    sys.stdin = Stdin()
    out = io.StringIO()
    try:
        os.chdir(config or ROOT)
        with redirect_stdout(out):
            try:
                runpy.run_path(os.path.join(ROOT, "main.py"), run_name="__main__")
            except SystemExit:
                pass
    finally:
        sys.modules.clear()
        sys.modules.update(old[0])
        sys.stdin = old[1]
        os.chdir(old[2])
    return out.getvalue().splitlines(), duty


class Firmware(unittest.TestCase):
    def test_startup_centres(self):
        out, duty = run_firmware([])
        self.assertEqual(out[0], "READY")
        self.assertEqual(set(duty.values()), {1500000})

    def test_valid_command(self):
        out, duty = run_firmware(["cmd,0,180,90,90,90,90"])
        self.assertNotIn("ERR", " ".join(out))
        self.assertEqual(duty[10], 500000)
        self.assertEqual(duty[11], 2500000)

    def test_clamps(self):
        _, duty = run_firmware(["cmd,-50,999,90,90,90,90"])
        self.assertEqual((duty[10], duty[11]), (500000, 2500000))

    def test_errors(self):
        out, _ = run_firmware(["cmd,1,2", "hello", "cmd,nan,1,1,1,1,1", "x" * 200])
        self.assertEqual(out[1:5], ["ERR cmd,1,2", "ERR hello", "ERR cmd,nan,1,1,1,1,1", "ERR too long"])

    def test_missing_config(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            out, _ = run_firmware([], config=d)
        self.assertTrue(out[0].startswith("ERR config:"))


if __name__ == "__main__":
    unittest.main()
