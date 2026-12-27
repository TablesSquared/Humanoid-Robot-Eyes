# [cheesecake] checks servotest.py logic with fake tkinter/serial, no window or board needed
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Var:
    def __init__(self, value=None):
        self.v = value

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


class SerialException(Exception):
    pass


def fake_modules():
    tk = types.ModuleType("tkinter")
    tk.DoubleVar = tk.StringVar = tk.IntVar = Var
    tk.Canvas = tk.Text = tk.Tk = lambda *a, **k: mock.MagicMock()
    ttk = mock.MagicMock()
    tk.ttk = ttk
    ser = types.ModuleType("serial")
    ser.SerialException = SerialException
    ser.Serial = mock.MagicMock()
    tools = types.ModuleType("serial.tools")
    lp = types.ModuleType("serial.tools.list_ports")
    lp.comports = lambda: [types.SimpleNamespace(device="COM3"), types.SimpleNamespace(device="COM7")]
    tools.list_ports = lp
    ser.tools = tools
    return {"tkinter": tk, "tkinter.ttk": ttk, "serial": ser, "serial.tools": tools, "serial.tools.list_ports": lp}


class ServoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patch = mock.patch.dict(sys.modules, fake_modules())
        self.patch.start()
        sys.modules.pop("servotest", None)
        sys.path.insert(0, ROOT)
        import servotest
        self.st = servotest
        servotest.PREFS = type(servotest.PREFS)(self.tmp.name) / "prefs.json"

    def tearDown(self):
        sys.path.remove(ROOT)
        sys.modules.pop("servotest", None)
        self.patch.stop()
        self.tmp.cleanup()

    def cfg(self, obj):
        p = os.path.join(self.tmp.name, "config.json")
        with open(p, "w") as f:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))
        return p

    def test_limits_default_when_missing(self):
        limits, ok = self.st.load_limits(os.path.join(self.tmp.name, "nope.json"))
        self.assertFalse(ok)
        self.assertEqual(limits["LR"], (0, 180, 90))

    def test_limits_from_config(self):
        p = self.cfg({"servos": {"TL": {"pin": 12, "lo": 60, "hi": 120}, "BX": {"center": 200}}})
        limits, ok = self.st.load_limits(p)
        self.assertTrue(ok)
        self.assertEqual(limits["TL"], (60, 120, 90))
        self.assertEqual(limits["BX"], (0, 180, 180))   # [cheesecake] centre clamped into range

    def test_bad_limits_ignored(self):
        limits, _ = self.st.load_limits(self.cfg({"servos": {"TL": {"lo": 150, "hi": 20}}}))
        self.assertEqual(limits["TL"], (0, 180, 90))
        self.assertFalse(self.st.load_limits(self.cfg("{bad"))[1])

    def test_command_format(self):
        cmd = self.st.build_command({"LR": 10.4, "UD": 10.6, "TL": 0, "BX": 180, "TR": 90, "BY": 45})
        self.assertEqual(cmd, "cmd,10,11,0,180,90,45")

    def make_app(self):
        app = self.st.App(mock.MagicMock())
        app.root.after = mock.MagicMock()
        return app

    def test_send_only_on_change(self):
        app = self.make_app()
        app.port.get.return_value = "COM3"
        app.connect()
        port = app.ser
        self.assertEqual(port.write.call_count, 1)
        app.send()
        self.assertEqual(port.write.call_count, 1)
        app.vars["LR"].set(30)
        app.send()
        self.assertEqual(port.write.call_args[0][0], b"cmd,30,90,90,90,90,90\n")
        self.assertEqual(json.loads(self.st.PREFS.read_text())["port"], "COM3")

    def test_unplug_closes(self):
        app = self.make_app()
        app.port.get.return_value = "COM3"
        app.connect()
        type(app.ser).in_waiting = mock.PropertyMock(side_effect=SerialException("gone"))
        app.tick()
        self.assertIsNone(app.ser)
        self.assertEqual(app.status.get(), "Connection lost")

    def test_reads_replies(self):
        app = self.make_app()
        app.port.get.return_value = "COM3"
        app.connect()
        app.ser.in_waiting = 12
        app.ser.read.return_value = b"READY\nERR x"
        app.append = mock.MagicMock()
        app.read_board()
        app.append.assert_called_once_with("READY")
        self.assertEqual(app.rx_buf, "ERR x")

    def test_center_glides(self):
        app = self.make_app()
        clock = [0]
        app.now = lambda: clock[0]
        app.vars["LR"].set(0)
        app.center()
        clock[0] = self.st.CENTER_MS // 2
        app.step_glide()
        self.assertTrue(0 < app.vars["LR"].get() < 90)
        clock[0] = self.st.CENTER_MS
        app.step_glide()
        self.assertEqual(app.vars["LR"].get(), 90)
        self.assertIsNone(app.glide)


if __name__ == "__main__":
    unittest.main()
