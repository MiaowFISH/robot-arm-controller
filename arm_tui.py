#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
4DOF机械臂 TUI 控制界面（树莓派 + PCA9685 + Adafruit ServoKit）
- 底座(Yaw, SG90) + 肩(Shoulder, MG996R) + 肘(Elbow, SG90) + 爪(Gripper, SG90)
- 依赖 [robot_arm.py] 中的 RobotArm/ArmConfig/构建配置函数

功能
- Tab 切换当前控制关节（底座/肩/肘/爪）
- ← → 调整当前关节角度（步进：1/5/10°）
- ↑ ↓ 切换步进大小
- H 回中位
- J 通过输入关节角移动（yaw/shoulder/elbow）
- G 通过输入笛卡尔坐标移动（x/y/z，mm）
- R 扫动演示（任意键停止）
- Q 退出

注意
- 所有角度为逻辑角，最终映射到舵机角由 [robot_arm.py] 的偏置/方向/软限位决定
- 通过环境变量可覆盖通道、偏置、方向、脉宽、长度等（详见 README）
"""
from __future__ import annotations

import curses
import time
from typing import Optional, Tuple

try:
    # 依赖本目录中的控制核心
    from robot_arm import RobotArm, build_config_from_env
except Exception as e:
    RobotArm = None  # type: ignore
    build_config_from_env = None  # type: ignore
    _import_error = e
else:
    _import_error = None


def _safe_addstr(stdscr, y: int, x: int, text: str, attr: int = 0):
    try:
        stdscr.addstr(y, x, text, attr)
    except curses.error:
        pass


def draw_ui(
    stdscr,
    sel_idx: int,
    step: int,
    yaw: float,
    shoulder: float,
    elbow: float,
    grip: float,
    message: Optional[str] = None,
):
    stdscr.clear()
    h, w = stdscr.getmaxyx()

    title = "4DOF Robot Arm TUI (PCA9685 + ServoKit)"
    subtitle = "TAB切换关节 | ← → 调整角度 | ↑ ↓ 步进 | H回中 | J关节移动 | G笛卡尔移动 | R演示 | Q退出"

    try:
        curses.start_color()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
        curses.init_pair(2, curses.COLOR_YELLOW, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_MAGENTA, -1)
        curses.init_pair(5, curses.COLOR_RED, -1)
    except curses.error:
        pass

    def center(y, text, attr=0):
        x = max(0, (w - len(text)) // 2)
        _safe_addstr(stdscr, y, x, text, attr)

    center(1, title, curses.color_pair(1) | curses.A_BOLD)
    center(3, subtitle, curses.color_pair(2))

    # 关节显示
    labels = ["底座(Yaw)", "肩(Shoulder)", "肘(Elbow)", "爪(Gripper)"]
    values = [yaw, shoulder, elbow, grip]
    for i, (lab, val) in enumerate(zip(labels, values)):
        attr = curses.A_BOLD | (curses.color_pair(3) if i == sel_idx else 0)
        txt = f"[{ '>' if i == sel_idx else ' ' }] {lab}: {val:6.2f}°"
        _safe_addstr(stdscr, 6 + i, 4, txt, attr)

        # 简易进度条
        bar_len = min(w - 20, 60)
        pos = int(max(0.0, min(180.0, val)) / 180.0 * bar_len)
        bar = "[" + "#" * pos + "-" * (bar_len - pos) + "]"
        _safe_addstr(stdscr, 6 + i, 24, bar)

    center(12, f"步进: {step}°", curses.color_pair(4) | curses.A_BOLD)

    if message:
        center(h - 2, message[: w - 2], curses.color_pair(5) | curses.A_DIM)

    stdscr.refresh()


def prompt_number(stdscr, prompt: str, default: float, min_v: float, max_v: float) -> Optional[float]:
    curses.echo()
    h, w = stdscr.getmaxyx()
    y = h - 4
    x = 2
    stdscr.move(y, x)
    stdscr.clrtoeol()
    _safe_addstr(stdscr, y, x, f"{prompt} [{default}]: ")
    try:
        s = stdscr.getstr(y, x + len(f"{prompt} [{default}]: ")).decode("utf-8").strip()
    except Exception:
        s = ""
    curses.noecho()
    if not s:
        return default
    try:
        val = float(s)
    except ValueError:
        return None
    return max(min_v, min(max_v, val))


def prompt_triplet(stdscr, prompts: Tuple[str, str, str], defaults: Tuple[float, float, float]) -> Optional[Tuple[float, float, float]]:
    # 连续输入三个值（用于J或G）
    v = []
    for p, d in zip(prompts, defaults):
        val = prompt_number(stdscr, p, d, -10000.0, 10000.0)
        if val is None:
            return None
        v.append(val)
    return v[0], v[1], v[2]


def run_app(stdscr):
    # curses 初始配置
    curses.curs_set(0)
    stdscr.nodelay(False)
    stdscr.keypad(True)

    # 初始化控制核心
    if RobotArm is None or build_config_from_env is None:
        _safe_addstr(stdscr, 2, 2, f"导入 robot_arm 失败: {_import_error}")
        _safe_addstr(stdscr, 4, 2, "请确认已创建 robot_arm.py 且安装 Adafruit 相关依赖")
        _safe_addstr(stdscr, 6, 2, "按任意键退出…")
        stdscr.refresh()
        stdscr.getch()
        return

    try:
        cfg = build_config_from_env()
        arm = RobotArm(cfg)
    except Exception as e:
        _safe_addstr(stdscr, 2, 2, f"初始化失败: {e}")
        _safe_addstr(stdscr, 4, 2, "检查I2C、PCA9685连接与依赖安装")
        _safe_addstr(stdscr, 6, 2, "按任意键退出…")
        stdscr.refresh()
        stdscr.getch()
        return

    # 初始状态（逻辑角）
    yaw = arm.state["base"]
    shoulder = arm.state["shoulder"]
    elbow = arm.state["elbow"]
    grip = arm.state["gripper"]

    step_options = [1, 5, 10]
    step_idx = 1
    step = step_options[step_idx]
    sel_idx = 0  # 当前选择关节：0-底座、1-肩、2-肘、3-爪
    message: Optional[str] = None

    draw_ui(stdscr, sel_idx, step, yaw, shoulder, elbow, grip, message)
    while True:
        ch = stdscr.getch()
        message = None

        if ch in (ord("q"), ord("Q")):
            break
        elif ch in (9, ord("\t")):  # TAB
            sel_idx = (sel_idx + 1) % 4
        elif ch == curses.KEY_UP:
            step_idx = (step_idx + 1) % len(step_options)
            step = step_options[step_idx]
        elif ch == curses.KEY_DOWN:
            step_idx = (step_idx - 1) % len(step_options)
            step = step_options[step_idx]
        elif ch == curses.KEY_LEFT:
            if sel_idx == 0:
                yaw = max(0.0, yaw - step)
                arm.set_joints(yaw, shoulder, elbow)
            elif sel_idx == 1:
                shoulder = max(0.0, shoulder - step)
                arm.set_joints(yaw, shoulder, elbow)
            elif sel_idx == 2:
                elbow = max(0.0, elbow - step)
                arm.set_joints(yaw, shoulder, elbow)
            else:
                grip = max(0.0, grip - step)
                arm.set_gripper(grip)
        elif ch == curses.KEY_RIGHT:
            if sel_idx == 0:
                yaw = min(180.0, yaw + step)
                arm.set_joints(yaw, shoulder, elbow)
            elif sel_idx == 1:
                shoulder = min(180.0, shoulder + step)
                arm.set_joints(yaw, shoulder, elbow)
            elif sel_idx == 2:
                elbow = min(180.0, elbow + step)
                arm.set_joints(yaw, shoulder, elbow)
            else:
                grip = min(180.0, grip + step)
                arm.set_gripper(grip)
        elif ch in (ord("h"), ord("H")):
            arm.home()
            yaw = arm.state["base"]
            shoulder = arm.state["shoulder"]
            elbow = arm.state["elbow"]
            grip = arm.state["gripper"]
            message = "已回中位"
        elif ch in (ord("j"), ord("J")):
            res = prompt_triplet(
                stdscr,
                ("输入yaw(deg)", "输入shoulder(deg)", "输入elbow(deg)"),
                (yaw, shoulder, elbow),
            )
            if res is None:
                message = "输入无效"
            else:
                yaw, shoulder, elbow = res
                yaw = max(0.0, min(180.0, yaw))
                shoulder = max(0.0, min(180.0, shoulder))
                elbow = max(0.0, min(180.0, elbow))
                arm.set_joints(yaw, shoulder, elbow)
                message = "关节移动完成"
        elif ch in (ord("g"), ord("G")):
            res = prompt_triplet(
                stdscr,
                ("目标x(mm)", "目标y(mm)", "目标z(mm)"),
                (0.0, 100.0, 0.0),
            )
            if res is None:
                message = "输入无效"
            else:
                x, y, z = res
                try:
                    yaw, shoulder, elbow = arm.move_cartesian(x, y, z)
                    message = f"IK: yaw={yaw:.1f}, sh={shoulder:.1f}, el={elbow:.1f}"
                except Exception as e:
                    message = f"IK失败: {e}"
        elif ch in (ord("r"), ord("R")):
            message = "演示中… 任意键停止"
            draw_ui(stdscr, sel_idx, step, yaw, shoulder, elbow, grip, message)
            stdscr.nodelay(True)
            try:
                t0 = time.time()
                while True:
                    t = time.time() - t0
                    yaw = 90.0 + 45.0 * (1.0 if int(t) % 2 == 0 else -1.0)
                    shoulder = 90.0 + 20.0 * (1.0 if int(t * 0.5) % 2 == 0 else -1.0)
                    elbow = 90.0 + 15.0 * (1.0 if int(t * 0.7) % 2 == 0 else -1.0)
                    arm.set_joints(yaw, shoulder, elbow)
                    draw_ui(stdscr, sel_idx, step, yaw, shoulder, elbow, grip, None)
                    time.sleep(0.05)
                    if stdscr.getch() != -1:
                        break
            finally:
                stdscr.nodelay(False)

        draw_ui(stdscr, sel_idx, step, yaw, shoulder, elbow, grip, message)


def main():
    curses.wrapper(run_app)


if __name__ == "__main__":
    main()