import json
import os
import sys
import time
from pathlib import Path


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buffer = ctypes.create_string_buffer(data, len(data))
    source = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    entropy_bytes = b"tiberius-terminal-session-v1"
    entropy_buffer = ctypes.create_string_buffer(entropy_bytes, len(entropy_bytes))
    entropy = DATA_BLOB(len(entropy_bytes), ctypes.cast(entropy_buffer, ctypes.POINTER(ctypes.c_char)))
    out = DATA_BLOB()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(source), None, ctypes.byref(entropy), None, None, 0x1, ctypes.byref(out))
    if not ok:
        raise OSError("Windows data protection refused the session file")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def protect(data: bytes) -> bytes:
    if sys.platform == "win32":
        return b"DPAPI1" + _dpapi(data, True)
    return b"PLAIN1" + data


def unprotect(blob: bytes) -> bytes:
    if blob.startswith(b"DPAPI1") and sys.platform == "win32":
        return _dpapi(blob[6:], False)
    if blob.startswith(b"PLAIN1"):
        return blob[6:]
    raise ValueError("Unrecognised session file")


class SessionStore:
    def __init__(self, path: Path):
        self.path = path

    def load(self, site: str) -> dict | None:
        try:
            data = json.loads(unprotect(self.path.read_bytes()).decode("utf-8"))
        except (FileNotFoundError, ValueError, OSError, UnicodeDecodeError):
            return None
        if not isinstance(data, dict) or data.get("site") != site:
            return None
        if not isinstance(data.get("value"), str) or not isinstance(data.get("name"), str):
            return None
        if float(data.get("expires") or 0) <= time.time() + 30:
            self.clear()
            return None
        return data

    def save(self, site: str, name: str, value: str, expires: float) -> None:
        payload = json.dumps({"site": site, "name": name, "value": value, "expires": expires, "saved": time.time()}).encode("utf-8")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        fd = os.open(tmp, flags, 0o600)
        try:
            os.write(fd, protect(payload))
        finally:
            os.close(fd)
        os.replace(tmp, self.path)
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def clear(self) -> None:
        try:
            self.path.unlink()
        except (FileNotFoundError, OSError):
            pass
