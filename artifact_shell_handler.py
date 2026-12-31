"""Install/register the bundled .tkt Windows Explorer property handler per user."""
from __future__ import annotations
import ctypes
import hashlib
import logging
import os
from pathlib import Path
import shutil
import sys

log = logging.getLogger("artifact_metadata.shell_handler")


def register_tkt_property_handler() -> dict:
    result = {"attempted": False, "registered": False, "reason": None}
    if os.name != "nt":
        result["reason"] = "not_windows"
        return result
    candidates = []
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(Path(bundle) / "native" / "tkt_property_handler.dll")
    candidates.append(Path(__file__).resolve().parents[1] / "build-assets" / "native" / "tkt_property_handler.dll")
    source = next((p for p in candidates if p.is_file()), None)
    if source is None:
        result["reason"] = "handler_dll_not_bundled"
        log.info("TKT property handler unavailable; source mode or older build.")
        return result
    result["attempted"] = True
    try:
        digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "IRA ZTE Live Signal Charts" / "shell-handler"
        root.mkdir(parents=True, exist_ok=True)
        target = root / f"tkt-property-handler-{digest}.dll"
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != hashlib.sha256(source.read_bytes()).hexdigest():
            temp = target.with_suffix(".tmp")
            shutil.copy2(source, temp)
            os.replace(temp, target)
        dll = ctypes.WinDLL(str(target), use_last_error=True)
        register = dll.DllRegisterServer
        register.restype = ctypes.c_long
        hr = register()
        if hr < 0:
            raise OSError(f"DllRegisterServer failed: HRESULT 0x{hr & 0xffffffff:08X}")
        result.update(registered=True, reason="registered", dll=str(target), sha256=digest)
        log.info("TKT Explorer property handler registered (per-user, sha256=%s).", digest)
    except Exception as exc:
        result["reason"] = f"registration_failed:{type(exc).__name__}"
        log.warning("TKT Explorer property handler registration failed: %s", type(exc).__name__)
    return result
