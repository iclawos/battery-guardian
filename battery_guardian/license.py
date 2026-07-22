import hashlib
import hmac
import json
import platform
from datetime import date
from pathlib import Path

LICENSE_DIR = Path.home() / ".config" / "battery-guardian"
LICENSE_FILE = LICENSE_DIR / "license.json"

HMAC_KEY = b"bhp-signing-key-2026-v1"

FREE_FEATURES = {"view_status", "manual_connect", "manual_disconnect",
                 "tray_icon", "basic_settings"}
PRO_FEATURES = {"auto_maintain", "custom_limits", "scheduled_maintain",
                "profiles", "history", "trends"}


def _get_machine_id() -> str:
    parts = []
    for path in ["/sys/devices/virtual/dmi/id/product_name",
                  "/sys/devices/virtual/dmi/id/product_uuid",
                  "/sys/devices/virtual/dmi/id/board_serial"]:
        p = Path(path)
        if p.exists():
            try:
                parts.append(p.read_text().strip())
            except Exception:
                pass
    if not parts:
        parts.append(platform.node())
    raw = "|".join(parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _canonicalize(data: dict) -> str:
    keys = sorted(k for k in data if k != "signature")
    return "&".join(f"{k}={data[k]}" for k in keys)


def _sign(data: dict) -> str:
    return hmac.new(HMAC_KEY, _canonicalize(data).encode(), hashlib.sha256).hexdigest()


def _verify(data: dict, sig: str) -> bool:
    return hmac.compare_digest(_sign(data), sig)


def generate_license_key(machine_id: str) -> str:
    data = {
        "machine_id": machine_id,
        "tier": "pro",
        "issued": date.today().isoformat(),
        "expires": date(date.today().year + 1, date.today().month, date.today().day).isoformat(),
    }
    sig = _sign(data)
    return f"{machine_id}:{sig}"


class LicenseManager:
    def __init__(self):
        self._data = self._load()

    def _load(self) -> dict:
        try:
            if LICENSE_FILE.exists():
                data = json.loads(LICENSE_FILE.read_text())
                if self._verify_license(data):
                    return data
        except Exception:
            pass
        return {"tier": "free", "machine_id": "", "issued": "", "expires": ""}

    def _verify_license(self, data: dict) -> bool:
        if data.get("tier") != "pro":
            return False
        sig = data.pop("signature", "")
        ok = _verify(data, sig)
        data["signature"] = sig
        if not ok:
            return False
        if data.get("machine_id") != _get_machine_id():
            return False
        expires = data.get("expires", "")
        if expires and expires < date.today().isoformat():
            return False
        return True

    def activate(self, license_key: str) -> bool:
        try:
            parts = license_key.strip().split(":")
            if len(parts) != 2:
                return False
            machine_id, sig_hex = parts
            if len(sig_hex) != 64:
                return False
            mid = _get_machine_id()
            if machine_id != mid:
                return False
            data = {
                "machine_id": machine_id,
                "tier": "pro",
                "issued": date.today().isoformat(),
                "expires": date(date.today().year + 1, date.today().month, date.today().day).isoformat(),
            }
            if not _verify(data, sig_hex):
                return False
            data["signature"] = sig_hex
            LICENSE_DIR.mkdir(parents=True, exist_ok=True)
            LICENSE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False))
            self._data = data
            return True
        except Exception:
            return False

    @property
    def is_pro(self) -> bool:
        return self._data.get("tier") == "pro"

    def has_feature(self, feature: str) -> bool:
        if feature in FREE_FEATURES:
            return True
        return self.is_pro and feature in PRO_FEATURES

    def deactivate(self):
        if LICENSE_FILE.exists():
            LICENSE_FILE.unlink()
        self._data = {"tier": "free", "machine_id": "", "issued": "", "expires": ""}


license_manager = LicenseManager()
