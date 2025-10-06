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



# 4DOF 机械臂控制（Raspberry Pi + PCA9685 + ServoKit）

本项目提供使用树莓派与 PCA9685 PWM 驱动板控制 4 自由度机械臂的一整套控制系统：
- 底座（Yaw，SG90）
- 肩关节（Shoulder，MG996R）
- 肘关节（Elbow，SG90）
- 机械爪（Gripper，SG90）

核心文件：
- 控制核心与逆运动学：[`robot_arm.py`](robot_arm.py)
- 机械臂 TUI（键盘交互）：[`arm_tui.py`](arm_tui.py)
- 单舵机 TUI（调试用）：[`servo_tui.py`](servo_tui.py)

支持功能：
- 二维两连杆逆运动学（参数化连杆长度 L1/L2）
- 逻辑角度到舵机角度的映射（偏置、方向、软限位）
- 关节空间与笛卡尔空间控制
- 机械爪角度控制
- CLI 与 TUI 交互
- 环境变量覆盖通道/脉宽/偏置/限位/长度等

## 硬件

- 树莓派（已启用 I2C）
- PCA9685 16 通道 PWM 驱动板（默认 I2C 地址 0x40）
- 舵机：
  - 底座 SG90（默认通道 0）
  - 肩关节 MG996R（默认通道 1）
  - 肘关节 SG90（默认通道 2）
  - 机械爪 SG90（默认通道 3）
- 外部电源为舵机供电（强烈建议，不要直接由树莓派 5V 供电），电源地与树莓派地共地

接线要点：
- PCA9685 V+ 接舵机电源正，GND 接舵机电源负；树莓派 GND 必须与 PCA9685 GND 共地
- 树莓派 I2C：SDA -> PCA9685 SDA，SCL -> PCA9685 SCL
- 舵机插在对应通道（默认 0/1/2/3），可用环境变量修改

## 安装

项目使用 uv 管理依赖（或自行使用 pip 安装相同依赖）。

```bash
# 安装依赖
uv sync
# 或（在树莓派上）
# pip install adafruit-blinka adafruit-circuitpython-servokit rpi-gpio adafruit-circuitpython-ads1x15
```

依赖关键库：
- Adafruit-Blinka
- adafruit-circuitpython-servokit
- RPi.GPIO（部分树莓派系统用于底层）

确保启用 I2C：
```bash
sudo raspi-config  # Interface Options -> I2C -> Enable
sudo reboot
```

## 运行

提供三种入口（已在 [`pyproject.toml`](pyproject.toml) 中配置 console scripts）：
- 机械臂 TUI：`arm-tui`
- 机械臂 CLI：`robot-arm`
- 单舵机 TUI（调试）：`servo-tui`

示例：
```bash
# 直接运行 TUI（推荐先用此进行基准调试）
uv run arm-tui

# 或运行 CLI 查看当前配置
uv run robot-arm cfg

# 回中位
uv run robot-arm home

# 关节空间移动（逻辑角）
uv run robot-arm move-joints --yaw 90 --shoulder 80 --elbow 100

# 笛卡尔空间移动（单位：mm）
uv run robot-arm move-cartesian --x 150 --y 0 --z 50

# 扫动演示（6 秒）
uv run robot-arm sweep --sec 6

# 仅单舵机 TUI（用于一个通道的舵机快速调试）
uv run servo-tui
```

说明：
- 使用 uv 运行会在项目环境内触发 console scripts；如不使用 uv，可先 `pip install -e .` 安装本地包后，直接执行 `arm-tui` / `robot-arm` / `servo-tui`。
- 若未安装为包，也可直接执行脚本：
  - `uv run python robot_arm.py ...`
  - `uv run python arm_tui.py`
  - `uv run python servo_tui.py`

## 配置与环境变量

无需修改代码即可通过环境变量覆盖关键参数（重启程序生效）：

I2C/通道：
- `PCA9685_ADDR`：PCA9685 I2C 地址（默认 0x40，可用 0x40/64 等格式）
- `PCA9685_CHANNELS`：通道总数（默认 16）
- `ARM_CH_BASE`：底座通道（默认 0）
- `ARM_CH_SHOULDER`：肩通道（默认 1）
- `ARM_CH_ELBOW`：肘通道（默认 2）
- `ARM_CH_GRIP`：爪通道（默认 3）

几何尺寸：
- `ARM_L1_MM`：连杆 1（肩-肘）长度，默认 110.0 mm
- `ARM_L2_MM`：连杆 2（肘-末端）长度，默认 100.0 mm

偏置/方向（逻辑角 -> 舵机角 映射：servo = offset + direction * logical）：
- `ARM_OFF_BASE` / `ARM_DIR_BASE`
- `ARM_OFF_SHOULDER` / `ARM_DIR_SHOULDER`
- `ARM_OFF_ELBOW` / `ARM_DIR_ELBOW`
- `ARM_OFF_GRIP` / `ARM_DIR_GRIP`
  - `direction` 取值 +1 或 -1

软限位（应用在舵机角度上，防止越界）：
- `ARM_MIN_BASE` / `ARM_MAX_BASE`
- `ARM_MIN_SHOULDER` / `ARM_MAX_SHOULDER`
- `ARM_MIN_ELBOW` / `ARM_MAX_ELBOW`
- `ARM_MIN_GRIP` / `ARM_MAX_GRIP`

Home 逻辑角度（回中位时的逻辑角）：
- `ARM_HOME_BASE` / `ARM_HOME_SHOULDER` / `ARM_HOME_ELBOW` / `ARM_HOME_GRIP`

脉宽范围（微秒）：
- `ARM_BASE_MIN_PULSE` / `ARM_BASE_MAX_PULSE`（SG90 默认 500/2500）
- `ARM_SHOULDER_MIN_PULSE` / `ARM_SHOULDER_MAX_PULSE`（MG996R 默认 500/2500）
- `ARM_ELBOW_MIN_PULSE` / `ARM_ELBOW_MAX_PULSE`（SG90 默认 500/2500）
- `ARM_GRIP_MIN_PULSE` / `ARM_GRIP_MAX_PULSE`（SG90 默认 500/2500）

导出示例：
```bash
export PCA9685_ADDR=0x40
export ARM_CH_BASE=0
export ARM_CH_SHOULDER=1
export ARM_CH_ELBOW=2
export ARM_CH_GRIP=3

export ARM_L1_MM=110
export ARM_L2_MM=100

export ARM_OFF_BASE=90
export ARM_OFF_SHOULDER=90
export ARM_OFF_ELBOW=90
export ARM_OFF_GRIP=90

export ARM_DIR_BASE=1
export ARM_DIR_SHOULDER=1
export ARM_DIR_ELBOW=1
export ARM_DIR_GRIP=1

export ARM_MIN_SHOULDER=0
export ARM_MAX_SHOULDER=180
# 其他参数按需设置…
```

## 使用建议与安全注意

- 首次上电前，机械臂应处于接近“中位”姿态（各关节几何角 ~90°），以避免越界。
- 强烈建议外部供电驱动舵机，并确保足够电流（MG996R 启动电流较大）。
- 初次运行建议：
  1) 使用 `uv run robot-arm home` 让舵机到 home 逻辑角；
  2) 通过 `arm-tui` 或 `move-joints` 以小步进缓慢调整；
  3) 根据实际物理安装，微调偏置 `ARM_OFF_*` 与方向 `ARM_DIR_*`；
  4) 设置合理软限位 `ARM_MIN_* / ARM_MAX_*` 防止打到机械限位；
  5) 逐步尝试 `move-cartesian`，如果 IK 失败或不可达，会报错提示。
- 若运动异常或抖动明显，立即断电检查舵机供电与地线连接，确认脉宽范围是否匹配。

## 标定流程（推荐）

1) 断电，将机械臂置于安全姿态（靠近中位）。
2) 上电后执行：
   ```bash
   uv run robot-arm home
   ```
3) 若几何零位不一致，调整偏置：
   ```bash
   export ARM_OFF_SHOULDER=88  # 示例
   export ARM_OFF_ELBOW=95
   uv run robot-arm home
   ```
4) 若旋转方向相反，设置方向 `ARM_DIR_* = -1`，再回中确认。
5) 设置软限位，避免打到机械结构或线缆牵拉：
   ```bash
   export ARM_MIN_SHOULDER=15
   export ARM_MAX_SHOULDER=165
   ```
6) 逐步尝试 `move-joints` 和 `move-cartesian`，观察姿态是否正确。
7) 根据实际连杆长度测量，设置 `ARM_L1_MM/ARM_L2_MM`，提升 IK 精度。

## 逆运动学模型与坐标约定

- 世界坐标：
  - x：底座前向
  - y：底座左正右负（使用 `atan2(y, x)` 计算 yaw）
  - z：竖直向上
- 规划流程：
  - yaw = atan2(y, x)
  - 在 yaw 后的前向平面内进行二维 IK：目标为 (px, pz) = (sqrt(x^2 + y^2), z)
  - 二连杆（L1/L2）求解肩/肘角
- IK 求解位于 [`robot_arm.py`](robot_arm.py) 中，由 CLI/TUI 自动调用

## 故障排查

- 导入失败（Adafruit ServoKit）：确认已在树莓派运行、I2C 已启用、依赖已安装
- 舵机不动：检查外部电源与共地、脉宽范围是否过窄、通道索引是否正确
- 姿态异常：调整偏置/方向；必要时减小步进观察
- IK 失败：目标不可达或过近，尝试减小半径或改变高度；检查 L1/L2 是否正确
