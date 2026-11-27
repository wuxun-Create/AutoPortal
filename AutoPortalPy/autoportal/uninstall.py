"""完全卸载：删任务、配置、日志，必要时连程序目录一起删。"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from . import tasks
from .app_paths import Paths, is_frozen
from .logging_utils import Logger

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def purge(paths: Paths, logger: Logger, remove_folder: bool = False, task_name: str = tasks.DEFAULT_TASK_NAME) -> int:
    failures = 0

    if not tasks.remove_task(task_name, logger):
        failures += 1

    for path in (paths.data_dir, paths.log_dir):
        try:
            if path.exists():
                _rmtree(path)
                logger.ok(f"已删除：{path}")
        except OSError as exc:
            logger.error(f"删除失败：{path}（{exc}）")
            failures += 1

    if remove_folder:
        if _folder_is_safe_to_remove(paths.root):
            schedule_folder_removal(paths.root, logger)
        else:
            logger.warning(f"目录 {paths.root} 里没有找到本程序的文件，为安全起见未删除，请手动删除。")

    return 0 if failures == 0 else 1


def _rmtree(path: Path) -> None:
    import shutil

    shutil.rmtree(path, ignore_errors=False)


def _folder_is_safe_to_remove(root: Path) -> bool:
    """只删确实是本程序目录的文件夹（防止误删）。"""
    markers = ["AutoPortal.exe", "AutoPortalReact.exe", "main_react.py", "autoportal"]
    return root.is_dir() and any((root / marker).exists() for marker in markers)


def schedule_folder_removal(root: Path, logger: Logger) -> None:
    """等本进程退出后再删目录（避开文件占用）。"""
    try:
        inner = f'ping -n 3 127.0.0.1 >nul & rmdir /s /q "{root}"'
        subprocess.Popen(["cmd.exe", "/c", inner], creationflags=CREATE_NO_WINDOW)
        logger.ok(f"已安排删除程序目录（窗口关闭后完成）：{root}")
    except OSError as exc:
        logger.error(f"删除程序目录失败：{exc}")


def delay_exit(seconds: float = 1.5) -> None:
    time.sleep(seconds)


def current_executable_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(sys.argv[0]).resolve().parent
