"""Install/register the bundled first-party artifact Windows Explorer property handler per user."""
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
    schema_candidates = []
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(Path(bundle) / "native" / "tkt_property_handler.dll")
        schema_candidates.append(Path(bundle) / "metadata" / "tkt_property_schema.xml")
    candidates.append(Path(__file__).resolve().parents[1] / "build-assets" / "native" / "tkt_property_handler.dll")
    schema_candidates.append(Path(__file__).resolve().parents[1] / "windows" / "tkt_property_schema.xml")
    source = next((p for p in candidates if p.is_file()), None)
    if source is None:
        result["reason"] = "handler_dll_not_bundled"
        log.info("TKT property handler unavailable; source mode or older build.")
        return result
    result["attempted"] = True
    stage = "prepare_user_storage"
    try:
        stage = "hash_source"
        digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "IRA ZTE Live Signal Charts" / "shell-handler"
        root.mkdir(parents=True, exist_ok=True)
        target = root / f"tkt-property-handler-{digest}.dll"
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != hashlib.sha256(source.read_bytes()).hexdigest():
            temp = target.with_suffix(".tmp")
            shutil.copy2(source, temp)
            os.replace(temp, target)
        stage = "register_property_schema"
        schema_source = next((p for p in schema_candidates if p.is_file()), None)
        if schema_source:
            schema_target = root / "tkt_property_schema.xml"
            shutil.copy2(schema_source, schema_target)
            propsys = ctypes.WinDLL("propsys.dll", use_last_error=True)
            register_schema = propsys.PSRegisterPropertySchema
            register_schema.argtypes = [ctypes.c_wchar_p]
            register_schema.restype = ctypes.c_long
            schema_hr = register_schema(str(schema_target))
            if schema_hr < 0:
                raise OSError(f"PSRegisterPropertySchema failed: HRESULT 0x{schema_hr & 0xffffffff:08X}")
        stage = "load_handler_dll"
        dll = ctypes.WinDLL(str(target), use_last_error=True)
        stage = "register_com_server"
        register = dll.DllRegisterServer
        register.restype = ctypes.c_long
        hr = register()
        if hr < 0:
            raise OSError(f"DllRegisterServer failed: HRESULT 0x{hr & 0xffffffff:08X}")
        # Verify the actual per-user Property System association, not merely
        # the COM class registration HRESULT.
        import winreg
        property_key = r"Software\Microsoft\Windows\CurrentVersion\PropertySystem\PropertyHandlers\.tkt"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, property_key, 0, winreg.KEY_READ) as key:
            registered_clsid, value_type = winreg.QueryValueEx(key, None)
        expected_clsid = "{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}"
        if value_type != winreg.REG_SZ or str(registered_clsid).casefold() != expected_clsid.casefold():
            raise OSError(f"TKT Property System association mismatch: expected {expected_clsid}, found {registered_clsid!r}")
        result.update(
            registered=True, reason="registered", dll=str(target), sha256=digest,
            schema_registered=bool(schema_source), property_handler_clsid=registered_clsid,
            property_handler_registry_key=r"HKCU\Software\Microsoft\Windows\CurrentVersion\PropertySystem\PropertyHandlers\.tkt",
        )
        log.info("TKT Explorer Property System handler registered and verified (per-user, sha256=%s, clsid=%s).", digest, registered_clsid)
    except Exception as exc:
        winerror = getattr(exc, "winerror", None)
        errno = getattr(exc, "errno", None)
        if stage == "register_com_server" and winerror in (2, 5):
            result["reason"] = f"system_property_handler_not_installed:{stage}:{type(exc).__name__}:winerror={winerror}:errno={errno}"
        else:
            result["reason"] = f"registration_failed:{stage}:{type(exc).__name__}:winerror={winerror}:errno={errno}"
        log.warning("TKT Explorer property handler registration failed at %s: %s (winerror=%s, errno=%s, detail=%s)", stage, type(exc).__name__, winerror, errno, str(exc)[:240])
    return result
