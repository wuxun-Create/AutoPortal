"""日志：写文件 + 广播给界面（线程安全），并提供"失败报告"落盘。"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from .app_paths import Paths

Levels = ("DEBUG", "INFO", "OK", "WARN", "ERROR")

Listener = Callable[[str, str], None]  # (line, level)


class Logger:
    """一个进程内共享的日志器：文件追加 + 回调列表。"""

    def __init__(self, paths: Paths, quiet: bool = False) -> None:
        self.paths = paths
        self.quiet = quiet
        self._listeners: list[Listener] = []
        self._lock = threading.RLock()
        self._log_file: Path | None = None
        self._last_message: str = ""
        self._last_level: str = ""
        self._last_time: float = 0.0
        self._dropped: int = 0
        self.paths.ensure_dirs()

    # ---------------------------------------------------------------- 订阅
    def subscribe(self, listener: Listener) -> None:
        with self._lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def unsubscribe(self, listener: Listener) -> None:
        with self._lock:
            if listener in self._listeners:
                self._listeners.remove(listener)

    @property
    def log_file(self) -> Path:
        return self._log_file or self.paths.today_log()

    # ---------------------------------------------------------------- 写日志
    def log(self, message: str, level: str = "INFO", dedupe: float = 1.5) -> str:
        """写一行日志。

        `dedupe`：同一条内容在这么多秒内重复出现时只保留第一条
        —— 界面轮询、重试循环很容易把同一句话刷成一片，看起来像"日志坏了"。
        """
        level = level if level in Levels else "INFO"
        now = time.monotonic()
        with self._lock:
            if (
                dedupe > 0
                and message == self._last_message
                and level == self._last_level
                and (now - self._last_time) < dedupe
            ):
                self._dropped += 1
                self._last_time = now
                return f"{datetime.now():%Y-%m-%d %H:%M:%S} [{level}] {message}"
            if self._dropped:
                dropped, self._dropped = self._dropped, 0
                note = f"{datetime.now():%Y-%m-%d %H:%M:%S} [DEBUG] 上一条重复了 {dropped} 次，已省略"
                self._write(note)
            self._last_message = message
            self._last_level = level
            self._last_time = now

        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} [{level}] {message}"
        with self._lock:
            self._write(line)
            for listener in list(self._listeners):
                try:
                    listener(line, level)
                except Exception:  # 界面异常不影响主流程
                    pass
        return line

    def _write(self, line: str) -> None:
        try:
            self.paths.log_dir.mkdir(parents=True, exist_ok=True)
            self._log_file = self.paths.today_log()
            with self._log_file.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
        except OSError:
            pass

    def section(self, title: str) -> str:
        """在日志里画一条分节线，方便一眼看出每次启动的分界。"""
        bar = "=" * 12
        return self.log(f"{bar} {title} {bar}", "INFO", dedupe=0)

    def debug(self, message: str) -> str:
        return self.log(message, "DEBUG")

    def info(self, message: str) -> str:
        return self.log(message, "INFO")

    def ok(self, message: str) -> str:
        return self.log(message, "OK")

    def warning(self, message: str) -> str:
        """警告。名字对齐标准库 logging，日志级别仍是 "WARN"（界面按这个着色）。"""
        return self.log(message, "WARN")

    # 保留旧名字，外部脚本和旧调用点仍可用
    warn = warning

    def error(self, message: str) -> str:
        return self.log(message, "ERROR")

    # ---------------------------------------------------------------- 维护
    def clear_old_logs(self, days: int = 7) -> None:
        try:
            if not self.paths.log_dir.is_dir():
                return
            limit = datetime.now() - timedelta(days=days)
            for item in self.paths.log_dir.glob("autoportal-*.log"):
                try:
                    if datetime.fromtimestamp(item.stat().st_mtime) < limit:
                        item.unlink(missing_ok=True)
                except OSError:
                    pass
        except OSError:
            pass

    def tail_log(self, lines: int = 15) -> list[str]:
        try:
            content = self.log_file.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return []
        return content[-lines:]


# -------------------------------------------------------------------- 建议
SUGGESTIONS: list[tuple[str, str]] = [
    ("尚未配置", "先在界面里填写认证页地址、账号、密码，保存后再执行。"),
    ("密码解密失败|密码读取失败", "重新输入一次密码（换了 Windows 用户或凭据文件损坏时会这样）。"),
    ("打开浏览器失败", "检查默认浏览器能否正常打开网页；也可以先用浏览器手动访问一次认证页。"),
    ("找不到认证页窗口", "可能是浏览器启动慢或被拦截。确认默认浏览器能打开网页，且浏览器不要以管理员身份运行。"),
    ("没有找到密码输入框", "页面可能还没渲染完（程序会自动重试），或认证页结构变了。运行「诊断」看页面里到底有哪些控件。"),
    ("填写失败", "输入框拒绝了写入。运行「诊断」确认账号框/密码框识别是否正确。"),
    ("提交失败", "既没找到“登录”按钮、回车也无效。可能按钮是图片，运行「诊断」看按钮列表。"),
    ("已提交但未确认成功", "多半是账号或密码错误、欠费、需要验证码。先手动登录一次看页面提示。"),
    ("关闭.*失败|仍有.*Edge 进程|仍然存在|仍然显示", "认证页或浏览器没能关掉（可能卡住、或有弹窗挡住）。可以关闭“登录后关页面”，或把策略改成 never。"),
    ("认证服务器.*不可达", "开机后网络还没就绪，程序会自动重试；一直不行就把“等待秒数”调大。"),
    ("脚本执行异常|执行异常", "程序内部抛异常，详情见 logs\\last-error.txt。"),
]


def suggestion_for(reason: str) -> str:
    import re

    if not reason or not reason.strip():
        return "打开「诊断」页查看详细状态，或看 logs 目录下的日志。"
    for pattern, text in SUGGESTIONS:
        try:
            if re.search(pattern, reason):
                return text
        except re.error:
            continue
    return "打开「诊断」页查看详细状态，或看 logs 目录下的日志。"


def save_last_error(
    paths: Paths,
    logger: Logger,
    reason: str,
    detail: str,
    attempt: int = 1,
    max_attempts: int = 1,
) -> None:
    """把最近一次失败写进 logs/last-error.txt（开机静默失败后回来查）。"""
    suggestion = suggestion_for(reason)
    lines = [
        f"时间     : {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"尝试     : 第 {attempt}/{max_attempts} 次",
        f"原因     : {reason}",
    ]
    if detail:
        lines.append(f"详情     : {detail}")
    if suggestion:
        lines.append(f"建议     : {suggestion}")
    lines.append(f"程序     : {paths.root}")
    lines.append("")
    lines.append("—— 当天的日志（最后 15 行）——")
    lines.extend(logger.tail_log(15))
    try:
        paths.log_dir.mkdir(parents=True, exist_ok=True)
        paths.last_error.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    except OSError:
        pass


def save_last_result(paths, result, attempt: int = 1, max_attempts: int = 1, source: str = "") -> None:
    """记录最近一次执行结果（成功也记），供界面「上次结果」显示。"""
    import json
    from datetime import datetime

    data = {
        "ok": bool(getattr(result, "success", False)),
        "message": str(getattr(result, "message", "") or ""),
        "detail": str(getattr(result, "detail", "") or ""),
        "code": int(getattr(result, "code", 0) or 0),
        "attempt": int(attempt),
        "maxAttempts": int(max_attempts),
        "source": source,
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        paths.data_dir.mkdir(parents=True, exist_ok=True)
        paths.last_result.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    if data["ok"]:
        clear_last_error(paths)


def clear_last_error(paths) -> None:
    """成功时把旧失败记录清掉，避免「上次结果」被历史错误顶住。"""
    try:
        if paths.last_error.exists():
            paths.last_error.unlink()
    except OSError:
        pass
