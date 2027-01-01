"""Install/register the bundled TKT Explorer property handler."""
from __future__ import annotations

import ctypes
import hashlib
import logging
import os
from pathlib import Path
import shutil
import sys
from ctypes import wintypes

log = logging.getLogger("artifact_metadata.shell_handler")

_CLSID = "{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}"
_PROPERTY_KEY = r"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\.tkt"
_CLSID_KEY = rf"SOFTWARE\\Classes\\CLSID\\{_CLSID}"
_SERVER_KEY = _CLSID_KEY + r"\\InprocServer32"


class _ShellExecuteInfoW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("fMask", wintypes.ULONG),
        ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR),
        ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR),
        ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR),
        ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD),
        ("hIcon", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def _read_machine_registration() -> tuple[str | None, str | None]:
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _PROPERTY_KEY, 0, winreg.KEY_READ) as key:
        clsid, kind = winreg.QueryValueEx(key, None)
    if kind != winreg.REG_SZ or str(clsid).casefold() != _CLSID.casefold():
        raise OSError(f"Unexpected TKT property-handler CLSID: {clsid!r}")
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _SERVER_KEY, 0, winreg.KEY_READ) as key:
        server, server_kind = winreg.QueryValueEx(key, None)
    if server_kind != winreg.REG_SZ or not server:
        raise OSError("TKT COM InprocServer32 path is missing.")
    return str(clsid), str(server)


def _register_elevated(dll_path: Path) -> tuple[bool, str]:
    """Run regsvr32 with UAC; the Property System association is machine-wide."""
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(_ShellExecuteInfoW)]
    shell32.ShellExecuteExW.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    info = _ShellExecuteInfoW()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = str(Path(os.environ.get("SystemRoot", r"C:\\Windows")) / "System32" / "regsvr32.exe")
    info.lpParameters = f'/s "{dll_path}"'
    info.nShow = 0
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        error = ctypes.get_last_error()
        return False, f"ShellExecuteExW failed: winerror={error}"
    if not info.hProcess:
        return False, "Elevated regsvr32 did not return a process handle."
    try:
        kernel32.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
        exit_code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(exit_code)):
            return False, f"GetExitCodeProcess failed: winerror={ctypes.get_last_error()}"
        if exit_code.value != 0:
            return False, f"elevated_regsvr32_exit_code={exit_code.value}"
        return True, "elevated_regsvr32_succeeded"
    finally:
        kernel32.CloseHandle(info.hProcess)


def register_tkt_property_handler() -> dict:
    result = {
        "attempted": False, "registered": False, "reason": None,
        "registration_scope": "machine", "elevation_attempted": False,
    }
    if os.name != "nt":
        result["reason"] = "not_windows"
        return result

    bundle = getattr(sys, "_MEIPASS", None)
    candidates = []
    schema_candidates = []
    if bundle:
        candidates.append(Path(bundle) / "native" / "tkt_property_handler.dll")
        schema_candidates.append(Path(bundle) / "metadata" / "tkt_property_schema.xml")
    candidates.append(Path(__file__).resolve().parents[1] / "build-assets" / "native" / "tkt_property_handler.dll")
    schema_candidates.append(Path(__file__).resolve().parents[1] / "windows" / "tkt_property_schema.xml")
    source = next((p for p in candidates if p.is_file()), None)
    if source is None:
        result["reason"] = "handler_dll_not_bundled"
        log.warning("TKT property handler unavailable: DLL was not bundled.")
        return result

    result["attempted"] = True
    stage = "prepare_user_storage"
    try:
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "IRA ZTE Live Signal Charts" / "shell-handler"
        root.mkdir(parents=True, exist_ok=True)
        target = root / f"tkt-property-handler-{digest[:16]}.dll"
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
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
            result["schema_registered"] = schema_hr >= 0
            if schema_hr < 0:
                result["schema_hresult"] = f"0x{schema_hr & 0xffffffff:08X}"

        stage = "verify_machine_registration"
        import winreg
        machine_server = None
        try:
            clsid, machine_server = _read_machine_registration()
            if not Path(machine_server).is_file():
                machine_server = None
        except FileNotFoundError:
            pass
        except OSError as exc:
            result["machine_registration_check"] = f"{type(exc).__name__}:{getattr(exc, 'winerror', None)}"

        if machine_server is None:
            stage = "elevated_machine_registration"
            result["elevation_attempted"] = True
            elevated, detail = _register_elevated(target)
            result["elevation_result"] = detail
            if not elevated:
                result["reason"] = (
                    "elevation_cancelled" if "winerror=1223" in detail
                    else "machine_registration_failed"
                )
                log.warning("TKT machine-wide property handler registration failed: %s", detail)
                return result

        stage = "verify_machine_registration"
        clsid, machine_server = _read_machine_registration()
        if not Path(machine_server).is_file():
            raise FileNotFoundError(f"Registered TKT handler DLL does not exist: {machine_server}")

        # Preserve the existing per-user metadata handler for source artifacts.
        # The native DLL skips machine-wide .tkt writes when the HKLM mapping
        # already exists, so this call is safe without elevation.
        stage = "register_user_artifact_handler"
        user_register = ctypes.WinDLL(str(target), use_last_error=True).DllRegisterServer
        user_register.restype = ctypes.c_long
        user_register_hr = user_register()
        result["user_artifact_handler_registered"] = user_register_hr >= 0
        if user_register_hr < 0:
            result["user_artifact_handler_hresult"] = f"0x{user_register_hr & 0xffffffff:08X}"

        result.update(
            registered=True,
            reason="registered" if result["elevation_attempted"] else "already_registered",
            dll=machine_server,
            bundled_dll=str(target),
            sha256=digest,
            property_handler_clsid=clsid,
            property_handler_registry_key=r"HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\.tkt",
            com_server_registry_key=rf"HKLM\\{_SERVER_KEY}",
        )
        log.info(
            "TKT Explorer Property System handler verified (machine-wide, elevated=%s, clsid=%s, server=%s).",
            result["elevation_attempted"], clsid, machine_server,
        )
    except Exception as exc:
        winerror = getattr(exc, "winerror", None)
        errno = getattr(exc, "errno", None)
        result["reason"] = f"registration_failed:{stage}:{type(exc).__name__}:winerror={winerror}:errno={errno}"
        log.warning(
            "TKT Explorer property handler failed at %s: %s (winerror=%s, errno=%s, detail=%s)",
            stage, type(exc).__name__, winerror, errno, str(exc)[:240],
        )
    return result
