import subprocess
from typing import Optional
from . import BatteryBackend


class WindowsBackend(BatteryBackend):
    name = "windows (WMI)"

    @staticmethod
    def detect() -> bool:
        try:
            import sys
            return sys.platform == "win32"
        except Exception:
            return False

    def _wmi_query(self, query: str) -> list:
        try:
            result = subprocess.run(
                ["powershell", "-Command", query],
                capture_output=True, text=True, timeout=10
            )
            lines = [l.strip() for l in result.stdout.splitlines() if l.strip()]
            return lines
        except Exception:
            return []

    def _get_battery(self) -> Optional[dict]:
        lines = self._wmi_query(
            "Get-WmiObject Win32_Battery | "
            "Select-Object EstimatedChargeRemaining, Status, "
            "FullChargeCapacity, DesignCapacity, CycleCount, "
            "BatteryStatus, Voltage | ConvertTo-Csv -NoTypeInformation"
        )
        if len(lines) < 2:
            return None
        headers = [h.strip('"') for h in lines[0].split(",")]
        values = [v.strip('"') for v in lines[1].split(",")]
        return dict(zip(headers, values))

    def get_limit(self) -> Optional[int]:
        """Windows Fujitsu charge limit via powercfg or WMI."""
        try:
            result = subprocess.run(
                ["powercfg", "/getdcsettingindex", "SCHEME_CURRENT", "SUB_BATTERY", "BATACTIONCRIT"],
                capture_output=True, text=True, timeout=5
            )
            return None  # powercfg doesn't have charge limit
        except Exception:
            pass
        return None

    def set_limit(self, percent: int) -> bool:
        """Windows charge control is vendor-specific.
        Falls back to displaying instructions.
        """
        raise NotImplementedError(
            "Windows charge control requires vendor-specific drivers.\n"
            "For Fujitsu: Install Fujitsu Power Save Utility.\n"
            "For Lenovo: Use Lenovo Vantage.\n"
            "For ASUS: Use MyASUS.\n"
            "This app will auto-detect when support is available."
        )

    def get_info(self) -> dict:
        info = {}
        bat = self._get_battery()
        if bat:
            if "EstimatedChargeRemaining" in bat:
                info["capacity"] = bat["EstimatedChargeRemaining"]
            if "Status" in bat:
                s = bat["Status"]
                if s == "2":
                    info["status"] = "Discharging"
                elif s == "3" or s == "6" or s == "9":
                    info["status"] = "Charging"
                elif s == "1":
                    info["status"] = "Not charging"
                else:
                    info["status"] = f"Unknown ({s})"
            if "FullChargeCapacity" in bat:
                try:
                    val = int(bat["FullChargeCapacity"])
                    info["charge_full"] = f"{val} mWh"
                except ValueError:
                    pass
            if "DesignCapacity" in bat:
                try:
                    val = int(bat["DesignCapacity"])
                    info["charge_full_design"] = f"{val} mWh"
                except ValueError:
                    pass
            if "CycleCount" in bat:
                info["cycle_count"] = bat["CycleCount"]
            if "Voltage" in bat:
                try:
                    val = int(bat["Voltage"])
                    info["voltage_now"] = f"{val} mV"
                except ValueError:
                    pass
            if "FullChargeCapacity" in bat and "DesignCapacity" in bat:
                try:
                    full = int(bat["FullChargeCapacity"])
                    design = int(bat["DesignCapacity"])
                    if design > 0:
                        info["wear"] = max(0, min(100, int((1 - full / design) * 100)))
                except (ValueError, ZeroDivisionError):
                    pass
        return info

    def get_status(self) -> str:
        bat = self._get_battery()
        if bat and "Status" in bat:
            s = bat["Status"]
            if s == "2":
                return "Discharging"
            elif s in ("3", "6", "9"):
                return "Charging"
            elif s == "1":
                return "Not charging"
        return "Unknown"

    def get_capacity(self) -> int:
        bat = self._get_battery()
        if bat and "EstimatedChargeRemaining" in bat:
            try:
                return int(bat["EstimatedChargeRemaining"])
            except ValueError:
                pass
        return -1

    def get_wear(self) -> Optional[int]:
        bat = self._get_battery()
        if bat and "FullChargeCapacity" in bat and "DesignCapacity" in bat:
            try:
                full = int(bat["FullChargeCapacity"])
                design = int(bat["DesignCapacity"])
                if design > 0:
                    return max(0, min(100, int((1 - full / design) * 100)))
            except (ValueError, ZeroDivisionError):
                pass
        return None
