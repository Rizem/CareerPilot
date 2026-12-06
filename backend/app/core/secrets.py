"""Windows DPAPI-backed local secret store. No plaintext secrets in SQLite."""
import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path
from typing import Protocol


class SecretStore(Protocol):
    def get(self, key: str) -> dict[str, object] | None: ...
    def put(self, key: str, value: dict[str, object]) -> None: ...
    def delete(self, key: str) -> None: ...


class DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


class DPAPISecretStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def _path(self, key: str) -> Path:
        if key not in {"hh", "cloud", "local_llm", "agent_mcp", "chatgpt"}:
            raise ValueError("Unknown secret slot")
        return self.directory / f"{key}.dpapi"

    @staticmethod
    def _crypt(data: bytes, *, encrypt: bool) -> bytes:
        if os.name != "nt":
            raise RuntimeError("Windows DPAPI required")
        source_buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        source = DataBlob(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)))
        result = DataBlob()
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        operation = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
        operation.restype = wintypes.BOOL
        # CRYPTPROTECT_UI_FORBIDDEN; data is bound to this Windows user.
        if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
            raise OSError("DPAPI operation failed")
        try:
            return ctypes.string_at(result.pbData, result.cbData)
        finally:
            kernel32.LocalFree.argtypes = [ctypes.c_void_p]
            kernel32.LocalFree.restype = ctypes.c_void_p
            kernel32.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))

    def get(self, key: str) -> dict[str, object] | None:
        path = self._path(key)
        if not path.exists():
            return None
        value = json.loads(self._crypt(path.read_bytes(), encrypt=False))
        if not isinstance(value, dict):
            raise ValueError("Invalid secret store record")
        return value

    def put(self, key: str, value: dict[str, object]) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_bytes(self._crypt(json.dumps(value).encode(), encrypt=True))
        temp.replace(path)

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)
