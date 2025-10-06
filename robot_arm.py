#!/usr/bin/env python3
"""
机械臂控制系统：树莓派 + PCA9685(Adafruit ServoKit)
DOF: 底座(Yaw, SG90) + 肩关节(Shoulder, MG996R) + 肘关节(Elbow, SG90) + 机械爪(Gripper, SG90)
- 提供二维两连杆逆运动学：在水平面给定(x,y)计算底座yaw，在垂直面给定(d,z)计算肩/肘角度
- 关节长度(L1/L2)与舵机偏置/方向/软限位均可配置（支持环境变量覆盖）
- 提供 CLI：home、move-cartesian、move-joints、grip、sweep
"""
from __future__ import annotations
import os
import math
import time
from dataclasses import dataclass, field
from typing import Optional, Tuple

try:
    from adafruit_servokit import ServoKit
except Exception as e:
    ServoKit = None  # type: ignore
    _import_error = e
else:
    _import_error = None

@dataclass
class ServoSpec:
    actuation_range: int = 180
    min_pulse: int = 500
    max_pulse: int = 2500

@dataclass
class ServoChannelConfig:
    channel_index: int
    spec: ServoSpec
    offset_deg: float = 90.0
    direction: int = 1          # +1 正向，-1 反向
    soft_min_deg: float = 0.0
    soft_max_deg: float = 180.0
    home_deg: float = 90.0      # 逻辑角度（未加offset/方向修正前）
    name: str = ""
    max_speed_dps: float = 60  # 最大角速度(度/秒)，用于平滑与限速

@dataclass
class ArmConfig:
    i2c_address: int = 0x40
    channels: int = 16
    # 机械臂几何
    L1_mm: float = 110.0        # 肩-肘连杆长度
    L2_mm: float = 100.0        # 肘-末端连杆长度
    elbow_down: bool = True     # 默认肘下解
    # 各通道配置（使用 default_factory 避免可变默认值）
    base: ServoChannelConfig = field(default_factory=lambda: ServoChannelConfig(
        channel_index=0, spec=ServoSpec(), offset_deg=0, direction=1,
        soft_min_deg=0.0, soft_max_deg=180.0, home_deg=90.0, name="base_yaw(SG90)"
    ))
    shoulder: ServoChannelConfig = field(default_factory=lambda: ServoChannelConfig(
        channel_index=1, spec=ServoSpec(actuation_range=180, min_pulse=500, max_pulse=2500),
        offset_deg=0, direction=1, soft_min_deg=0.0, soft_max_deg=180.0, home_deg=90.0,
        name="shoulder(MG996R)"
    ))
    elbow: ServoChannelConfig = field(default_factory=lambda: ServoChannelConfig(
        channel_index=2, spec=ServoSpec(), offset_deg=0, direction=1,
        soft_min_deg=0.0, soft_max_deg=180.0, home_deg=90.0, name="elbow(SG90)"
    ))
    gripper: ServoChannelConfig = field(default_factory=lambda: ServoChannelConfig(
        channel_index=3, spec=ServoSpec(), offset_deg=0, direction=1,
        soft_min_deg=40, soft_max_deg=175, home_deg=90.0, name="gripper(SG90)"
    ))

def _int_env(name: str, default: int) -> int:
    v = os.getenv(name)
    if v is None or v == "":
        return default
    try:
        if str(v).startswith("0x"):
            return int(v, 16)
        return int(v)
    except Exception:
        return default

def _float_env(name: str, default: float) -> float:
    v = os.getenv(name)
    if v is None or v == "":
        return default
    try:
        return float(v)
    except Exception:
        return default

def build_config_from_env() -> ArmConfig:
    cfg = ArmConfig()
    # I2C地址与通道覆盖
    cfg.i2c_address = _int_env("PCA9685_ADDR", cfg.i2c_address)
    cfg.channels = _int_env("PCA9685_CHANNELS", cfg.channels)
    # 长度覆盖
    cfg.L1_mm = _float_env("ARM_L1_MM", cfg.L1_mm)
    cfg.L2_mm = _float_env("ARM_L2_MM", cfg.L2_mm)
    # 通道索引覆盖
    cfg.base.channel_index = _int_env("ARM_CH_BASE", cfg.base.channel_index)
    cfg.shoulder.channel_index = _int_env("ARM_CH_SHOULDER", cfg.shoulder.channel_index)
    cfg.elbow.channel_index = _int_env("ARM_CH_ELBOW", cfg.elbow.channel_index)
    cfg.gripper.channel_index = _int_env("ARM_CH_GRIP", cfg.gripper.channel_index)
    # 偏置/方向/限位
    cfg.base.offset_deg = _float_env("ARM_OFF_BASE", cfg.base.offset_deg)
    cfg.shoulder.offset_deg = _float_env("ARM_OFF_SHOULDER", cfg.shoulder.offset_deg)
    cfg.elbow.offset_deg = _float_env("ARM_OFF_ELBOW", cfg.elbow.offset_deg)
    cfg.gripper.offset_deg = _float_env("ARM_OFF_GRIP", cfg.gripper.offset_deg)
    cfg.base.direction = _int_env("ARM_DIR_BASE", cfg.base.direction)
    cfg.shoulder.direction = _int_env("ARM_DIR_SHOULDER", cfg.shoulder.direction)
    cfg.elbow.direction = _int_env("ARM_DIR_ELBOW", cfg.elbow.direction)
    cfg.gripper.direction = _int_env("ARM_DIR_GRIP", cfg.gripper.direction)
    cfg.base.soft_min_deg = _float_env("ARM_MIN_BASE", cfg.base.soft_min_deg)
    cfg.base.soft_max_deg = _float_env("ARM_MAX_BASE", cfg.base.soft_max_deg)
    cfg.shoulder.soft_min_deg = _float_env("ARM_MIN_SHOULDER", cfg.shoulder.soft_min_deg)
    cfg.shoulder.soft_max_deg = _float_env("ARM_MAX_SHOULDER", cfg.shoulder.soft_max_deg)
    cfg.elbow.soft_min_deg = _float_env("ARM_MIN_ELBOW", cfg.elbow.soft_min_deg)
    cfg.elbow.soft_max_deg = _float_env("ARM_MAX_ELBOW", cfg.elbow.soft_max_deg)
    cfg.gripper.soft_min_deg = _float_env("ARM_MIN_GRIP", cfg.gripper.soft_min_deg)
    cfg.gripper.soft_max_deg = _float_env("ARM_MAX_GRIP", cfg.gripper.soft_max_deg)
    # home角
    cfg.base.home_deg = _float_env("ARM_HOME_BASE", cfg.base.home_deg)
    cfg.shoulder.home_deg = _float_env("ARM_HOME_SHOULDER", cfg.shoulder.home_deg)
    cfg.elbow.home_deg = _float_env("ARM_HOME_ELBOW", cfg.elbow.home_deg)
    cfg.gripper.home_deg = _float_env("ARM_HOME_GRIP", cfg.gripper.home_deg)
    # 舵机脉宽覆盖（SG90/MG996R）
    cfg.base.spec.min_pulse = _int_env("ARM_BASE_MIN_PULSE", cfg.base.spec.min_pulse)
    cfg.base.spec.max_pulse = _int_env("ARM_BASE_MAX_PULSE", cfg.base.spec.max_pulse)
    cfg.shoulder.spec.min_pulse = _int_env("ARM_SHOULDER_MIN_PULSE", cfg.shoulder.spec.min_pulse)
    cfg.shoulder.spec.max_pulse = _int_env("ARM_SHOULDER_MAX_PULSE", cfg.shoulder.spec.max_pulse)
    cfg.elbow.spec.min_pulse = _int_env("ARM_ELBOW_MIN_PULSE", cfg.elbow.spec.min_pulse)
    cfg.elbow.spec.max_pulse = _int_env("ARM_ELBOW_MAX_PULSE", cfg.elbow.spec.max_pulse)
    cfg.gripper.spec.min_pulse = _int_env("ARM_GRIP_MIN_PULSE", cfg.gripper.spec.min_pulse)
    cfg.gripper.spec.max_pulse = _int_env("ARM_GRIP_MAX_PULSE", cfg.gripper.spec.max_pulse)
    # 角速度限制（度/秒）
    cfg.base.max_speed_dps = _float_env("ARM_SPEED_BASE", cfg.base.max_speed_dps)
    cfg.shoulder.max_speed_dps = _float_env("ARM_SPEED_SHOULDER", cfg.shoulder.max_speed_dps)
    cfg.elbow.max_speed_dps = _float_env("ARM_SPEED_ELBOW", cfg.elbow.max_speed_dps)
    cfg.gripper.max_speed_dps = _float_env("ARM_SPEED_GRIP", cfg.gripper.max_speed_dps)
    return cfg

class ArmKinematics:
    @staticmethod
    def yaw_from_xy(x_mm: float, y_mm: float) -> float:
        # 返回底座偏航角（度）
        return math.degrees(math.atan2(y_mm, x_mm))

    @staticmethod
    def ik_2link(px_mm: float, pz_mm: float, L1_mm: float, L2_mm: float, elbow_down: bool = True) -> Tuple[float, float]:
        """
        二维两连杆逆运动学（平面 x-z）：给定平面目标(px, pz)（以底座为原点，x为前向，z为垂直向上）
        返回(肩关节角deg, 肘关节角deg)，为几何角度，后续由offset/direction映射到舵机角。
        """
        d2 = px_mm * px_mm + pz_mm * pz_mm
        if d2 < 1e-9:
            raise ValueError("目标点过近，无法求解")
        # 肘角（几何外角）
        cos_elbow = (d2 - L1_mm * L1_mm - L2_mm * L2_mm) / (2.0 * L1_mm * L2_mm)
        cos_elbow = max(-1.0, min(1.0, cos_elbow))
        theta2 = math.acos(cos_elbow)  # [0, pi]
        # 肩角
        theta1 = math.atan2(pz_mm, px_mm) - math.atan2(L2_mm * math.sin(theta2), L1_mm + L2_mm * math.cos(theta2))
        shoulder_deg = math.degrees(theta1)
        # 肘关节返回为内角(弯曲程度)，常见舵机更易映射该值
        elbow_inner_deg = 180.0 - math.degrees(theta2)
        if not elbow_down:
            # 另一支解：在平面内对称
            elbow_inner_deg = 180.0 - elbow_inner_deg
        return shoulder_deg, elbow_inner_deg

class RobotArm:
    def __init__(self, cfg: ArmConfig):
        if ServoKit is None:
            raise RuntimeError(f"Adafruit ServoKit 导入失败: {_import_error}")
        self.cfg = cfg
        self.kit = ServoKit(channels=cfg.channels, address=cfg.i2c_address)
        # 绑定各通道
        self._servos = {
            "base": self.kit.servo[cfg.base.channel_index],
            "shoulder": self.kit.servo[cfg.shoulder.channel_index],
            "elbow": self.kit.servo[cfg.elbow.channel_index],
            "gripper": self.kit.servo[cfg.gripper.channel_index],
        }
        # 设置脉宽与行程
        for name, ch in [("base", cfg.base), ("shoulder", cfg.shoulder), ("elbow", cfg.elbow), ("gripper", cfg.gripper)]:
            s = self._servos[name]
            s.set_pulse_width_range(ch.spec.min_pulse, ch.spec.max_pulse)
            s.actuation_range = ch.spec.actuation_range
        # 当前逻辑角（未映射）
        self.state = {
            "base": cfg.base.home_deg,
            "shoulder": cfg.shoulder.home_deg,
            "elbow": cfg.elbow.home_deg,
            "gripper": cfg.gripper.home_deg,
        }
        self.home()

    def _apply_servo(self, name: str, logical_deg: float):
        ch_cfg: ServoChannelConfig = getattr(self.cfg, name)
        # 映射：servo_deg = offset + direction * logical_deg
        servo_deg = ch_cfg.offset_deg + ch_cfg.direction * logical_deg
        servo_deg = max(ch_cfg.soft_min_deg, min(ch_cfg.soft_max_deg, servo_deg))
        self._servos[name].angle = int(servo_deg)
        self.state[name] = float(logical_deg)

    def _move_multi_smooth(self, targets: dict, dt: float = 0.02):
        """
        多通道同步平滑移动，带角速度限幅
        - targets: { "base": deg, "shoulder": deg, "elbow": deg, "gripper": deg }
        - dt: 时间步长(秒)，默认50Hz
        """
        if not targets:
            return
        names = list(targets.keys())
        starts = {n: float(self.state[n]) for n in names}
        deltas = {n: float(targets[n]) - starts[n] for n in names}

        # 计算每路所需时间（角度差/最大角速度），取最大作为总时长
        durations = []
        for n in names:
            ch_cfg: ServoChannelConfig = getattr(self.cfg, n)
            max_dps = max(1e-3, float(ch_cfg.max_speed_dps))  # 防止除零
            durations.append(abs(deltas[n]) / max_dps)
        total_dur = max(durations) if durations else 0.0

        if total_dur <= dt:
            # 目标很近：直接到位，并做一个最小延时，避免瞬时跳变
            for n in names:
                self._apply_servo(n, float(targets[n]))
            time.sleep(dt)
            return

        steps = max(1, int(total_dur / dt))
        t0 = time.time()
        for i in range(1, steps + 1):
            alpha = i / steps
            for n in names:
                val = starts[n] + deltas[n] * alpha
                self._apply_servo(n, val)
            # 尽量恒定节拍
            next_t = t0 + i * dt
            now = time.time()
            if next_t > now:
                time.sleep(next_t - now)
        # 最终精确对齐目标
        for n in names:
            self._apply_servo(n, float(targets[n]))

    def home(self):
        # 回中位（平滑+限速）
        self._move_multi_smooth({
            "base": self.cfg.base.home_deg,
            "shoulder": self.cfg.shoulder.home_deg,
            "elbow": self.cfg.elbow.home_deg,
            "gripper": self.cfg.gripper.home_deg,
        }, dt=0.01)

    def set_joints(self, yaw_deg: float, shoulder_deg: float, elbow_deg: float):
        # 三关节同步平滑移动（自动按各自max_speed_dps限速）
        self._move_multi_smooth({
            "base": yaw_deg,
            "shoulder": shoulder_deg,
            "elbow": elbow_deg,
        }, dt=0.01)

    def set_gripper(self, grip_deg: float):
        # 爪子平滑移动
        self._move_multi_smooth({"gripper": grip_deg}, dt=0.01)

    def move_cartesian(self, x_mm: float, y_mm: float, z_mm: float = 0.0) -> Tuple[float, float, float]:
        """
        给定世界坐标(x, y, z)（单位mm），z为垂直高度。
        - yaw = atan2(y, x)
        - 在yaw后的前向平面上，目标平面坐标为(px, pz) = (sqrt(x^2+y^2), z)
        - 计算肩/肘角度，并下发到舵机
        返回(yaw, shoulder, elbow)（逻辑角度deg）
        """
        yaw = ArmKinematics.yaw_from_xy(x_mm, y_mm)
        px = math.hypot(x_mm, y_mm)
        shoulder, elbow = ArmKinematics.ik_2link(px, z_mm, self.cfg.L1_mm, self.cfg.L2_mm, self.cfg.elbow_down)
        self.set_joints(yaw, shoulder, elbow)
        return yaw, shoulder, elbow

    def sweep_demo(self, duration_s: float = 6.0):
        """
        简单演示：底座左右摆动，肩/肘做轻微周期运动
        """
        t0 = time.time()
        while time.time() - t0 < duration_s:
            t = time.time() - t0
            yaw = 90.0 + 45.0 * math.sin(2 * math.pi * t / 3.0)
            shoulder = 90.0 + 20.0 * math.sin(2 * math.pi * t / 2.0)
            elbow = 90.0 + 15.0 * math.sin(2 * math.pi * t / 2.5)
            self.set_joints(yaw, shoulder, elbow)
            time.sleep(0.02)

def _print_cfg(cfg: ArmConfig):
    print(f"PCA9685 addr=0x{cfg.i2c_address:02x}, channels={cfg.channels}")
    print(f"L1={cfg.L1_mm}mm, L2={cfg.L2_mm}mm, elbow_down={cfg.elbow_down}")
    for name in ("base", "shoulder", "elbow", "gripper"):
        ch: ServoChannelConfig = getattr(cfg, name)
        print(f"{name}: ch={ch.channel_index}, off={ch.offset_deg}, dir={ch.direction}, "
              f"soft=[{ch.soft_min_deg},{ch.soft_max_deg}], home={ch.home_deg}, "
              f"speed={ch.max_speed_dps}dps, "
              f"spec=(range={ch.spec.actuation_range}, pulse=[{ch.spec.min_pulse},{ch.spec.max_pulse}])")

def main():
    import argparse
    parser = argparse.ArgumentParser(description="4DOF 机械臂控制 - PCA9685 + ServoKit")
    sub = parser.add_subparsers(dest="cmd", required=False)

    parser.add_argument("--addr", type=lambda s: int(s, 0), default=None, help="PCA9685 I2C地址(如0x40)")
    parser.add_argument("--l1", type=float, default=None, help="L1长度(mm)")
    parser.add_argument("--l2", type=float, default=None, help="L2长度(mm)")
    parser.add_argument("--elbow-up", action="store_true", help="使用肘上解")

    p_home = sub.add_parser("home", help="回中位")
    p_cfg = sub.add_parser("cfg", help="打印当前配置")

    p_move_c = sub.add_parser("move-cartesian", help="按笛卡尔坐标移动")
    p_move_c.add_argument("--x", type=float, required=True, help="目标x(mm)")
    p_move_c.add_argument("--y", type=float, required=True, help="目标y(mm)")
    p_move_c.add_argument("--z", type=float, default=0.0, help="目标z(mm)")

    p_move_j = sub.add_parser("move-joints", help="按关节角移动(逻辑角度)")
    p_move_j.add_argument("--yaw", type=float, required=True, help="底座yaw(deg)")
    p_move_j.add_argument("--shoulder", type=float, required=True, help="肩(deg)")
    p_move_j.add_argument("--elbow", type=float, required=True, help="肘(deg)")

    p_grip = sub.add_parser("grip", help="控制机械爪角度")
    p_grip.add_argument("--deg", type=float, required=True, help="爪角(deg)")

    p_sweep = sub.add_parser("sweep", help="演示扫动")
    p_sweep.add_argument("--sec", type=float, default=6.0, help="持续秒数")

    args = parser.parse_args()
    cfg = build_config_from_env()
    if args.addr is not None:
        cfg.i2c_address = int(args.addr)
    if args.l1 is not None:
        cfg.L1_mm = float(args.l1)
    if args.l2 is not None:
        cfg.L2_mm = float(args.l2)
    if args.elbow_up:
        cfg.elbow_down = False

    _print_cfg(cfg)
    try:
        arm = RobotArm(cfg)
    except Exception as e:
        print(f"初始化失败：{e}")
        return

    if args.cmd == "home" or args.cmd is None:
        arm.home()
        print("已回中位")
        return
    if args.cmd == "cfg":
        return
    if args.cmd == "move-cartesian":
        sol = arm.move_cartesian(args.x, args.y, args.z)
        print(f"执行IK: yaw={sol[0]:.2f}, shoulder={sol[1]:.2f}, elbow={sol[2]:.2f}")
        return
    if args.cmd == "move-joints":
        arm.set_joints(args.yaw, args.shoulder, args.elbow)
        print("关节移动完成")
        return
    if args.cmd == "grip":
        arm.set_gripper(args.deg)
        print("抓手已设置")
        return
    if args.cmd == "sweep":
        arm.sweep_demo(duration_s=args.sec)
        print("演示完成")
        return

if __name__ == "__main__":
    main()