"""浏览器相关：用默认浏览器打开地址、等待浏览器起来。"""

from __future__ import annotations

import os
import subprocess
import time

from . import proc


def open_url(url: str) -> None:
    """用系统默认浏览器打开认证页，并统计浏览器进程数。"""
    if not url:
        raise ValueError("地址为空")
    try:
        os.startfile(url)  # type: ignore[attr-defined]  # 只有 Windows 有
    except OSError:
        subprocess.Popen(["cmd", "/c", "start", "", url], shell=False)


def browser_count() -> int:
    return len(proc.browser_pids())


def wait_any_browser(timeout: float = 8.0, poll: float = 0.5) -> bool:
    deadline = time.monotonic() + max(timeout, 0)
    while time.monotonic() < deadline:
        if proc.browser_running():
            return True
        time.sleep(poll)
    return proc.browser_running()
