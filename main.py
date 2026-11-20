import sys
import json
import uselect
from machine import Pin, PWM

SERVO_KEYS = ("LR", "UD", "TL", "BX", "TR", "BY")
PREFIX = "cmd,"
MAX_LINE = 160


def load_servos():
    with open("config.json") as f:
        cfg = json.load(f)
    servos = []
    for name in SERVO_KEYS:
        s = cfg["servos"][name]
        pwm = PWM(Pin(s["pin"]))
        pwm.freq(cfg["freq"])
        min_ns = s["min_us"] * 1000
        k = (s["max_us"] - s["min_us"]) * 1000 / 180
        servos.append((pwm, min_ns, k, s.get("lo", 0), s.get("hi", 180), s.get("center", 90)))
    return servos


def apply(servos, values):
    for (pwm, min_ns, k, lo, hi, _), angle in zip(servos, values):
        pwm.duty_ns(min_ns + int(min(max(angle, lo), hi) * k))


def parse(line):
    if not line.startswith(PREFIX):
        return None
    parts = line[len(PREFIX):].split(",")
    if len(parts) != len(SERVO_KEYS):
        return None
    try:
        values = [float(p) for p in parts]
    except ValueError:
        return None
    return values if all(v == v for v in values) else None


try:
    servos = load_servos()
except (OSError, ValueError, KeyError) as e:
    print("ERR config:", e)
    raise SystemExit

apply(servos, [s[5] for s in servos])

poller = uselect.poll()
poller.register(sys.stdin, uselect.POLLIN)
print("READY")

try:
    while True:
        poller.poll()
        line = sys.stdin.readline().strip()
        if not line:
            continue
        if len(line) > MAX_LINE:
            print("ERR too long")
            continue
        values = parse(line)
        if values is None:
            print("ERR", line)
        else:
            apply(servos, values)
except KeyboardInterrupt:
    print("Stopped")
finally:
    for s in servos:
        s[0].deinit()