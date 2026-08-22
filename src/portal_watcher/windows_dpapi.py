"""Small Windows DPAPI boundary shared by local credential stores."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes


class WindowsDpapiError(RuntimeError):
    """Raised without including protected or plaintext credential material."""


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def protect(data: bytes, *, description: str) -> bytes:
    return _transform(data, protect_value=True, description=description)


def unprotect(data: bytes) -> bytes:
    return _transform(data, protect_value=False, description="")


def _transform(data: bytes, *, protect_value: bool, description: str) -> bytes:
    if os.name != "nt":
        raise WindowsDpapiError("Windows DPAPI credential storage is available only on Windows")
    input_buffer = ctypes.create_string_buffer(data, len(data))
    input_blob = _DataBlob(
        len(data),
        ctypes.cast(input_buffer, ctypes.POINTER(ctypes.c_byte)),
    )
    output_blob = _DataBlob()
    crypt32 = ctypes.WinDLL("Crypt32.dll", use_last_error=True)
    kernel32 = ctypes.WinDLL("Kernel32.dll", use_last_error=True)
    flags = 0x1  # CRYPTPROTECT_UI_FORBIDDEN
    if protect_value:
        operation = crypt32.CryptProtectData
        operation.argtypes = (
            ctypes.POINTER(_DataBlob),
            wintypes.LPCWSTR,
            ctypes.POINTER(_DataBlob),
            wintypes.LPVOID,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(_DataBlob),
        )
        arguments = (
            ctypes.byref(input_blob),
            description,
            None,
            None,
            None,
            flags,
            ctypes.byref(output_blob),
        )
    else:
        operation = crypt32.CryptUnprotectData
        operation.argtypes = (
            ctypes.POINTER(_DataBlob),
            ctypes.POINTER(wintypes.LPWSTR),
            ctypes.POINTER(_DataBlob),
            wintypes.LPVOID,
            wintypes.LPVOID,
            wintypes.DWORD,
            ctypes.POINTER(_DataBlob),
        )
        arguments = (
            ctypes.byref(input_blob),
            None,
            None,
            None,
            None,
            flags,
            ctypes.byref(output_blob),
        )
    operation.restype = wintypes.BOOL
    if not operation(*arguments):
        error = ctypes.get_last_error()
        raise WindowsDpapiError(f"Windows DPAPI operation failed with error {error}")
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree.argtypes = (wintypes.HLOCAL,)
        kernel32.LocalFree.restype = wintypes.HLOCAL
        kernel32.LocalFree(output_blob.pbData)
