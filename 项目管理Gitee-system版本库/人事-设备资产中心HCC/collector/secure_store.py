"""Windows DPAPI helper for the portal token and remembered password."""
from __future__ import annotations

import base64
import ctypes
import sys
from ctypes import wintypes


_IS_WINDOWS = sys.platform.startswith("win")
_DPAPI_PREFIX = "dpapi:"
_B64_PREFIX = "b64:"

if _IS_WINDOWS:
    class _DataBlob(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_char)),
        ]

    _crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob), wintypes.LPCWSTR, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(_DataBlob),
    ]
    _crypt32.CryptProtectData.restype = wintypes.BOOL
    _crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(_DataBlob), ctypes.c_void_p, ctypes.c_void_p,
        wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    _crypt32.CryptUnprotectData.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p

    def _blob(data: bytes) -> _DataBlob:
        buffer = ctypes.create_string_buffer(data, len(data))
        return _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))

    def _take(blob: _DataBlob) -> bytes:
        try:
            return ctypes.string_at(blob.pbData, blob.cbData)
        finally:
            if blob.pbData:
                _kernel32.LocalFree(blob.pbData)


def protect(text: str) -> str:
    if not text:
        return ""
    raw = text.encode("utf-8")
    if _IS_WINDOWS:
        try:
            source = _blob(raw)
            target = _DataBlob()
            if _crypt32.CryptProtectData(
                ctypes.byref(source), "HCC Admin Tray", None, None, None, 0,
                ctypes.byref(target),
            ):
                return _DPAPI_PREFIX + base64.b64encode(_take(target)).decode("ascii")
        except Exception:
            pass
    return _B64_PREFIX + base64.b64encode(raw).decode("ascii")


def unprotect(value: str) -> str:
    if not value:
        return ""
    try:
        if value.startswith(_DPAPI_PREFIX):
            if not _IS_WINDOWS:
                return ""
            source = _blob(base64.b64decode(value[len(_DPAPI_PREFIX):]))
            target = _DataBlob()
            if not _crypt32.CryptUnprotectData(
                ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)
            ):
                return ""
            return _take(target).decode("utf-8", "replace")
        if value.startswith(_B64_PREFIX):
            return base64.b64decode(value[len(_B64_PREFIX):]).decode("utf-8")
        return base64.b64decode(value).decode("utf-8")
    except Exception:
        return ""
