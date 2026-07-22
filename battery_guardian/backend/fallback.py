from typing import Optional
from . import BatteryBackend


class FallbackBackend(BatteryBackend):
    name = "fallback (read-only)"

    def get_limit(self) -> Optional[int]:
        return None

    def set_limit(self, percent: int) -> bool:
        raise NotImplementedError(
            "Battery charge control is not supported on this device.\n"
            "Only monitoring is available."
        )

    def get_info(self) -> dict:
        return {}

    def get_status(self) -> str:
        return "Unknown"

    def get_capacity(self) -> int:
        return -1

    def get_wear(self) -> Optional[int]:
        return None
