# Humanoid Robot Eyes

I am building a set of animated eyes and a neck for a humanoid robot, driven by six hobby servos on a Raspberry Pi Pico W. This is an ongoing project; the repository currently holds the servo firmware and a desktop tool for testing it over USB.

## Overview

| File | Runs on | What it does |
|---|---|---|
| `main.py` | Pico W (MicroPython) | Reads angle commands over USB serial and drives the six servos |
| `config.json` | Pico W | PWM frequency, pin and pulse range for each servo |
| `servotest.py` | PC | Window with one slider per servo, plus the replies from the board |

The mechanism is Will Cogley's 3D-printed [Person Tracking Eye Mechanism and Bot](https://www.printables.com/model/1390782). The printable files are not included here.

## Requirements

- Raspberry Pi Pico W running MicroPython
- 6 servos (I use MG90S) with a supply suited to them
- PC with Python 3, Tkinter and `pyserial` (in `requirements.txt`)
- A tool for copying files to the board, such as `mpremote` or Thonny

## Setup

### Wiring

| Servo | GPIO pin | Movement |
|---|---|---|
| `LR` | GP10 | Eyes left/right |
| `UD` | GP11 | Eyes up/down |
| `TL` | GP12 | Left eyelid |
| `BX` | GP13 | Neck left/right |
| `TR` | GP14 | Right eyelid |
| `BY` | GP15 | Neck up/down |

Power the servos from their own supply rather than from the Pico, and join the grounds.

### Installation

1. Copy the firmware and configuration to the board, then restart it:

```bash
pip install mpremote
mpremote cp main.py config.json :
mpremote reset
```

2. Install the PC dependency:

```bash
pip install -r requirements.txt
```

## Operation

All six servos move to their centre angle when the board starts, so check that the linkages are free before applying power.

1. Run `python servotest.py`.
2. Choose the board's serial port and press **Connect**. The current slider positions are sent immediately.
3. Move the sliders (0 to 180 degrees). **Center all** returns every slider to 90 degrees.

### Serial Protocol

The port runs at 115200 baud. Each command is one line containing six angles in degrees, in this order:

```
cmd,LR,UD,TL,BX,TR,BY
cmd,90,90,90,90,90,90
```

| Reply | Meaning |
|---|---|
| `READY` | Printed once at start-up |
| `ERR <line>` | The line was not a valid command |
| `ERR too long` | The line was longer than 160 characters |
| `ERR config: ...` | `config.json` is missing or invalid; the firmware exits |

Valid commands are applied immediately and get no reply.

### Configuration

| Key | Default in `config.json` | Notes |
|---|---|---|
| `freq` | 50 Hz | PWM frequency |
| `pin` | 10 to 15 | GPIO number for that servo |
| `min_us` / `max_us` | 500 / 2500 µs | Pulse widths at 0 and 180 degrees |
| `lo` / `hi` | 0 / 180 degrees (not set) | Optional travel limits; commands are clamped to them |
| `center` | 90 degrees (not set) | Optional start-up angle |

Add `lo` and `hi` to any servo whose linkage binds before the end of its travel, for example `"TL": {"pin": 12, "min_us": 500, "max_us": 2500, "lo": 60, "hi": 120}`. These numbers only illustrate the format; measure your own. Copy `config.json` to the board again after editing it.

## Architecture

```
servotest.py (PC)  --USB serial, "cmd,..." lines-->  main.py (Pico W)  --PWM-->  6 servos
```

`main.py` uses only MicroPython's built-in modules.

| Folder | Contents |
|---|---|
| `lib/picozero/` | [picozero](https://github.com/RaspberryPiFoundation/picozero) 0.4.1 by the Raspberry Pi Foundation |
| `lib/servo/` | Third-party servo class (`micropython-servo` 1.0.1) |
| `old-code/` | Earlier firmware and a copy with its Japanese comments translated into English. I did not write the original and do not know its author |

Neither library is imported by the current firmware.

## Debugging

| Symptom | Likely cause |
|---|---|
| `Open failed` in the test tool | Wrong port, or another program (Thonny, `mpremote`) is holding it |
| Sliders move but the servos do not | Servo supply off, grounds not joined, or `main.py` not running |
| No `READY` in the log | It is printed at start-up, usually before the tool connects; this is normal |
| Board resets or servos jitter | The servo supply cannot provide enough current |

## Limitations

- There is no motion smoothing; each command moves the servos straight to the new angle.
- No travel limits are set in the supplied `config.json`, so a slider can drive a linkage into its stop.
- **Center all** sends 90 degrees, not the `center` values from `config.json`.
- Face tracking, gestures and animation playback are not part of this repository yet.
- There is no licence file.
