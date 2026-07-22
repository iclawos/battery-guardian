import platform
import sys
from typing import Optional


class BatteryBackend:
    """Abstract base for platform-specific battery charge control."""

    name: str = "generic"

    @staticmethod
    def detect() -> bool:
        return False

    def get_limit(self) -> Optional[int]:
        return None

    def set_limit(self, percent: int) -> bool:
        raise NotImplementedError

    def get_info(self) -> dict:
        return {}

    def get_status(self) -> str:
        return "Unknown"

    def get_capacity(self) -> int:
        return -1

    def get_wear(self) -> Optional[int]:
        return None

    @property
    def min_limit(self) -> int:
        return 0

    @property
    def max_limit(self) -> int:
        return 100


def get_backend() -> BatteryBackend:
    system = sys.platform
    if system == "linux":
        from .linux import LinuxBackend
        if LinuxBackend.detect():
            return LinuxBackend()
    elif system == "win32":
        from .windows import WindowsBackend
        if WindowsBackend.detect():
            return WindowsBackend()
    elif system == "darwin":
        from .darwin import DarwinBackend
        if DarwinBackend.detect():
            return DarwinBackend()

    from .fallback import FallbackBackend
    return FallbackBackend()
