"""AutoPortal React 版入口：pywebview 打开 dist/ 里的界面，功能全部走 Python。

    python main_react.py                 打开界面
    python main_react.py --check         不开界面，直接跑一次状态自检（调试用）
    python main_react.py --run --quiet   静默跑一次（开机任务用）
"""

from __future__ import annotations

import argparse
import http.server
import json
import multiprocessing
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote

# 打包后静态资源在 PyInstaller 的解包目录里
_ASSET_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 这三行必须在修改 sys.path 之后导入
import webview  # noqa: E402
from apjs import bridge as ap_bridge  # noqa: E402
from autoportal import single_instance  # noqa: E402

WEB_DIR = _ASSET_ROOT / "dist"


FONT_DIR: Path | None = None


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """把 dist/ 目录挂到 127.0.0.1 上：file:// 会被 WebView2 缓存，改完刷新看不到变化。"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def translate_path(self, path: str) -> str:
        """/userfonts/<文件名> 映射到 data/fonts/（/fonts/ 留给打包进 dist 的静态字体）。"""
        clean = path.split("?")[0].split("#")[0]
        if clean.startswith("/userfonts/") and FONT_DIR is not None:
            name = os.path.basename(unquote(clean))
            return str(FONT_DIR / name)
        return super().translate_path(path)

    def end_headers(self):
        # 关键：WebView2 会缓存 localhost 的静态资源，改完前端刷新看不到变化
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def log_message(self, fmt, *args):  # noqa: A003 - 静音访问日志
        pass


def serve_web(font_dir: Path | None = None) -> str:
    """起一个只监听本机的静态服务器，返回带 cache-bust 的页面地址。"""
    global FONT_DIR
    FONT_DIR = font_dir
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    return f"http://127.0.0.1:{port}/index.html?v={int(time.time())}"


def build_window(api: ap_bridge.Bridge, url: str):
    return webview.create_window(
        "AutoPortal · 校园网自动认证",
        url=url,
        js_api=ap_bridge.ApiProxy(api),
        width=1220,
        height=800,
        min_size=(1040, 720),
        background_color="#080B14",
        frameless=False,
        easy_drag=False,
        text_select=False,
    )


def _safe_js(window, script: str) -> None:
    try:
        window.evaluate_js(script)
    except Exception:  # noqa: BLE001
        pass


def run_once(paths, logger, attempt: int = 1, max_attempts: int = 0, retry_delay: int = 0, task_name: str = "") -> int:
    """执行一次自动填表（开机任务 / --run 用）。"""
    from autoportal import login, secrets_win
    from autoportal.settings import is_configured, read_settings

    settings = read_settings(paths)
    if not is_configured(paths, settings):
        logger.error("尚未配置账号密码，开机任务无法执行。")
        return 2

    password = secrets_win.load_password(paths.secret)
    if not password:
        logger.error("密码解密失败（换了 Windows 用户或 secret.dat 损坏）。")
        return 1

    return login.run_with_retries(
        settings=settings,
        password=password,
        logger=logger,
        paths=paths,
        max_attempts=max_attempts or int(settings.get("maxAttempts") or 4),
        retry_delay=retry_delay or int(settings.get("retryDelaySec") or 30),
        no_restart=False,
        quiet=True,
        no_close=not bool(settings.get("closeAfterLogin")),
        attempt=attempt,
        extra_args=["--task-name", task_name or ap_bridge.TASK_NAME],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="AutoPortalReact", description="AutoPortal React 版")
    parser.add_argument("--run", action="store_true", help="立即执行一次自动填表（不打开界面）")
    parser.add_argument("--quiet", action="store_true", help="静默执行（开机任务用，只写日志）")
    parser.add_argument("--check", action="store_true", help="只做一次状态自检，不开窗口")
    parser.add_argument("--demo", default="", help="调试用：逗号分隔的页面名，打开后自动依次切换")
    # 下面几个是失败重试（开机任务）重启子进程时带上的参数，必须能解析，否则重启会直接退出
    parser.add_argument("--attempt", type=int, default=1, help="当前第几次尝试（内部用）")
    parser.add_argument("--max-attempts", dest="max_attempts", type=int, default=0, help="最多尝试次数")
    parser.add_argument("--retry-delay", dest="retry_delay", type=int, default=0, help="重试间隔基数（秒）")
    parser.add_argument("--task-name", dest="task_name", default="", help="开机任务名（内部用）")
    args = parser.parse_args(argv)

    paths = ap_bridge.make_paths()
    logger = ap_bridge.create_logger(paths)
    api = ap_bridge.Bridge(paths, logger)

    # 任务形态（--run / --quiet）不抢界面的单实例锁，互不影响
    if args.run or args.quiet:
        return run_once(
            paths,
            logger,
            attempt=max(args.attempt, 1),
            max_attempts=args.max_attempts,
            retry_delay=args.retry_delay,
            task_name=args.task_name or ap_bridge.TASK_NAME,
        )

    if args.check:
        state = api.bootstrap()
        # test_network() 是异步的（立刻返回 queued，结果走事件），这里要同步拿在线状态
        try:
            from autoportal import netprobe as _netprobe

            state["online"] = _netprobe.is_online()
        except Exception as exc:  # noqa: BLE001
            state["online"] = None
            state["onlineError"] = f"{type(exc).__name__}: {exc}"
        print(json.dumps(state, ensure_ascii=False, indent=2)[:2000])
        return 0

    # 单实例：第二次启动只把已有窗口提到前台，不重复起进程、不重复写启动日志
    _handle, already = single_instance.acquire("AutoPortal-React-GUI")
    if already:
        single_instance.focus_existing("AutoPortal")
        return 0

    logger.clear_old_logs(days=7)
    logger.section("界面启动")
    logger.info(f"AutoPortal {getattr(ap_bridge, '__version__', '')} · pid {os.getpid()} · 界面（React 版）")

    url = serve_web(paths.data_dir / "fonts")
    window = build_window(api, url)
    api.window = window

    if args.demo:
        os.environ["APJS_DEMO"] = args.demo  # 前端读完会自己按顺序切页

    webview.start(debug=False)
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()  # 打包后避免子进程重新执行 main()
    sys.exit(main())
