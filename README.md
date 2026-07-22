# 电池守护大师 (Battery Guardian)

笔记本电脑电池保护工具。对电池充电进行个性化控制与维护，实现电池保护。

## 概述

锂离子电池长期保持 100% 满电会加速老化。本工具通过 ACPI 控制充电上限，实现：
- 日常断开电池（上限 50%），保护电池寿命
- 月度维护循环：充满 → 放电到 50% → 再充满（活化电池）
- GTK 图形界面 + 系统托盘 + 桌面通知

## 安装

```bash
cd ~/battery-guardian
./install.sh
```

安装后：
- 桌面启动器：`~/.local/share/applications/battery-guardian.desktop`
- 开机自启：`~/.config/autostart/battery-guardian.desktop`
- 从应用菜单启动"电池守护大师"

## 使用方法

### 主窗口

启动后显示三个标签页：

| 标签页 | 功能 |
|--------|------|
| 状态 | 电池实时信息（状态、容量、电流、电压、循环次数、磨损度等） |
| 控制 | 断开/接通电池、立即执行维护循环、进度显示 |
| 设置 | 维护间隔、充电上限范围、监控频率 |

### 系统托盘

右键托盘图标可快速操作：
- 显示窗口
- 断开电池
- 接通电池
- 维护循环
- 退出

### 操作说明

**断开电池**
- 充电上限设为 50%
- 若当前容量高于 50%，立即停止充电
- 适合日常使用，保护电池寿命

**接通电池**
- 充电上限设为 100%
- 允许电池充满
- 适合需要携带外出时

**维护循环**（每月执行一次）
1. 设上限 100% → 等待充满
2. 通知拔掉 AC 电源，使用电池放电到 50%
3. 通知插入 AC 电源，等待再次充满
4. 自动断开电池（上限 50%）

### 设置选项

| 选项 | 说明 |
|------|------|
| 维护间隔 | 7/14/30/60/90 天 |
| 断开时充电上限 | 日常状态的充电上限（默认 50%） |
| 维护时充电上限 | 维护时的充电上限（默认 100%） |
| 监控间隔 | 界面刷新频率（秒） |

## 技术原理

通过 ACPI 调用 FUJ02E3 设备的 S006 方法设置 EC（嵌入式控制器）中的充电上限寄存器：

```
读取:   FUNC(0x1006, 0x21, 0x21, 0)          → 返回当前上限值
写入:   FUNC(0x1006, 0x21, value*0x100+0x20, 0)  → 设上限为 value%
```

- 充电上限范围：50%~100%（EC 固件限制，不可低于 50%）
- 电池高于上限 → 立即停止充电
- 电池低于上限（且有迟滞）→ 恢复充电
- 设置即时生效，无需重启

### 依赖

- `acpi-call-dkms` — ACPI 方法调用内核模块
- `python3-gi` + `gir1.2-gtk-3.0` — GTK3 Python 绑定
- `sudo` 权限执行 acpi_call

## 跨平台支持

| 平台 | GUI | 充电控制 | 状态监控 |
|------|-----|----------|----------|
| Linux (Fujitsu) | GTK3 或 tkinter | ✅ acpi_call (50-100%) | ✅ sysfs |
| Windows | tkinter | ⚠️ 需厂商驱动 (WMI) | ✅ WMI |
| macOS | tkinter | ⚠️ 需第三方 (AlDente) | ✅ ioreg |

**充电控制**因平台而异：
- **Linux** (Fujitsu FMV): ACPI `FUNC` 调用，完整支持
- **Windows**: 读取 WMI `Win32_Battery`；写入需厂商驱动（Fujitsu Power Save Utility / Lenovo Vantage / ASUS MyASUS）
- **macOS**: 读取 `ioreg -c AppleSmartBattery`；写入需 `smc` 命令或第三方工具

## 文件结构

```
~/
├── battery-guardian/
│   ├── battery_guardian/
│   │   ├── __init__.py       # 应用信息
│   │   ├── __main__.py       # 入口 (Linux → GTK, 其他 → tkinter)
│   │   ├── main.py           # Linux GTK3 GUI + 系统托盘
│   │   ├── app.py            # 跨平台 tkinter GUI
│   │   ├── backend/
│   │   │   ├── __init__.py   # 后端自动检测 + 加载
│   │   │   ├── base.py       # 抽象基类
│   │   │   ├── linux.py      # Linux: acpi_call 实现
│   │   │   ├── windows.py    # Windows: WMI 实现
│   │   │   ├── darwin.py     # macOS: ioreg/pmset 实现
│   │   │   └── fallback.py   # 降级只读模式
│   │   ├── config.py         # 配置读写
│   │   ├── license.py        # 许可证管理
│   │   └── register.py       # 激活对话框
│   ├── battery-guardian.sh     # 启动脚本
│   ├── battery-guardian.desktop
│   └── install.sh
│
├── .config/
│   └── battery-guardian/
│       ├── config.json       # 配置文件
│       └── license.json      # 许可证文件
```

## 与 bash 版的关系

`~/Desktop/battery_maintain.sh` 是基础功能版本，适合无图形界面环境使用。
`电池守护大师` 是其 GTK 图形化升级版，提供系统托盘、桌面通知、定时维护等功能。

## 常见问题

**Q: 设置后电池不充电了？**
A: 这是正常的。充电上限低于当前容量时，EC 会停止充电。设回 100% 并等容量自然下降 3-5% 后会恢复。

**Q: 设 0% 能彻底断开吗？**
A: 该型号 EC 最小支持 50%。设 50% 时若当前容量高于 50% 就不充电，效果等同于断开。

**Q: 维护循环需要一直开着软件吗？**
A: 是的。维护过程需后台监控电池容量变化。系统托盘运行即可。

## 许可

MIT
