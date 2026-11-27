"""AutoPortal React 版打包脚本（PyInstaller）。

    python build_react.py             打包成文件夹 -> release/AutoPortalReact/
    python build_react.py --onefile   打包成单文件 -> release-single/AutoPortalReact.exe
    python build_react.py --install   打包后覆盖安装到 %LOCALAPPDATA%/Programs/AutoPortal

打包要点：
* 界面是 `dist/` 里的静态文件，用 --add-data 带进 exe，运行时从 _MEIPASS 提供；
* 功能来自同级 `AutoPortalPy/autoportal`，用 --paths 让它被分析进来；
* pywebview + pythonnet 需要额外收集（隐藏导入 / 数据文件），否则 exe 起来会缺 DLL。

第三方库位置默认取环境变量 `APJS_PYLIBS`（一套独立的 site-packages）。
没设这个变量就只用当前 Python 环境里的依赖，脚本不会再去猜本机路径。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "release"
BUILD = ROOT / "build"
APP_NAME = "AutoPortalReact"

AUTOPORTAL_ROOT = ROOT.parent / "AutoPortalPy"
_PYLIBS_ENV = os.environ.get("APJS_PYLIBS", "").strip()
PYLIBS = Path(_PYLIBS_ENV) if _PYLIBS_ENV else None
ICON = AUTOPORTAL_ROOT / "assets" / "app.ico"


def build(onefile: bool = False) -> Path:
    dist = ROOT / ("release-single" if onefile else "release")
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onefile" if onefile else "--onedir",
        "--windowed",
        "--name", APP_NAME,
        "--distpath", str(dist),
        "--workpath", str(BUILD / "pyinstaller"),
        "--specpath", str(BUILD / "spec"),
        "--add-data", f"{ROOT / 'dist'}{os.pathsep}dist",
        "--paths", str(AUTOPORTAL_ROOT),
        *(["--paths", str(PYLIBS)] if PYLIBS and PYLIBS.is_dir() else []),
        "--hidden-import", "webview.platforms.edgechromium",
        "--hidden-import", "webview.platforms.winforms",
        "--hidden-import", "clr_loader",
        "--hidden-import", "pythonnet",
        "--collect-all", "webview",
        "--collect-all", "clr_loader",
        "--collect-submodules", "autoportal",
        "--collect-submodules", "comtypes",
        str(ROOT / "main_react.py"),
    ]
    if ICON.is_file():
        args[6:6] = ["--icon", str(ICON)]
    print("$", " ".join(args))
    subprocess.run(args, check=True)
    # onefile 出来就是一个 exe，不是目录
    return dist / (APP_NAME + ".exe") if onefile else dist / APP_NAME


def install(target: Path) -> Path:
    dest = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "AutoPortalReact"
    dest.mkdir(parents=True, exist_ok=True)
    for item in target.iterdir():
        if item.name in ("data", "logs"):
            continue
        if item.is_dir():
            shutil.copytree(item, dest / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, dest / item.name)
    for name in ("data", "logs"):
        (dest / name).mkdir(exist_ok=True)
    return dest


def make_shortcut(dest: Path) -> None:
    script = (
        "$ws = New-Object -ComObject WScript.Shell;"
        f"$s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\\AutoPortal.lnk');"
        f"$s.TargetPath = '{dest / (APP_NAME + '.exe')}';"
        f"$s.WorkingDirectory = '{dest}';"
        f"$s.IconLocation = '{dest / (APP_NAME + '.exe')}';"
        "$s.Description = 'AutoPortal 校园网自动认证（React 版）';"
        "$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=False)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true", help="打包后覆盖安装并建桌面快捷方式")
    parser.add_argument("--onefile", action="store_true", help="打成单文件 exe（release-single/AutoPortalReact.exe）")
    args = parser.parse_args()

    target = build(onefile=args.onefile)
    print("打包完成：", target)
    if args.install:
        dest = install(target)
        make_shortcut(dest)
        print("已安装到：", dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
