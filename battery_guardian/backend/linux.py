import os
import subprocess
from pathlib import Path
from typing import Optional
from . import BatteryBackend

SYSFS_POWER_SUPPLY = Path("/sys/class/power_supply")
PROC_ACPI_CALL = Path("/proc/acpi/call")
SUDO_PREFIX = "sudo -n"


def _find_battery() -> Optional[Path]:
    if not SYSFS_POWER_SUPPLY.exists():
        return None
    for d in sorted(SYSFS_POWER_SUPPLY.iterdir()):
        type_file = d / "type"
        if type_file.exists() and type_file.read_text().strip() == "Battery":
            return d
    return None


class LinuxBackend(BatteryBackend):
    name = "linux (sysfs)"

    def __init__(self):
        self._detected_min: Optional[int] = None

    @staticmethod
    def detect() -> bool:
        bat = _find_battery()
        return bat is not None

    def has_charge_control(self) -> bool:
        try:
            return (self._bat_path() / "charge_control_end_threshold").exists()
        except Exception:
            return False

    def _bat_path(self) -> Path:
        bat = _find_battery()
        if bat is None:
            raise RuntimeError("No battery found")
        return bat

    def _probe_min_limit(self) -> int:
        try:
            threshold = self._bat_path() / "charge_control_end_threshold"
            for probe in [50, 55, 60, 65, 70, 75, 80]:
                cmd = f'echo {probe} | {SUDO_PREFIX} tee "{threshold}" >/dev/null'
                subprocess.run(cmd, shell=True, timeout=10)
                actual = int(threshold.read_text().strip())
                if actual == probe:
                    cmd = f'echo 100 | {SUDO_PREFIX} tee "{threshold}" >/dev/null'
                    subprocess.run(cmd, shell=True, timeout=10)
                    return probe
            return 80
        except Exception:
            return 50

    @property
    def min_limit(self) -> int:
        if self._detected_min is None:
            self._detected_min = self._probe_min_limit()
        return self._detected_min

    @property
    def max_limit(self) -> int:
        return 100

    def get_limit(self) -> Optional[int]:
        if not self.has_charge_control():
            return None
        try:
            val = (self._bat_path() / "charge_control_end_threshold").read_text().strip()
            return int(val)
        except Exception:
            return None

    def set_limit(self, percent: int) -> bool:
        if not self.has_charge_control():
            raise NotImplementedError(
                "Battery charge control is not supported on this device.\n"
                "Only monitoring is available."
            )
        min_l = self.min_limit
        if percent < min_l or percent > self.max_limit:
            raise ValueError(f"Limit must be {min_l}-{self.max_limit}")
        try:
            threshold = self._bat_path() / "charge_control_end_threshold"
            cmd = f'echo {percent} | {SUDO_PREFIX} tee "{threshold}" >/dev/null'
            subprocess.run(cmd, shell=True, check=True, timeout=10)
            actual = self.get_limit()
            if actual != percent:
                print(f"Warning: charge limit clamped to {actual} (requested {percent})")
            return actual is not None
        except Exception:
            return False

    def get_info(self) -> dict:
        info = {}
        try:
            bat = self._bat_path()
            for key in ["status", "capacity", "current_now", "charge_full",
                         "charge_full_design", "charge_now", "cycle_count", "voltage_now",
                         "energy_full", "energy_full_design", "energy_now", "power_now"]:
                path = bat / key
                if path.exists():
                    val = path.read_text().strip()
                    if key in ("charge_full", "charge_full_design",
                               "energy_full", "energy_full_design"):
                        val = f"{int(val) // 1000} mAh"
                    elif key in ("current_now", "power_now"):
                        val = f"{int(val) / 1000:.0f} mA"
                    elif key == "voltage_now":
                        val = f"{int(val) / 1000:.0f} mV"
                    info[key] = val
        except Exception:
            pass
        limit = self.get_limit()
        if limit is not None:
            info["charge_limit"] = limit
        wear = self.get_wear()
        if wear is not None:
            info["wear"] = wear
        return info

    def get_status(self) -> str:
        try:
            return (self._bat_path() / "status").read_text().strip()
        except Exception:
            return "Unknown"

    def get_capacity(self) -> int:
        try:
            return int((self._bat_path() / "capacity").read_text().strip())
        except Exception:
            return -1

    def get_wear(self) -> Optional[int]:
        try:
            bat = self._bat_path()
            for full_key, design_key in [("charge_full", "charge_full_design"),
                                          ("energy_full", "energy_full_design")]:
                full_path = bat / full_key
                design_path = bat / design_key
                if full_path.exists() and design_path.exists():
                    full_val = int(full_path.read_text().strip())
                    design_val = int(design_path.read_text().strip())
                    if design_val > 0:
                        return max(0, min(100, int((1 - full_val / design_val) * 100)))
        except Exception:
            pass
        return None
