import sys
import uselect
import time
import gc

from machine import Pin, PWM


# Raspberry Piから受信する順序:
# LR,UD,TL,BX,TR,BY
PINS = {
    "LR": 10,  # 目 左右
    "UD": 11,  # 目 上下
    "TL": 12,  # 左まぶた
    "BX": 13,  # 首 左右
    "TR": 14,  # 右まぶた
    "BY": 15,  # 首 上下
}

SERVO_KEYS = ["LR", "UD", "TL", "BX", "TR", "BY"]

# MG90S用PWM設定
SERVO_FREQ = 50
MIN_ANGLE = 0.0
MAX_ANGLE = 180.0
CENTER_ANGLE = 90.0

# 0～180度を500～2500 usに割り当てる。
# 個体や機構によって端で衝突する可能性がある。
MIN_PULSE_NS = 500_000
MAX_PULSE_NS = 2_500_000


servos = {}

for name in SERVO_KEYS:
    pwm = PWM(Pin(PINS[name]))
    pwm.freq(SERVO_FREQ)
    servos[name] = pwm


def clamp_angle(angle):
    """PWM変換可能な0～180度へ収める。"""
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
    """角度をPWMパルス幅[ns]へ変換する。"""
    angle = clamp_angle(angle)
    ratio = angle / 180.0
    return int(MIN_PULSE_NS + ratio * (MAX_PULSE_NS - MIN_PULSE_NS))


def set_servo(name, angle):
    """速度補間を行わず、受信角度を即座にPWMへ反映する。"""
    servos[name].duty_ns(angle_to_ns(angle))


def set_all_angles(values):
    """LR,UD,TL,BX,TR,BYの6軸を即時更新する。"""
    for name, angle in zip(SERVO_KEYS, values):
        set_servo(name, angle)


def center_all():
    set_all_angles([CENTER_ANGLE] * len(SERVO_KEYS))


def parse_command(line):
    """
    例: 90.0,90.0,90.0,90.0,90.0,90.0
    正常な6個の数値を受信した場合だけ返す。
    """
    parts = line.strip().split(",")

    if len(parts) != len(SERVO_KEYS):
        return None

    try:
        return [clamp_angle(value) for value in parts]
    except (ValueError, TypeError):
        return None


# 起動時は6軸を中央へ移動
center_all()

# USBシリアル入力を待つ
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

                        # 頻繁なprintによる通信遅延を避ける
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

                # 異常に長い入力だけ破棄する
                if len(line_buffer) > 160:
                    line_buffer = ""

        else:
            # CPUを占有しすぎず、50 Hz以上の受信に対応
            time.sleep_ms(1)

        if command_count and command_count % 1000 == 0:
            gc.collect()
            command_count += 1

except KeyboardInterrupt:
    print("Stopped")

finally:
    for pwm in servos.values():
        pwm.deinit()

