# PCA9685 SG90 Servo TUI (Raspberry Pi)

This project provides a simple, keyboard-driven TUI to control an SG90 servo via a PCA9685 PWM driver using Adafruit's `ServoKit`.

## Hardware

- Raspberry Pi with I2C enabled (use `raspi-config` to enable I2C)
- PCA9685 16-channel PWM driver (default I2C address 0x40)
- SG90 servo connected to channel 0 (change in code if needed)

## Install

The project uses `uv` for dependency management.

```bash
uv sync
```

This will install:
- Adafruit-Blinka
- adafruit-circuitpython-servokit

## Run

You can run the TUI either via the console script or directly:

```bash
servo-tui
# or
uv run python servo_tui.py
```

## Controls

- Left/Right arrows: rotate by step
- Up/Down arrows: change step (1/5/10°)
- H: home (90°)
- G: goto angle (prompt)
- S: sweep demo (press any key to stop)
- C: center at 90°
- Q: quit

## Notes

- If your PCA9685 uses a different I2C address, set `i2c_address` in `ServoConfig` in `servo_tui.py`.
- If your servo requires different pulse widths, adjust `min_pulse` and `max_pulse` in `ServoConfig`.

### Environment overrides

You can override common settings without editing code:

```bash
export SERVO_CHANNEL=0       # which PCA9685 channel your SG90 is on
export PCA9685_ADDR=0x40     # I2C address (hex or decimal)
servo-tui
```

