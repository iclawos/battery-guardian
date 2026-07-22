from . import APP_NAME
from .license import license_manager, _get_machine_id


def show_register_dialog(parent=None):
    import tkinter as tk
    from tkinter import ttk, messagebox

    if parent is None:
        root = tk.Tk()
        root.withdraw()
        parent = root

    dialog = tk.Toplevel(parent)
    dialog.title("激活专业版")
    dialog.geometry("420x320")
    dialog.resizable(False, False)
    if parent:
        dialog.transient(parent)
        dialog.grab_set()

    main_frame = ttk.Frame(dialog, padding=16)
    main_frame.pack(fill="both", expand=True)

    ttk.Label(main_frame, text=f"{APP_NAME} · 专业版",
              font=("", 11, "bold")).pack(pady=(0, 8))

    ttk.Label(main_frame, text="将以下机器码发送给开发者，\n"
              "获取激活码后粘贴到下方",
              justify="left").pack(anchor="w")

    mid_frame = ttk.LabelFrame(main_frame, text="机器码", padding=4)
    mid_frame.pack(fill="x", pady=8)

    mid_entry = ttk.Entry(mid_frame, font=("Courier", 9))
    mid_entry.insert(0, _get_machine_id())
    mid_entry.config(state="readonly")
    mid_entry.pack(fill="x")

    ttk.Label(main_frame, text="激活码:", anchor="w").pack(anchor="w")

    key_var = tk.StringVar()
    key_entry = ttk.Entry(main_frame, textvariable=key_var,
                          font=("Courier", 9))
    key_entry.pack(fill="x", pady=(0, 8))
    key_entry.focus()

    msg_var = tk.StringVar()
    msg_label = ttk.Label(main_frame, textvariable=msg_var,
                          foreground="red")
    msg_label.pack(anchor="w")

    sep = ttk.Separator(main_frame, orient="horizontal")
    sep.pack(fill="x", pady=8)

    btn_frame = ttk.Frame(main_frame)
    btn_frame.pack(fill="x")

    def on_buy():
        messagebox.showinfo(
            "获取方式",
            f"机器码: {_get_machine_id()}\n\n"
            "请通过以下方式购买激活码：\n"
            "• 爱发电: https://afdian.com/a/battery-guardian\n"
            "• 邮件: guardian@battery-guardian.app\n\n"
            "定价: 月度 9.9元 / 年度 49.9元 / 终身 99.9元",
            parent=dialog
        )

    def on_activate():
        key = key_var.get().strip()
        if not key:
            msg_var.set("请输入激活码")
            return
        if license_manager.activate(key):
            msg_var.set("")
            messagebox.showinfo("激活成功", "专业版已激活！请重启应用", parent=dialog)
            dialog.destroy()
        else:
            msg_var.set("激活码无效或已过期")

    def on_close():
        dialog.destroy()

    ttk.Button(btn_frame, text="如何获取激活码？",
               command=on_buy).pack(side="left")
    ttk.Button(btn_frame, text="取消",
               command=on_close).pack(side="right", padx=(4, 0))
    ttk.Button(btn_frame, text="激活",
               command=on_activate).pack(side="right", padx=4)

    dialog.protocol("WM_DELETE_WINDOW", on_close)
    dialog.wait_window()

