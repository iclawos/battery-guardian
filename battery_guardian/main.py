import gi
gi.require_version("Gtk", "3.0")

from gi.repository import Gtk, GLib

try:
    gi.require_version("AppIndicator3", "0.1")
    from gi.repository import AppIndicator3
    HAS_INDICATOR = True
except (ImportError, ValueError):
    HAS_INDICATOR = False
import signal
import sys
import os
from datetime import datetime, timedelta

from . import APP_NAME, APP_NAME_EN
from .backend import get_backend
from .config import load, save, get_interval_display, get_next_maintenance
from .license import license_manager
from .register import show_register_dialog

MAINTAIN_DISCHARGE_TARGET = 50
MAINTAIN_CHARGE_TARGET = 100

def notify_user(title: str, msg: str, urgent: bool = False):
    urgency = "critical" if urgent else "normal"
    os.system(f'notify-send -u {urgency} -a "{APP_NAME_EN}" "{title}" "{msg}" 2>/dev/null')

class BatteryHelperApp:
    def __init__(self):
        self.backend = get_backend()
        self.config = load()
        self.maintaining = False
        self.maintain_stage = None
        self.monitor_id = None
        self.window = None
        self.labels = {}
        self.spin_interval = None
        self.spin_min = None
        self.spin_max = None
        self.combo_interval = None
        self.btn_disconnect = None
        self.btn_connect = None
        self.btn_maintain = None
        self.label_status = None

        min_limit = self.backend.min_limit
        if self.config.get("charge_limit_min", min_limit) < min_limit:
            self.config["charge_limit_min"] = min_limit
            save(self.config)

        if self.config.get("auto_disconnect", True):
            target = self.config.get("charge_limit_min", min_limit)
            try:
                self.backend.set_limit(target)
            except Exception:
                pass

        GLib.idle_add(self._init_gui)

    def _init_gui(self):
        self.window = Gtk.Window(title=APP_NAME)
        self.window.set_default_size(500, 480)
        self.window.set_border_width(16)
        self.window.connect("delete-event", self._on_close)

        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.window.add(vbox)

        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header_box.set_halign(Gtk.Align.CENTER)
        header = Gtk.Label()
        badge = " 🔒" if not license_manager.is_pro else " ★"
        header.set_markup(f"<b>电池守护大师</b><small>{badge}</small>")
        header.set_padding(0, 4)
        header_box.pack_start(header, False, False, 0)
        vbox.pack_start(header_box, False, False, 0)

        notebook = Gtk.Notebook()
        vbox.pack_start(notebook, True, True, 0)

        notebook.append_page(self._build_status_page(), Gtk.Label(label="状态"))
        notebook.append_page(self._build_control_page(), Gtk.Label(label="控制"))
        notebook.append_page(self._build_settings_page(), Gtk.Label(label="设置"))

        self._setup_tray()

        self.window.show_all()
        self._refresh_status()
        self.monitor_id = GLib.timeout_add_seconds(self.config.get("monitor_interval_sec", 30), self._refresh_status)

    def _build_status_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)

        frame = Gtk.Frame(label="电池信息")
        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        grid.set_border_width(10)
        frame.add(grid)
        box.pack_start(frame, False, False, 0)

        fields = [
            ("状态", "status"), ("容量", "capacity"), ("电流", "current_now"),
            ("电压", "voltage_now"), ("循环次数", "cycle_count"),
            ("当前容量", "charge_now"), ("满充容量", "charge_full"),
            ("设计容量", "charge_full_design"), ("磨损度", "wear"),
            ("充电上限", "charge_limit"),
        ]

        self.labels.clear()
        for i, (label, key) in enumerate(fields):
            lbl = Gtk.Label(label=label + ":", xalign=1)
            val = Gtk.Label(label="--", xalign=0)
            self.labels[key] = val
            grid.attach(lbl, 0, i, 1, 1)
            grid.attach(val, 1, i, 1, 1)

        frame_label = "维护信息" + ("" if license_manager.is_pro else " (免费版)")
        maintenance_frame = Gtk.Frame(label=frame_label)
        maint_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        maint_box.set_border_width(10)
        maintenance_frame.add(maint_box)
        box.pack_start(maintenance_frame, False, False, 0)

        self.label_maintain_status = Gtk.Label(label="未执行维护", xalign=0)
        maint_box.pack_start(self.label_maintain_status, False, False, 0)

        if not license_manager.is_pro:
            lbl_upgrade = Gtk.Label(
                label="<a href='#'>升级专业版解锁自动维护</a>",
                xalign=0, use_markup=True
            )
            lbl_upgrade.connect("activate-link", lambda w: self._show_register(None))
            maint_box.pack_start(lbl_upgrade, False, False, 0)

        return box

    def _build_control_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        self.btn_disconnect = Gtk.Button(label="断开电池")
        self.btn_disconnect.connect("clicked", self._on_disconnect)
        btn_box.pack_start(self.btn_disconnect, True, True, 0)

        self.btn_connect = Gtk.Button(label="接通电池")
        self.btn_connect.connect("clicked", self._on_connect)
        btn_box.pack_start(self.btn_connect, True, True, 0)

        box.pack_start(btn_box, False, False, 0)

        if not license_manager.is_pro:
            self.btn_maintain = Gtk.Button(label="🔒 自动维护循环 (专业版)")
            self.btn_maintain.connect("clicked", lambda w: self._show_register())
        else:
            self.btn_maintain = Gtk.Button(label="立即执行维护循环")
            self.btn_maintain.connect("clicked", self._on_maintain)
        box.pack_start(self.btn_maintain, False, False, 0)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        box.pack_start(sep, False, False, 8)

        self.label_status = Gtk.Label(label="", xalign=0)
        self.label_status.set_use_markup(True)
        box.pack_start(self.label_status, False, False, 0)

        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_show_text(True)
        box.pack_start(self.progress_bar, False, False, 0)

        info_frame = Gtk.Frame(label="说明")
        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        info_box.set_border_width(10)
        info_frame.add(info_box)
        box.pack_start(info_frame, False, False, 0)

        info_text = Gtk.Label(
            label=(
                "断开电池: 设充电上限为 50% (电池高于 50% 时不充电)\n"
                "接通电池: 设充电上限为 100% (允许充满)\n"
                "维护循环: 充满 → 放电到 50% → 再充满 → 断开"
            ),
            xalign=0, wrap=True
        )
        info_box.pack_start(info_text, False, False, 0)

        return box

    def _build_settings_page(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)

        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        box.pack_start(grid, False, False, 0)

        row = 0

        lbl = Gtk.Label(label="维护间隔:", xalign=1)
        self.combo_interval = Gtk.ComboBoxText()
        intervals = [
            ("7", "每周"), ("14", "每两周"), ("30", "每月"),
            ("60", "每两月"), ("90", "每季度"),
        ]
        for val, text in intervals:
            self.combo_interval.append(val, text)
        current_interval = str(self.config.get("maintain_interval_days", 30))
        self.combo_interval.set_active_id(current_interval)
        grid.attach(lbl, 0, row, 1, 1)
        grid.attach(self.combo_interval, 1, row, 1, 1)
        row += 1

        _min, _max = self.backend.min_limit, self.backend.max_limit
        lbl = Gtk.Label(label="断开时充电上限:", xalign=1)
        if license_manager.is_pro:
            self.spin_min = Gtk.SpinButton.new_with_range(_min, _max, 5)
            self.spin_min.set_value(self.config.get("charge_limit_min", _min))
        else:
            self.spin_min = Gtk.SpinButton.new_with_range(_min, _max, 5)
            self.spin_min.set_value(_min)
            self.spin_min.set_sensitive(False)
        grid.attach(lbl, 0, row, 1, 1)
        grid.attach(self.spin_min, 1, row, 1, 1)
        row += 1

        lbl = Gtk.Label(label="维护时充电上限:", xalign=1)
        if license_manager.is_pro:
            self.spin_max = Gtk.SpinButton.new_with_range(_min, _max, 5)
            self.spin_max.set_value(self.config.get("charge_limit_max", _max))
        else:
            self.spin_max = Gtk.SpinButton.new_with_range(_min, _max, 5)
            self.spin_max.set_value(_max)
            self.spin_max.set_sensitive(False)
        grid.attach(lbl, 0, row, 1, 1)
        grid.attach(self.spin_max, 1, row, 1, 1)
        row += 1

        lbl = Gtk.Label(label="监控间隔(秒):", xalign=1)
        self.spin_interval = Gtk.SpinButton.new_with_range(10, 300, 10)
        self.spin_interval.set_value(self.config.get("monitor_interval_sec", 30))
        grid.attach(lbl, 0, row, 1, 1)
        grid.attach(self.spin_interval, 1, row, 1, 1)
        row += 1

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        box.pack_start(sep, False, False, 8)

        btn_save = Gtk.Button(label="保存设置")
        btn_save.connect("clicked", self._on_save_settings)
        box.pack_start(btn_save, False, False, 0)

        return box

    def _setup_tray(self):
        menu = Gtk.Menu()

        item_status = Gtk.MenuItem(label="显示窗口")
        item_status.connect("activate", lambda w: self.window.present())
        menu.append(item_status)

        item_disconnect = Gtk.MenuItem(label="断开电池")
        item_disconnect.connect("activate", lambda w: self._on_disconnect(None))
        menu.append(item_disconnect)

        item_connect = Gtk.MenuItem(label="接通电池")
        item_connect.connect("activate", lambda w: self._on_connect(None))
        menu.append(item_connect)

        if license_manager.is_pro:
            item_maintain = Gtk.MenuItem(label="维护循环")
            item_maintain.connect("activate", lambda w: self._on_maintain(None))
            menu.append(item_maintain)

        if not license_manager.is_pro:
            item_register = Gtk.MenuItem(label="激活专业版")
            item_register.connect("activate", lambda w: self._show_register())
            menu.append(item_register)

        menu.append(Gtk.SeparatorMenuItem())

        item_quit = Gtk.MenuItem(label="退出")
        item_quit.connect("activate", lambda w: Gtk.main_quit())
        menu.append(item_quit)

        menu.show_all()

        if HAS_INDICATOR:
            try:
                self.indicator = AppIndicator3.Indicator.new(
                    APP_NAME_EN,
                    "battery-full-charging",
                    AppIndicator3.IndicatorCategory.HARDWARE,
                )
                self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
                self.indicator.set_menu(menu)
                return
            except Exception:
                pass

        try:
            self.tray_icon = Gtk.StatusIcon()
            self.tray_icon.set_from_icon_name("battery-full-charging")
            self.tray_icon.set_title(APP_NAME)
            self.tray_icon.set_tooltip_text(APP_NAME)
            self.tray_icon.connect("activate", lambda w: self.window.present())
            self.tray_icon.connect("popup-menu", lambda w, b, t: menu.popup(None, None, None, None, b, t))
        except Exception:
            pass

    def _show_register(self, widget=None):
        show_register_dialog(self.window)
        if license_manager.is_pro:
            notify_user("专业版已激活", "请重启应用以解锁全部功能")
        self._refresh_status()

    def _on_close(self, widget, event):
        self.window.hide()
        return True

    def _on_disconnect(self, widget):
        target = int(self.spin_min.get_value()) if self.spin_min else self.config.get("charge_limit_min", self.backend.min_limit)
        self._set_limit_with_feedback(target, "断开")
        GLib.idle_add(self._refresh_status)

    def _on_connect(self, widget):
        target = int(self.spin_max.get_value()) if self.spin_max else self.config.get("charge_limit_max", self.backend.max_limit)
        self._set_limit_with_feedback(target, "接通")
        GLib.idle_add(self._refresh_status)

    def _set_limit_with_feedback(self, target: int, action: str):
        try:
            self.backend.set_limit(target)
            notify_user(f"电池{action}", f"充电上限已设为 {target}%")
            if self.label_status:
                self.label_status.set_markup(f"<b>{action}成功</b>: 充电上限 = {target}%")
        except NotImplementedError as e:
            notify_user("不支持", str(e))
            if self.label_status:
                self.label_status.set_markup(f"<span color='red'>不支持: {e}</span>")
        except Exception as e:
            notify_user("设置失败", str(e), urgent=True)
            if self.label_status:
                self.label_status.set_markup(f"<span color='red'>失败: {e}</span>")

    def _on_maintain(self, widget):
        if self.maintaining:
            return
        self.maintaining = True
        self.maintain_stage = "charge"
        self.btn_maintain.set_sensitive(False)
        self.btn_disconnect.set_sensitive(False)
        self.btn_connect.set_sensitive(False)
        self.label_status.set_markup("<b>维护循环进行中...</b>")
        GLib.idle_add(self._maintain_charge)

    def _maintain_charge(self):
        max_limit = int(self.spin_max.get_value()) if self.spin_max else self.config.get("charge_limit_max", self.backend.max_limit)
        try:
            self.backend.set_limit(max_limit)
            notify_user("电池维护", f"充电上限已设为 {max_limit}%，等待充满...")
        except Exception as e:
            self._maintain_done(f"设置充电上限失败: {e}")
            return

        self.progress_bar.set_fraction(0)
        self.progress_bar.set_text("充电中...")
        GLib.timeout_add_seconds(10, self._check_charge_complete)

    def _check_charge_complete(self):
        status = self.backend.get_status()
        capacity = self.backend.get_capacity()
        max_limit = int(self.spin_max.get_value()) if self.spin_max else self.config.get("charge_limit_max", self.backend.max_limit)

        if capacity > 0 and max_limit > 0:
            self.progress_bar.set_fraction(min(capacity / max_limit, 1.0))
            self.progress_bar.set_text(f"充电中: {capacity}%")

        self.label_status.set_markup(f"<b>充电中:</b> {capacity}% (上限 {max_limit}%)")

        if status != "Charging" and capacity >= max_limit - 2:
            notify_user("电池维护", f"电池已充满 ({capacity}%)，请拔掉AC电源放电到 50%")
            self.label_status.set_markup(f"<b>已充满!</b> 请拔掉AC电源放电到 50%")
            self.progress_bar.set_fraction(1.0)
            self.progress_bar.set_text("已充满，等待放电...")

            self.maintain_stage = "discharge"
            GLib.timeout_add_seconds(60, self._check_discharge)
            return False

        return True

    def _check_discharge(self):
        capacity = self.backend.get_capacity()
        self.label_status.set_markup(f"<b>放电中:</b> {capacity}% (目标 50%)")

        if capacity > 0:
            self.progress_bar.set_fraction(1.0 - (max(capacity, 50) - 50) / 50)
            self.progress_bar.set_text(f"放电中: {capacity}%")

        if capacity <= 50:
            self.label_status.set_markup(f"<b>已放电到 {capacity}%!</b> 请插入AC电源开始充电")
            notify_user("电池维护", f"电池已放电到 {capacity}%，请插入AC电源")
            self.progress_bar.set_text(f"放电完成: {capacity}%")

            self.maintain_stage = "recharge"
            GLib.timeout_add_seconds(30, self._check_recharge)
            return False

        if capacity <= 55:
            notify_user("电池维护", f"放电中: {capacity}%，即将达到目标 50%")

        return True

    def _check_recharge(self):
        status = self.backend.get_status()
        capacity = self.backend.get_capacity()
        max_limit = int(self.spin_max.get_value()) if self.spin_max else self.config.get("charge_limit_max", self.backend.max_limit)

        self.label_status.set_markup(f"<b>再次充电:</b> {capacity}% (上限 {max_limit}%)")
        self.progress_bar.set_fraction(min(capacity / max_limit, 1.0))
        self.progress_bar.set_text(f"再次充电: {capacity}%")

        if status != "Charging" and capacity >= max_limit - 2:
            notify_user("电池维护", f"维护完成！电池已充到 {capacity}%，准备断开")
            self.label_status.set_markup(f"<b>维护完成!</b> 电池已充到 {capacity}%")

            if self.config.get("auto_disconnect", True):
                min_limit = int(self.spin_min.get_value()) if self.spin_min else self.config.get("charge_limit_min", self.backend.min_limit)
                try:
                    self.backend.set_limit(min_limit)
                    notify_user("电池维护", f"自动断开电池 (上限={min_limit}%)")
                except Exception:
                    pass

            self.progress_bar.set_fraction(1.0)
            self.progress_bar.set_text(f"维护完成: {capacity}%")
            self._maintain_done(None)
            return False

        return True

    def _maintain_done(self, error_msg: str = None):
        self.maintaining = False
        self.maintain_stage = None
        self.btn_maintain.set_sensitive(True)
        self.btn_disconnect.set_sensitive(True)
        self.btn_connect.set_sensitive(True)
        if error_msg:
            self.label_status.set_markup(f"<span color='red'>维护失败: {error_msg}</span>")
        GLib.idle_add(self._refresh_status)

    def _on_save_settings(self, widget):
        try:
            self.config["maintain_interval_days"] = int(self.combo_interval.get_active_id())
            self.config["charge_limit_min"] = int(self.spin_min.get_value())
            self.config["charge_limit_max"] = int(self.spin_max.get_value())
            self.config["monitor_interval_sec"] = int(self.spin_interval.get_value())
            save(self.config)

            if self.monitor_id:
                GLib.source_remove(self.monitor_id)
            self.monitor_id = GLib.timeout_add_seconds(
                self.config.get("monitor_interval_sec", 30), self._refresh_status
            )

            notify_user("设置已保存", f"间隔: {get_interval_display(self.config['maintain_interval_days'])}")
        except Exception as e:
            notify_user("保存失败", str(e), urgent=True)

    def _refresh_status(self):
        try:
            info = self.backend.get_info()
            for key, label in self.labels.items():
                val = info.get(key, "--")
                if key == "charge_limit" and isinstance(val, (int, float)) and val >= 0:
                    label.set_markup(f"{int(val)}%")
                elif key == "wear":
                    label.set_markup(f"{int(val)}%")
                else:
                    label.set_text(str(val))

            status = info.get("status", "Unknown")
            capacity = info.get("capacity", "?")
            limit = info.get("charge_limit", -1)

            icon_name = "battery-full-charging"
            if status == "Charging":
                icon_name = "battery-full-charging"
            elif status == "Not charging" or status == "Discharging":
                cap = self.backend.get_capacity()
                if cap < 25:
                    icon_name = "battery-low"
                elif cap < 50:
                    icon_name = "battery-good"
                elif cap < 75:
                    icon_name = "battery-good"

            if HAS_INDICATOR and hasattr(self, 'indicator'):
                self.indicator.set_icon(icon_name)
            if hasattr(self, 'tray_icon'):
                self.tray_icon.set_from_icon_name(icon_name)

            if not self.maintaining:
                next_maint = get_next_maintenance(self.config)
                self.label_maintain_status.set_markup(
                    f"<b>状态:</b> {status} | <b>容量:</b> {capacity}% | "
                    f"<b>上限:</b> {limit}% | <b>下次维护:</b> {next_maint}"
                )

        except Exception:
            pass
        return True


def run():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = BatteryHelperApp()
    Gtk.main()
