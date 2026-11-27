"""路径解析：源码运行 / PyInstaller 打包后运行都指向正确位置。"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """是否运行在 PyInstaller 打出的 exe 里。"""
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """程序根目录。

    * 打包后：exe 所在目录（data/ 与 logs/ 就放在 exe 旁边，方便随身带走）
    * 源码运行：项目根目录（AutoPortalPy/）
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_root() -> Path:
    """只读资源目录：打包后是 PyInstaller 的临时解包目录，源码运行为项目根目录。"""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return app_root()


class Paths:
    """集中管理所有落盘位置。"""

    def __init__(self, config_path: str | None = None) -> None:
        self.root: Path = app_root() if config_path else self._detect_root()
        self.data_dir: Path = self.root / "data"
        if config_path:
            settings = Path(config_path).expanduser().resolve()
            self.settings: Path = settings
            self.secret: Path = settings.parent / "secret.dat"
        else:
            self.settings = self.data_dir / "settings.json"
            self.secret = self.data_dir / "secret.dat"
        self.log_dir: Path = self.root / "logs"
        self.assets: Path = resource_root() / "assets"
        self.icon: Path = self.assets / "app.ico"
        self.last_error: Path = self.log_dir / "last-error.txt"


    @property
    def last_result(self) -> Path:
        """最近一次执行的结果（成功也记）。
        用属性而不是构造时算死：JsPaths 等子类会改 data_dir，属性才能跟着走。
        """
        return self.data_dir / "last-result.json"

    @staticmethod
    def _detect_root() -> Path:
        """打包后如果 exe 放在主程序的子目录里（例如 dist\\cli\\），沿用上级的 data / logs。

        这样命令行版和界面版共用同一份配置，不会各存一套。
        """
        root = app_root()
        if not is_frozen():
            return root
        parent = root.parent
        if parent == root or parent.parent == parent:
            return root
        try:
            if (
                not (root / "data").exists()
                and (parent / "data").is_dir()
                and (parent / "AutoPortal.exe").is_file()
            ):
                return parent
        except OSError:
            pass
        return root

    # ------------------------------------------------------------------ 工具
    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.log_dir):
            try:
                path.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass

    def today_log(self) -> Path:
        from datetime import datetime

        return self.log_dir / f"autoportal-{datetime.now():%Y%m%d}.log"

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"Paths(root={self.root}, settings={self.settings}, log_dir={self.log_dir})"
