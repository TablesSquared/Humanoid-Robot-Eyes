import sys
import uselect
import time
import gc

from machine import Pin, PWM


# Order received from the Raspberry Pi:
# LR,UD,TL,BX,TR,BY
PINS = {
    "LR": 10,  # eyes left/right
    "UD": 11,  # eyes up/down
    "TL": 12,  # left eyelid
    "BX": 13,  # neck left/right
    "TR": 14,  # right eyelid
    "BY": 15,  # neck up/down
}

SERVO_KEYS = ["LR", "UD", "TL", "BX", "TR", "BY"]

# PWM settings for MG90S
SERVO_FREQ = 50
MIN_ANGLE = 0.0
MAX_ANGLE = 180.0
CENTER_ANGLE = 90.0

# Maps 0-180 degrees to 500-2500 us.
# Depending on the unit and linkage, the ends may collide.
MIN_PULSE_NS = 500_000
MAX_PULSE_NS = 2_500_000


servos = {}

for name in SERVO_KEYS:
    pwm = PWM(Pin(PINS[name]))
    pwm.freq(SERVO_FREQ)
    servos[name] = pwm


def clamp_angle(angle):
    """Clamp to 0-180 degrees, the range PWM can convert."""
    try:
        angle = float(angle)
    except (ValueError, TypeError):
        angle = CENTER_ANGLE

    if angle < MIN_ANGLE:
        return MIN_ANGLE
    if angle > MAX_ANGLE:
        return MAX_ANGLE
    return angle


def angle_to_ns(angle):
    """Convert angle to PWM pulse width in ns."""
    angle = clamp_angle(angle)
    ratio = angle / 180.0
    return int(MIN_PULSE_NS + ratio * (MAX_PULSE_NS - MIN_PULSE_NS))


def set_servo(name, angle):
    """Apply the received angle to PWM immediately, no speed interpolation."""
    servos[name].duty_ns(angle_to_ns(angle))


def set_all_angles(values):
    """Update all 6 axes (LR, UD, TL, BX, TR, BY) immediately."""
    for name, angle in zip(SERVO_KEYS, values):
        set_servo(name, angle)


def center_all():
    set_all_angles([CENTER_ANGLE] * len(SERVO_KEYS))


def parse_command(line):
    """
    e.g. 90.0,90.0,90.0,90.0,90.0,90.0
    Returns only when exactly 6 valid numbers are received.
    """
    parts = line.strip().split(",")

    if len(parts) != len(SERVO_KEYS):
        return None

    try:
        return [clamp_angle(value) for value in parts]
    except (ValueError, TypeError):
        return None


# On startup, move all 6 axes to center
center_all()

# Wait for USB serial input
poller = uselect.poll()
poller.register(sys.stdin, uselect.POLLIN)

line_buffer = ""
command_count = 0

print("Pico 6-axis maximum-range controller started")
print("Order: LR,UD,TL,BX,TR,BY")
print("Range: 0-180 degrees / no software speed interpolation")


try:
    while True:
        events = poller.poll(0)

        if events:
            char = sys.stdin.read(1)

            if char in ("\n", "\r"):
                if line_buffer:
                    values = parse_command(line_buffer)

                    if values is not None:
                        set_all_angles(values)
                        command_count += 1

                        # Avoid communication lag from frequent prints
                        if command_count % 50 == 0:
                            print(
                                "OK "
                                + ",".join("{:.1f}".format(v) for v in values)
                            )
                    else:
                        print("INVALID:", line_buffer)

                    line_buffer = ""

            else:
                line_buffer += char

                # Discard only abnormally long input
                if len(line_buffer) > 160:
                    line_buffer = ""

        else:
            # Don't hog the CPU; supports receiving at 50 Hz or more
            time.sleep_ms(1)

        if command_count and command_count % 1000 == 0:
            gc.collect()
            command_count += 1

except KeyboardInterrupt:
    print("Stopped")

finally:
    for pwm in servos.values():
        pwm.deinit()