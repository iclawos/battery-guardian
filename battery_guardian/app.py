import sys
import os
import signal
import threading
from datetime import datetime, timedelta
from typing import Optional

from . import APP_NAME, APP_NAME_EN, APP_DESC
from .backend import get_backend
from .config import load, save, get_interval_display, get_next_maintenance
from .license import license_manager
from .register import show_register_dialog

if sys.platform == "linux":
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib

try:
    import tkinter as tk
    from tkinter import ttk, messagebox
except ImportError:
    tk = None
    ttk = None
    messagebox = None


def notify(title: str, msg: str, urgent: bool = False):
    if sys.platform == "linux":
        urgency = "critical" if urgent else "normal"
        os.system(f'notify-send -u {urgency} -a "{APP_NAME_EN}" "{title}" "{msg}" 2>/dev/null')
    elif sys.platform == "darwin":
        os.system(f'osascript -e \'display notification "{msg}" with title "{title}"\'')
    elif sys.platform == "win32":
        try:
            from plyer import notification
            notification.notify(title=title, message=msg, app_name=APP_NAME_EN)
        except ImportError:
            pass


def get_notify_backend():
    if sys.platform == "linux":
        return "notify-send"
    elif sys.platform == "darwin":
        return "osascript"
    elif sys.platform == "win32":
        return "plyer"
    return None


class BatteryGuardianApp:
    def __init__(self):
        if tk is None:
            raise ImportError("tkinter not available")

        self.backend = get_backend()
        self.config = load()
        self.maintaining = False
        self.maintain_stage: Optional[str] = None
        self.monitor_after_id: Optional[str] = None

        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.geometry("520x500")
        self.root.resizable(False, False)
        if sys.platform == "win32":
            self.root.iconbitmap(default="")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build_ui()
        self._setup_tray()
        self._refresh_status()
        self._schedule_monitor()
        self.root.mainloop()

    def _build_ui(self):
        header = tk.Label(self.root, text=f"{APP_NAME}",
                          font=("", 12, "bold"), pady=6)
        badge = " 🔒" if not license_manager.is_pro else " ★"
        header.config(text=f"{APP_NAME}{badge}")
        header.pack()

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=8, pady=4)

        self._build_status_page(notebook)
        self._build_control_page(notebook)
        self._build_settings_page(notebook)

        # Status bar
        self.status_bar = tk.Label(self.root, text="",
                                   anchor="w", padx=8, font=("", 8))
        self.status_bar.pack(fill="x", side="bottom")

    def _build_status_page(self, notebook):
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="状态")

        # Battery info
        info_frame = ttk.LabelFrame(frame, text="电池信息", padding=8)
        info_frame.pack(fill="x", padx=8, pady=4)

        self.labels = {}
        fields = [
            ("状态", "status"), ("容量", "capacity"), ("电流", "current_now"),
            ("电压", "voltage_now"), ("循环次数", "cycle_count"),
            ("当前容量", "charge_now"), ("满充容量", "charge_full"),
            ("设计容量", "charge_full_design"), ("磨损度", "wear"),
            ("充电上限", "charge_limit"),
        ]
        for i, (label, key) in enumerate(fields):
            lbl = tk.Label(info_frame, text=f"{label}:", anchor="e", width=12)
            lbl.grid(row=i, column=0, sticky="e", padx=(0, 4))
            val = tk.Label(info_frame, text="--", anchor="w")
            val.grid(row=i, column=1, sticky="w")
            self.labels[key] = val

        # Maintenance info
        maint_frame = ttk.LabelFrame(
            frame, text="维护信息" + ("" if license_manager.is_pro else " (免费版)"),
            padding=8
        )
        maint_frame.pack(fill="x", padx=8, pady=4)

        self.lbl_maint_status = tk.Label(maint_frame, text="未执行维护", anchor="w")
        self.lbl_maint_status.pack(fill="x")

        if not license_manager.is_pro:
            link = tk.Label(maint_frame, text="升级专业版解锁自动维护",
                           fg="blue", cursor="hand2")
            link.pack(anchor="w")
            link.bind("<Button-1>", lambda e: self._show_register())

    def _build_control_page(self, notebook):
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="控制")

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill="x", padx=8, pady=4)

        self.btn_disconnect = ttk.Button(btn_frame, text="断开电池",
                                         command=self._on_disconnect)
        self.btn_disconnect.pack(side="left", fill="x", expand=True, padx=2)

        self.btn_connect = ttk.Button(btn_frame, text="接通电池",
                                      command=self._on_connect)
        self.btn_connect.pack(side="left", fill="x", expand=True, padx=2)

        if license_manager.is_pro:
            self.btn_maintain = ttk.Button(frame, text="立即执行维护循环",
                                           command=self._on_maintain)
        else:
            self.btn_maintain = ttk.Button(frame, text="🔒 自动维护循环 (专业版)",
                                           command=self._show_register)
        self.btn_maintain.pack(fill="x", padx=8, pady=4)

        sep = ttk.Separator(frame, orient="horizontal")
        sep.pack(fill="x", padx=8, pady=8)

        self.lbl_control_status = tk.Label(frame, text="", anchor="w",
                                           font=("", 9))
        self.lbl_control_status.pack(fill="x", padx=8)

        self.progress = ttk.Progressbar(frame, length=400, mode="determinate")
        self.progress.pack(padx=8, pady=4)

        self.lbl_progress = tk.Label(frame, text="", font=("", 8))
        self.lbl_progress.pack()

        # Info
        info_frame = ttk.LabelFrame(frame, text="说明", padding=8)
        info_frame.pack(fill="x", padx=8, pady=4)
        info_text = tk.Label(info_frame, text=(
            "断开电池: 设充电上限为 50% (电池高于 50% 时不充电)\n"
            "接通电池: 设充电上限为 100% (允许充满)\n"
            "维护循环: 充满 → 放电到 50% → 再充满 → 断开"
        ), justify="left", anchor="w")
        info_text.pack(fill="x")

    def _build_settings_page(self, notebook):
        frame = ttk.Frame(notebook)
        notebook.add(frame, text="设置")

        settings_frame = ttk.Frame(frame, padding=12)
        settings_frame.pack(fill="x")

        row = 0
        ttk.Label(settings_frame, text="维护间隔:").grid(
            row=row, column=0, sticky="e", padx=(0, 8), pady=4)

        self.combo_interval = ttk.Combobox(settings_frame, state="readonly", width=14)
        intervals = [("7", "每周"), ("14", "每两周"), ("30", "每月"),
                     ("60", "每两月"), ("90", "每季度")]
        self.combo_interval["values"] = [f"{v}|{t}" for v, t in intervals]
        current = str(self.config.get("maintain_interval_days", 30))
        for item in self.combo_interval["values"]:
            if item.startswith(current + "|"):
                self.combo_interval.set(item)
                break
        self.combo_interval.grid(row=row, column=1, sticky="w", pady=4)
        row += 1

        if license_manager.is_pro:
            ttk.Label(settings_frame, text="断开时充电上限:").grid(
                row=row, column=0, sticky="e", padx=(0, 8), pady=4)
            self.spin_min = tk.Spinbox(settings_frame, from_=self.backend.min_limit,
                                       to=self.backend.max_limit, increment=5, width=8)
            self.spin_min.delete(0, "end")
            self.spin_min.insert(0, str(self.config.get("charge_limit_min",
                                                         self.backend.min_limit)))
            self.spin_min.grid(row=row, column=1, sticky="w", pady=4)
            row += 1

            ttk.Label(settings_frame, text="维护时充电上限:").grid(
                row=row, column=0, sticky="e", padx=(0, 8), pady=4)
            self.spin_max = tk.Spinbox(settings_frame, from_=self.backend.min_limit,
                                       to=self.backend.max_limit, increment=5, width=8)
            self.spin_max.delete(0, "end")
            self.spin_max.insert(0, str(self.config.get("charge_limit_max", 100)))
            self.spin_max.grid(row=row, column=1, sticky="w", pady=4)
            row += 1
        else:
            self.spin_min = None
            self.spin_max = None

        ttk.Label(settings_frame, text="监控间隔(秒):").grid(
            row=row, column=0, sticky="e", padx=(0, 8), pady=4)
        self.spin_interval = tk.Spinbox(settings_frame, from_=10, to=300,
                                        increment=10, width=8)
        self.spin_interval.delete(0, "end")
        self.spin_interval.insert(0, str(self.config.get("monitor_interval_sec", 30)))
        self.spin_interval.grid(row=row, column=1, sticky="w", pady=4)
        row += 1

        ttk.Button(frame, text="保存设置", command=self._on_save_settings)\
            .pack(pady=8)

    def _setup_tray(self):
        if sys.platform == "linux":
            try:
                gi.require_version("AppIndicator3", "0.1")
                from gi.repository import AppIndicator3
                self._setup_indicator()
                return
            except (ImportError, ValueError):
                pass
        self._setup_tk_tray()

    def _setup_indicator(self):
        from gi.repository import AppIndicator3, Gtk
        menu = Gtk.Menu()
        items = [
            ("显示窗口", lambda w: self.root.deiconify()),
            ("断开电池", lambda w: self._on_disconnect()),
            ("接通电池", lambda w: self._on_connect()),
        ]
        if license_manager.is_pro:
            items.append(("维护循环", lambda w: self._on_maintain()))
        if not license_manager.is_pro:
            items.append(("激活专业版", lambda w: self._show_register()))
        items.append((None, None))
        items.append(("退出", lambda w: self._quit()))

        for label, cb in items:
            if label is None:
                menu.append(Gtk.SeparatorMenuItem())
            else:
                item = Gtk.MenuItem(label=label)
                item.connect("activate", cb)
                menu.append(item)
        menu.show_all()

        self.indicator = AppIndicator3.Indicator.new(
            APP_NAME_EN, "battery-full-charging",
            AppIndicator3.IndicatorCategory.HARDWARE)
        self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self.indicator.set_menu(menu)

    def _setup_tk_tray(self):
        self.tray_icon = None
        try:
            if sys.platform == "win32":
                from .tray_win32 import setup_win32_tray
                setup_win32_tray(self)
                return
            elif sys.platform == "darwin":
                self.root.createcommand("tkAboutDialog", self._show_about)
        except Exception:
            pass

    def _show_register(self):
        show_register_dialog(self.root)
        if license_manager.is_pro:
            notify("专业版已激活", "请重启应用以解锁全部功能")
        self._rebuild_ui()

    def _rebuild_ui(self):
        for widget in self.root.winfo_children():
            widget.destroy()
        self._build_ui()

    def _on_close(self):
        self.root.withdraw()

    def _quit(self):
        if self.monitor_after_id:
            self.root.after_cancel(self.monitor_after_id)
        self.root.quit()
        self.root.destroy()

    def _on_disconnect(self):
        target = self.backend.min_limit
        if self.spin_min and license_manager.is_pro:
            try:
                target = int(self.spin_min.get())
            except ValueError:
                pass
        self._set_limit(target, "断开")

    def _on_connect(self):
        target = self.backend.max_limit
        if self.spin_max and license_manager.is_pro:
            try:
                target = int(self.spin_max.get())
            except ValueError:
                pass
        self._set_limit(target, "接通")

    def _set_limit(self, target: int, action: str):
        try:
            self.backend.set_limit(target)
            notify(f"电池{action}", f"充电上限已设为 {target}%")
            self.lbl_control_status.config(text=f"{action}成功: 充电上限 = {target}%")
        except NotImplementedError as e:
            msgbox = tk.Toplevel(self.root)
            msgbox.title("不支持")
            tk.Label(msgbox, text=str(e), wraplength=350, justify="left",
                     padx=16, pady=16).pack()
            ttk.Button(msgbox, text="关闭",
                       command=msgbox.destroy).pack(pady=8)
        except Exception as e:
            notify("设置失败", str(e), urgent=True)
            self.lbl_control_status.config(text=f"失败: {e}")

    def _on_maintain(self):
        if self.maintaining:
            return
        self.maintaining = True
        self.maintain_stage = "charge"
        self.btn_maintain.config(state="disabled")
        self.btn_disconnect.config(state="disabled")
        self.btn_connect.config(state="disabled")
        self.lbl_control_status.config(text="维护循环进行中...")
        self.root.after(100, self._maintain_charge)

    def _maintain_charge(self):
        max_limit = self.backend.max_limit
        if self.spin_max and license_manager.is_pro:
            try:
                max_limit = int(self.spin_max.get())
            except ValueError:
                pass
        try:
            self.backend.set_limit(max_limit)
            notify("电池维护", f"充电上限已设为 {max_limit}%，等待充满...")
        except Exception as e:
            self._maintain_done(f"设置充电上限失败: {e}")
            return

        self.progress["value"] = 0
        self.lbl_progress.config(text="充电中...")
        self.root.after(10000, self._check_charge_complete)

    def _check_charge_complete(self):
        status = self.backend.get_status()
        capacity = self.backend.get_capacity()
        max_limit = self.backend.max_limit
        if self.spin_max and license_manager.is_pro:
            try:
                max_limit = int(self.spin_max.get())
            except ValueError:
                pass

        if capacity > 0 and max_limit > 0:
            self.progress["value"] = min(capacity / max_limit * 100, 100)
            self.lbl_progress.config(text=f"充电中: {capacity}%")
        self.lbl_control_status.config(
            text=f"充电中: {capacity}% (上限 {max_limit}%)")

        if status != "Charging" and capacity >= max_limit - 2:
            notify("电池维护", f"已充满 ({capacity}%)，请拔掉AC电源放电到 50%")
            self.lbl_control_status.config(text="已充满! 请拔掉AC电源放电到 50%")
            self.progress["value"] = 100
            self.lbl_progress.config(text="已充满，等待放电...")
            self.maintain_stage = "discharge"
            self.root.after(60000, self._check_discharge)
            return

        self.root.after(10000, self._check_charge_complete)

    def _check_discharge(self):
        capacity = self.backend.get_capacity()
        self.lbl_control_status.config(
            text=f"放电中: {capacity}% (目标 50%)")
        if capacity > 0:
            pct = 100 - min(max(capacity - 50, 0) / 50 * 100, 100)
            self.progress["value"] = pct
            self.lbl_progress.config(text=f"放电中: {capacity}%")

        if capacity <= 50:
            self.lbl_control_status.config(
                text=f"已放电到 {capacity}%! 请插入AC电源开始充电")
            notify("电池维护", f"电池已放电到 {capacity}%，请插入AC电源")
            self.lbl_progress.config(text=f"放电完成: {capacity}%")
            self.maintain_stage = "recharge"
            self.root.after(30000, self._check_recharge)
            return

        if capacity <= 55:
            notify("电池维护", f"放电中: {capacity}%，即将达到目标 50%")
        self.root.after(60000, self._check_discharge)

    def _check_recharge(self):
        status = self.backend.get_status()
        capacity = self.backend.get_capacity()
        max_limit = self.backend.max_limit
        if self.spin_max and license_manager.is_pro:
            try:
                max_limit = int(self.spin_max.get())
            except ValueError:
                pass

        self.lbl_control_status.config(
            text=f"再次充电: {capacity}% (上限 {max_limit}%)")
        if capacity > 0 and max_limit > 0:
            self.progress["value"] = min(capacity / max_limit * 100, 100)
            self.lbl_progress.config(text=f"再次充电: {capacity}%")

        if status != "Charging" and capacity >= max_limit - 2:
            notify("电池维护", f"维护完成！电池已充到 {capacity}%，准备断开")
            self.lbl_control_status.config(text=f"维护完成! {capacity}%")

            if self.config.get("auto_disconnect", True):
                min_limit = self.backend.min_limit
                if self.spin_min and license_manager.is_pro:
                    try:
                        min_limit = int(self.spin_min.get())
                    except ValueError:
                        pass
                try:
                    self.backend.set_limit(min_limit)
                    notify("电池维护", f"自动断开 (上限={min_limit}%)")
                except Exception:
                    pass

            self.progress["value"] = 100
            self.lbl_progress.config(text=f"维护完成: {capacity}%")
            self._maintain_done(None)
            return

        self.root.after(30000, self._check_recharge)

    def _maintain_done(self, error_msg: str = None):
        self.maintaining = False
        self.maintain_stage = None
        self.btn_maintain.config(state="normal")
        self.btn_disconnect.config(state="normal")
        self.btn_connect.config(state="normal")
        if error_msg:
            self.lbl_control_status.config(text=f"维护失败: {error_msg}")
        self._refresh_status()

    def _on_save_settings(self):
        try:
            val = self.combo_interval.get()
            self.config["maintain_interval_days"] = int(val.split("|")[0])
            if license_manager.is_pro and self.spin_min:
                self.config["charge_limit_min"] = int(self.spin_min.get())
            if license_manager.is_pro and self.spin_max:
                self.config["charge_limit_max"] = int(self.spin_max.get())
            self.config["monitor_interval_sec"] = int(self.spin_interval.get())
            save(self.config)
            self._schedule_monitor()
            notify("设置已保存",
                   f"间隔: {get_interval_display(self.config['maintain_interval_days'])}")
        except Exception as e:
            notify("保存失败", str(e), urgent=True)

    def _schedule_monitor(self):
        if self.monitor_after_id:
            self.root.after_cancel(self.monitor_after_id)
        interval = self.config.get("monitor_interval_sec", 30) * 1000
        self._refresh_status()
        self.monitor_after_id = self.root.after(interval, self._schedule_monitor)

    def _refresh_status(self):
        try:
            info = self.backend.get_info()
            for key, label in self.labels.items():
                val = info.get(key, "--")
                if key in ("charge_limit", "wear") and isinstance(val, (int, float)):
                    label.config(text=f"{val}%")
                else:
                    label.config(text=str(val))

            status = info.get("status", "Unknown")
            capacity = info.get("capacity", "?")
            limit = info.get("charge_limit", "?")

            if not self.maintaining:
                next_maint = get_next_maintenance(self.config)
                self.lbl_maint_status.config(
                    text=f"状态: {status} | 容量: {capacity}% | "
                         f"上限: {limit}% | 下次维护: {next_maint}")

            self.status_bar.config(
                text=f"后端: {self.backend.name} | 版本: {__import__('.', fromlist=['']).APP_VERSION}")
        except Exception:
            pass

    def _show_about(self):
        messagebox.showinfo(
            f"关于 {APP_NAME}",
            f"{APP_NAME} v{__import__('.', fromlist=['']).APP_VERSION}\n\n"
            f"{APP_DESC}\n\n"
            f"后端: {self.backend.name}\n"
            f"平台: {sys.platform}"
        )


def run():
    try:
        BatteryGuardianApp()
    except KeyboardInterrupt:
        pass
