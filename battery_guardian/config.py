import json
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "battery-guardian"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULT_CONFIG = {
    "charge_limit_min": 50,
    "charge_limit_max": 100,
    "maintain_interval_days": 30,
    "maintain_on_day": 1,
    "maintain_hour": 10,
    "maintain_minute": 0,
    "auto_disconnect": True,
    "notify_enabled": True,
    "tray_icon": True,
    "monitor_interval_sec": 30,
}

def load() -> dict:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        if CONFIG_FILE.exists():
            data = json.loads(CONFIG_FILE.read_text())
            return {**DEFAULT_CONFIG, **data}
        CONFIG_FILE.write_text(json.dumps(DEFAULT_CONFIG, indent=2))
        return dict(DEFAULT_CONFIG)
    except Exception:
        return dict(DEFAULT_CONFIG)

def save(config: dict):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(config, indent=2))

def get_interval_display(days: int) -> str:
    if days == 1:
        return "每天"
    elif days == 7:
        return "每周"
    elif days == 30:
        return "每月"
    elif days == 90:
        return "每季度"
    else:
        return f"每{days}天"

def get_next_maintenance(config: dict) -> str:
    from datetime import datetime, timedelta
    now = datetime.now()
    interval = config.get("maintain_interval_days", 30)
    next_run = now + timedelta(days=interval)
    return next_run.strftime("%m月%d日 %H:%M")
