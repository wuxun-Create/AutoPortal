"""单实例守卫：同一个界面只允许开一个。

双击两次、快捷方式点两下、开机任务和手动同时来，都会让程序起两份：
日志里出现两条「界面已启动」、两份进程抢同一份 data/ 与 logs/。
这里用 Windows 命名互斥量（mutex）做判重，第二次启动直接把已有窗口提到前台然后退出。

互斥量句柄必须一直持有，一旦被垃圾回收锁就释放了，所以 `acquire()` 的返回值要保存在模块级变量里。
"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

_ERROR_ALREADY_EXISTS = 183
_SW_RESTORE = 9

_handles: dict[str, int] = {}


def acquire(name: str) -> tuple[int | None, bool]:
    """返回 (handle, already_running)。already_running=True 表示已经有实例在跑。"""
    if os.name != "nt":
        return None, False
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, f"Local\\{name}")
        if not handle:
            return None, False
        _handles[name] = handle  # 保持引用，别让它被回收
        already = kernel32.GetLastError() == _ERROR_ALREADY_EXISTS
        return handle, already
    except (OSError, AttributeError):
        return None, False


def release(name: str) -> None:
    handle = _handles.pop(name, None)
    if handle:
        try:
            ctypes.windll.kernel32.CloseHandle(handle)
        except (OSError, AttributeError):
            pass


def focus_existing(title_part: str = "AutoPortal") -> bool:
    """把已经在跑的那个窗口提到前台（还原最小化）。找不到就返回 False。"""
    if os.name != "nt":
        return False
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum(hwnd, _lparam):
        if not ctypes.windll.user32.IsWindowVisible(hwnd):
            return True
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
        if title_part in buf.value:
            found.append(hwnd)
        return True

    try:
        ctypes.windll.user32.EnumWindows(_enum, 0)
    except (OSError, AttributeError):
        return False

    if not found:
        return False
    hwnd = found[0]
    try:
        user32 = ctypes.windll.user32
        user32.ShowWindow(hwnd, _SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True
    except (OSError, AttributeError):
        return False


__all__ = ["acquire", "focus_existing", "release"]
