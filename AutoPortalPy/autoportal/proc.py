"""进程 / 窗口相关的 Win32 小工具（ctypes 实现，不依赖 psutil、pywin32）。

* 枚举进程（Toolhelp32）：找出 msedge / chrome / firefox 有几个
* 结束进程：登录成功后按策略关掉浏览器
* 发送组合键 / 粘贴文本：绕过 SendKeys 对特殊字符的限制
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", ctypes.c_char * 260),
    ]


_kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
_kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
_kernel32.Process32First.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
_kernel32.Process32First.restype = wt.BOOL
_kernel32.Process32Next.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
_kernel32.Process32Next.restype = wt.BOOL
_kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
_kernel32.OpenProcess.restype = wt.HANDLE
_kernel32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
_kernel32.TerminateProcess.restype = wt.BOOL
_kernel32.CloseHandle.argtypes = [wt.HANDLE]
_kernel32.CloseHandle.restype = wt.BOOL


def iter_processes() -> list[tuple[int, str]]:
    """返回 [(pid, exe_name)]，exe_name 统一小写。"""
    snapshot = _kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE_VALUE:
        return []
    entry = PROCESSENTRY32()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32)
    result: list[tuple[int, str]] = []
    try:
        if not _kernel32.Process32First(snapshot, ctypes.byref(entry)):
            return []
        while True:
            name = entry.szExeFile.decode("mbcs", errors="ignore").lower()
            result.append((int(entry.th32ProcessID), name))
            if not _kernel32.Process32Next(snapshot, ctypes.byref(entry)):
                break
    finally:
        _kernel32.CloseHandle(snapshot)
    return result


BROWSER_EXES = ("msedge.exe", "chrome.exe", "firefox.exe")


def pids_of(*names: str) -> list[int]:
    wanted = {name.lower() for name in names}
    return [pid for pid, name in iter_processes() if name in wanted]


def browser_pids() -> list[int]:
    return pids_of(*BROWSER_EXES)


def browser_running() -> bool:
    return bool(browser_pids())


def kill_pids(pids: list[int]) -> int:
    """强杀指定进程，返回成功结束的数量。"""
    killed = 0
    for pid in pids:
        handle = _kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if not handle:
            continue
        try:
            if _kernel32.TerminateProcess(handle, 1):
                killed += 1
        finally:
            _kernel32.CloseHandle(handle)
    return killed


# ------------------------------------------------------------------ 键盘输入
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_SHIFT = 0x10
VK_F4 = 0x73
VK_RETURN = 0x0D
VK_DELETE = 0x2E
VK_A = 0x41
VK_V = 0x56
VK_W = 0x57
KEYEVENTF_KEYUP = 0x0002

_user32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ctypes.POINTER(ctypes.c_ulong)]
_user32.keybd_event.restype = None


def _key(vk: int, up: bool = False) -> None:
    _user32.keybd_event(vk, 0, KEYEVENTF_KEYUP if up else 0, None)


def press(vk: int, delay: float = 0.02) -> None:
    _key(vk)
    time.sleep(delay)
    _key(vk, up=True)
    time.sleep(delay)


def hotkey(modifier: int, vk: int, delay: float = 0.03) -> None:
    _key(modifier)
    time.sleep(delay)
    _key(vk)
    time.sleep(delay)
    _key(vk, up=True)
    time.sleep(delay)
    _key(modifier, up=True)


def ctrl_a() -> None:
    hotkey(VK_CONTROL, VK_A)


def ctrl_v() -> None:
    hotkey(VK_CONTROL, VK_V)


def ctrl_w() -> None:
    hotkey(VK_CONTROL, VK_W)


def alt_f4() -> None:
    hotkey(VK_MENU, VK_F4)


def enter() -> None:
    press(VK_RETURN)


# ---------------------------------------------------------------- 剪贴板粘贴
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

_kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
_kernel32.GlobalAlloc.restype = wt.HGLOBAL
_kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
_kernel32.GlobalLock.restype = ctypes.c_void_p
_kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
_kernel32.GlobalUnlock.restype = wt.BOOL
_kernel32.GlobalFree.argtypes = [wt.HGLOBAL]
_kernel32.GlobalFree.restype = wt.HGLOBAL
_user32.OpenClipboard.argtypes = [wt.HWND]
_user32.OpenClipboard.restype = wt.BOOL
_user32.EmptyClipboard.restype = wt.BOOL
_user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
_user32.SetClipboardData.restype = wt.HANDLE
_user32.CloseClipboard.restype = wt.BOOL


def set_clipboard_text(text: str) -> bool:
    """把文本放进剪贴板（配合 Ctrl+V 粘贴，中文/特殊符号都安全）。"""
    for _ in range(10):
        if _user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        if not _user32.EmptyClipboard():
            return False
        data = text.encode("utf-16-le") + b"\x00\x00"
        handle = _kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not handle:
            return False
        pointer = _kernel32.GlobalLock(handle)
        if not pointer:
            _kernel32.GlobalFree(handle)
            return False
        try:
            ctypes.memmove(pointer, data, len(data))
        finally:
            _kernel32.GlobalUnlock(handle)
        if not _user32.SetClipboardData(CF_UNICODETEXT, handle):
            _kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        _user32.CloseClipboard()


def paste_text(text: str) -> bool:
    """写剪贴板 → Ctrl+V。成功返回 True。"""
    if not set_clipboard_text(text):
        return False
    time.sleep(0.05)
    ctrl_v()
    time.sleep(0.12)
    return True


def focus_hwnd(hwnd: int) -> bool:
    if not hwnd:
        return False
    try:
        _user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        return bool(_user32.SetForegroundWindow(hwnd))
    except OSError:
        return False
