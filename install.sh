#!/bin/bash
# 安装电池守护大师
set -e

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
LAUNCHER="$PROJECT_DIR/battery-guardian.sh"
DESKTOP_FILE="$PROJECT_DIR/battery-guardian.desktop"
AUTOSTART_DIR="$HOME/.config/autostart"
APPLICATIONS_DIR="$HOME/.local/share/applications"

echo "========== 安装电池守护大师 =========="

# 检查依赖
echo "检查依赖..."
python3 -c "import gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk" 2>/dev/null || {
    echo "错误: 需要 python3-gi (GTK3)"
    echo "请运行: sudo apt install -y python3-gi gir1.2-gtk-3.0"
    exit 1
}

python3 -c "import gi; gi.require_version('AppIndicator3', '0.1'); from gi.repository import AppIndicator3" 2>/dev/null || {
    echo "提示: AppIndicator3 未安装，系统托盘将使用 Gtk.StatusIcon"
}

if [ ! -f /proc/acpi/call ]; then
    echo "警告: acpi_call 模块未安装"
    echo "请运行: sudo apt install -y acpi-call-dkms && sudo modprobe acpi_call"
fi

# 设置启动脚本
chmod +x "$LAUNCHER"

# 安装 desktop 文件到 applications
mkdir -p "$APPLICATIONS_DIR"
cp "$DESKTOP_FILE" "$APPLICATIONS_DIR/battery-guardian.desktop"
echo "✓ Desktop 文件已安装到 $APPLICATIONS_DIR"

# 安装到自动启动
mkdir -p "$AUTOSTART_DIR"
cp "$DESKTOP_FILE" "$AUTOSTART_DIR/battery-guardian.desktop"
echo "✓ 已添加到开机自启动"

echo ""
echo "========== 安装完成 =========="
echo "运行: $LAUNCHER"
echo "或从应用程序菜单启动 '电池守护大师'"
echo ""
echo "首次使用请设置 sudo 免密码:"
echo "  sudo visudo -f /etc/sudoers.d/battery-guardian"
echo "  添加: jack ALL=(ALL) NOPASSWD: /sbin/modprobe acpi_call"
