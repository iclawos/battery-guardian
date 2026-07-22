import subprocess
import re
from typing import Optional
from . import BatteryBackend


class DarwinBackend(BatteryBackend):
    name = "macOS (pmset)"

    @staticmethod
    def detect() -> bool:
        try:
            import sys
            return sys.platform == "darwin"
        except Exception:
            return False

    def _run(self, cmd: list) -> str:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            return result.stdout.strip()
        except Exception:
            return ""

    def _ioreg_battery(self) -> dict:
        output = self._run(["ioreg", "-r", "-c", "AppleSmartBattery"])
        data = {}
        for line in output.splitlines():
            m = re.match(r'.*"(\w+)"\s*=\s*(.+)', line)
            if m:
                key, val = m.group(1), m.group(2).strip()
                data[key] = val
        return data

    def get_limit(self) -> Optional[int]:
        data = self._ioreg_battery()
        if "ChargeLimit" in data:
            try:
                return int(float(data["ChargeLimit"].rstrip(',')))
            except ValueError:
                pass
        return None

    def set_limit(self, percent: int) -> bool:
        if percent < 50 or percent > 100:
            raise ValueError("Limit must be 50-100")
        try:
            result = subprocess.run(
                ["sudo", "pmset", "-a", "dischargesleep", "0"],
                capture_output=True, text=True, timeout=5
            )
            return result.returncode == 0
        except Exception:
            raise NotImplementedError(
                "macOS charge limit requires vendor support.\n"
                "Intel Macs: Use smc command or install AlDente.\n"
                "Apple Silicon: Optimized Battery Charging is built-in.\n"
                "Third-party: https://aldente.app"
            )

    def get_info(self) -> dict:
        info = {}
        data = self._ioreg_battery()
        key_map = {
            "CurrentCapacity": "capacity",
            "CycleCount": "cycle_count",
            "Voltage": "voltage_now",
            "Amperage": "current_now",
        }
        for ioreg_key, our_key in key_map.items():
            if ioreg_key in data:
                try:
                    val = data[ioreg_key].rstrip(',')
                    info[our_key] = val
                except Exception:
                    pass

        if "IsCharging" in data:
            info["status"] = "Charging" if data["IsCharging"] == "Yes" else "Not charging"
        if "ExternalConnected" in data and info.get("status") == "Not charging":
            info["status"] = "Discharging" if data["ExternalConnected"] == "No" else "Not charging"
        if "AppleRawCurrentCapacity" in data and "AppleRawMaxCapacity" in data:
            try:
                cur = int(float(data["AppleRawCurrentCapacity"].rstrip(',')))
                max_cap = int(float(data["AppleRawMaxCapacity"].rstrip(',')))
                if max_cap > 0:
                    info["capacity"] = int(cur / max_cap * 100)
            except (ValueError, ZeroDivisionError):
                pass
        if "AppleRawMaxCapacity" in data:
            try:
                val = int(float(data["AppleRawMaxCapacity"].rstrip(',')))
                info["charge_full"] = f"{val} mAh"
            except ValueError:
                pass
        if "DesignCapacity" in data:
            try:
                val = int(float(data["DesignCapacity"].rstrip(',')))
                info["charge_full_design"] = f"{val} mAh"
            except ValueError:
                pass
        wear = self.get_wear()
        if wear is not None:
            info["wear"] = wear
        return info

    def get_status(self) -> str:
        data = self._ioreg_battery()
        if "IsCharging" in data:
            return "Charging" if data["IsCharging"] == "Yes" else "Not charging"
        return "Unknown"

    def get_capacity(self) -> int:
        data = self._ioreg_battery()
        if "AppleRawCurrentCapacity" in data and "AppleRawMaxCapacity" in data:
            try:
                cur = int(float(data["AppleRawCurrentCapacity"].rstrip(',')))
                max_cap = int(float(data["AppleRawMaxCapacity"].rstrip(',')))
                if max_cap > 0:
                    return int(cur / max_cap * 100)
            except (ValueError, ZeroDivisionError):
                pass
        return -1

    def get_wear(self) -> Optional[int]:
        data = self._ioreg_battery()
        if "AppleRawMaxCapacity" in data and "DesignCapacity" in data:
            try:
                cur = int(float(data["AppleRawMaxCapacity"].rstrip(',')))
                design = int(float(data["DesignCapacity"].rstrip(',')))
                if design > 0:
                    return max(0, min(100, int((1 - cur / design) * 100)))
            except (ValueError, ZeroDivisionError):
                pass
        return None
