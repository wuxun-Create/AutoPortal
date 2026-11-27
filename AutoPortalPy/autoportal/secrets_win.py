"""Windows DPAPI 加密保存密码（ctypes 实现，不依赖 pywin32）。

存储格式：
    secret.dat 内容 = hex( DPAPI_Protect( password.encode('utf-16-le') ) )

DPAPI 用当前 Windows 用户的密钥加密，所以换用户 / 换机器都解不开；
以前用 .NET ProtectedData 或 `ConvertFrom-SecureString` 存下的 secret.dat 也能直接读回来。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from pathlib import Path

CRYPTPROTECT_UI_FORBIDDEN = 0x01

_CRYPT32 = ctypes.WinDLL("crypt32", use_last_error=True)


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


_CRYPT32.CryptProtectData.argtypes = [
    ctypes.POINTER(DATA_BLOB),  # pDataIn
    wt.LPCWSTR,  # szDataDescr
    ctypes.POINTER(DATA_BLOB),  # pOptionalEntropy
    ctypes.c_void_p,  # pvReserved
    ctypes.c_void_p,  # pPromptStruct
    wt.DWORD,  # dwFlags
    ctypes.POINTER(DATA_BLOB),  # pDataOut
]
_CRYPT32.CryptProtectData.restype = wt.BOOL
_CRYPT32.CryptUnprotectData.argtypes = [
    ctypes.POINTER(DATA_BLOB),
    ctypes.POINTER(wt.LPWSTR),
    ctypes.POINTER(DATA_BLOB),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wt.DWORD,
    ctypes.POINTER(DATA_BLOB),
]
_CRYPT32.CryptUnprotectData.restype = wt.BOOL
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p


class DpapiError(RuntimeError):
    """DPAPI 加解密失败。"""


def _make_blob(data: bytes) -> tuple[DATA_BLOB, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data)) if data else ctypes.create_string_buffer(1)
    blob = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer


def protect(data: bytes) -> bytes:
    blob_in, _keep = _make_blob(data)
    blob_out = DATA_BLOB()
    ok = _CRYPT32.CryptProtectData(
        ctypes.byref(blob_in),
        "AutoPortal",
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise DpapiError(f"CryptProtectData 失败（错误码 {ctypes.get_last_error()}）")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        _kernel32.LocalFree(blob_out.pbData)


def unprotect(blob: bytes) -> bytes:
    blob_in, _keep = _make_blob(blob)
    blob_out = DATA_BLOB()
    ok = _CRYPT32.CryptUnprotectData(
        ctypes.byref(blob_in),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise DpapiError(f"CryptUnprotectData 失败（错误码 {ctypes.get_last_error()}）")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        _kernel32.LocalFree(blob_out.pbData)


# ---------------------------------------------------------------- 文件级接口
def save_password(secret_path: Path, password: str) -> None:
    """把密码加密写入 secret.dat。"""
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    encrypted = protect(password.encode("utf-16-le"))
    secret_path.write_text(encrypted.hex(), encoding="ascii", newline="")


def load_password(secret_path: Path) -> str | None:
    """读 secret.dat → 明文密码；不存在/损坏/换用户后返回 None。"""
    if not secret_path.is_file():
        return None
    try:
        text = secret_path.read_text(encoding="utf-8", errors="ignore").strip()
        if not text:
            return None
        blob = bytes.fromhex(text)
        return unprotect(blob).decode("utf-16-le", errors="strict")
    except (OSError, ValueError, DpapiError, UnicodeDecodeError):
        return None


def has_password(secret_path: Path) -> bool:
    return secret_path.is_file() and secret_path.stat().st_size > 0
