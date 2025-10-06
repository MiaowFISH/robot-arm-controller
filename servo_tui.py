#!/usr/bin/env python3
"""
Servo TUI for Raspberry Pi using PCA9685 (Adafruit ServoKit) to control SG90.

Controls
- Left/Right arrows: decrement/increment angle
- Up/Down arrows: change step size (1/5/10 degrees)
- H: home (90°)
- G: go to specific angle (prompt)
- S: sweep demo (0 -> 180 -> 0)
- C: center and calibrate min/max pulse (optional quick tweak)
- Q: quit

Notes
- Requires: Adafruit-Blinka, adafruit-circuitpython-servokit
- Ensure I2C is enabled and PCA9685 is connected (default I2C addr 0x40)
"""
from __future__ import annotations

import curses
import os
import time
from dataclasses import dataclass
from typing import Optional

try:
    from adafruit_servokit import ServoKit
except Exception as e:  # pragma: no cover - import only fails off-target
    ServoKit = None  # type: ignore
    _import_error = e
else:
    _import_error = None


@dataclass
class ServoConfig:
    channels: int = 16
    channel_index: int = 0  # which channel your SG90 is connected to
    i2c_address: int = 0x40
    actuation_range: int = 180  # SG90 nominal range
    min_pulse: int = 500  # microseconds (tweak if needed)
    max_pulse: int = 2500


class ServoController:
    def __init__(self, cfg: ServoConfig):
        if ServoKit is None:
            raise RuntimeError(
                f"Adafruit ServoKit import failed: {_import_error}. "
                "Make sure you're on Raspberry Pi with I2C enabled and Adafruit-Blinka installed."
            )
        # Note: ServoKit auto-detects I2C bus. Address defaults to 0x40; pass through for custom boards.
        self.kit = ServoKit(channels=cfg.channels, address=cfg.i2c_address)
        self.servo = self.kit.servo[cfg.channel_index]
        self.servo.set_pulse_width_range(cfg.min_pulse, cfg.max_pulse)
        self.servo.actuation_range = cfg.actuation_range
        self.angle = 90
        self.set_angle(self.angle)

    def set_angle(self, angle: int):
        angle = max(0, min(180, int(angle)))
        self.angle = angle
        self.servo.angle = angle

    def sweep_once(self, delay: float = 0.01):
        for a in range(0, 181, 1):
            self.set_angle(a)
            time.sleep(delay)
        for a in range(180, -1, -1):
            self.set_angle(a)
            time.sleep(delay)


def draw_ui(stdscr, angle: int, step: int, msg: Optional[str] = None):
    stdscr.clear()
    h, w = stdscr.getmaxyx()

    title = "PCA9685 SG90 Servo Controller"
    subtitle = "Use ← → to rotate, ↑ ↓ to change step, H=home, G=goto, S=sweep, Q=quit"
    angle_bar_len = min(w - 4, 60)
    # Map 0..180 to 0..angle_bar_len
    pos = int(angle / 180 * angle_bar_len)
    bar = "[" + "#" * pos + "-" * (angle_bar_len - pos) + "]"

    def center(y, text, attr=0):
        x = max(0, (w - len(text)) // 2)
        try:
            stdscr.addstr(y, x, text, attr)
        except curses.error:
            pass

    # Colors
    try:
        curses.start_color()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_YELLOW, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
    except curses.error:
        pass

    center(1, title, curses.color_pair(1) | curses.A_BOLD)
    center(3, subtitle, curses.color_pair(2))

    center(
        6, f"Angle: {angle:3d}°  Step: {step}°", curses.color_pair(3) | curses.A_BOLD
    )
    center(8, bar)

    if msg:
        center(h - 2, msg[: w - 2], curses.A_DIM)

    stdscr.refresh()


def prompt_number(
    stdscr, prompt: str, default: int, min_v: int = 0, max_v: int = 180
) -> Optional[int]:
    curses.echo()
    h, w = stdscr.getmaxyx()
    y = h - 4
    x = 2
    stdscr.move(y, x)
    stdscr.clrtoeol()
    stdscr.addstr(y, x, f"{prompt} [{default}]: ")
    try:
        s = (
            stdscr.getstr(y, x + len(prompt) + len(f" [{default}]: "))
            .decode("utf-8")
            .strip()
        )
    except Exception:
        s = ""
    curses.noecho()
    if not s:
        return default
    try:
        val = int(s)
    except ValueError:
        return None
    return max(min_v, min(max_v, val))


def main():
    cfg = ServoConfig()

    def _app(stdscr):
        # General curses setup
        curses.curs_set(0)
        stdscr.nodelay(False)
        stdscr.keypad(True)

        try:
            ctl = ServoController(cfg)
        except Exception as e:
            stdscr.clear()
            stdscr.addstr(1, 2, f"Failed to init Servo: {e}")
            stdscr.addstr(3, 2, "Press any key to exit…")
            stdscr.refresh()
            stdscr.getch()
            return

        angle = 90
        step_options = [1, 5, 10]
        step_idx = 1  # default 5°
        step = step_options[step_idx]
        message: Optional[str] = None

        draw_ui(stdscr, angle, step, message)
        while True:
            ch = stdscr.getch()
            message = None

            if ch in (ord("q"), ord("Q")):
                break
            elif ch == curses.KEY_LEFT:
                angle = max(0, angle - step)
                ctl.set_angle(angle)
            elif ch == curses.KEY_RIGHT:
                angle = min(180, angle + step)
                ctl.set_angle(angle)
            elif ch == curses.KEY_UP:
                step_idx = (step_idx + 1) % len(step_options)
                step = step_options[step_idx]
            elif ch == curses.KEY_DOWN:
                step_idx = (step_idx - 1) % len(step_options)
                step = step_options[step_idx]
            elif ch in (ord("h"), ord("H")):
                angle = 90
                ctl.set_angle(angle)
            elif ch in (ord("g"), ord("G")):
                val = prompt_number(stdscr, "Goto angle (0-180)", angle, 0, 180)
                if val is not None:
                    angle = val
                    ctl.set_angle(angle)
                else:
                    message = "Invalid angle"
            elif ch in (ord("s"), ord("S")):
                message = "Sweeping… press any key to stop"
                draw_ui(stdscr, angle, step, message)
                stdscr.nodelay(True)
                try:
                    for a in (
                        list(range(angle, 181))
                        + list(range(180, -1, -1))
                        + list(range(0, 91))
                    ):
                        ctl.set_angle(a)
                        angle = a
                        time.sleep(0.01)
                        if stdscr.getch() != -1:
                            break
                finally:
                    stdscr.nodelay(False)
            elif ch in (ord("c"), ord("C")):
                # Quick center and optional calibration
                angle = 90
                ctl.set_angle(angle)
                message = "Centered at 90°. Use G to fine-tune."

            draw_ui(stdscr, angle, step, message)

    curses.wrapper(_app)


if __name__ == "__main__":
    main()
