"""主流程：找认证页 → 填账号密码 → 提交 → 判定结果 → 清理，以及失败重试。"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import browser, netprobe, uia
from .logging_utils import Logger, save_last_error, save_last_result, suggestion_for
from .settings import portal_endpoint

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_NOT_CONFIGURED = 2
EXIT_NO_WINDOW = 3


@dataclass
class LoginResult:
    success: bool = False
    message: str = ""
    code: int = EXIT_FAIL
    detail: str = ""

    @classmethod
    def ok(cls, message: str, code: int = EXIT_OK) -> LoginResult:
        return cls(True, message, code)


def _short_url(url: str, limit: int = 96) -> str:
    """日志里用的短地址：超长查询串截断，避免一行日志糊满整个界面。"""
    text = str(url or "")
    if len(text) <= limit:
        return text
    head, sep, query = text.partition("?")
    if sep and len(head) + 1 < limit:
        keep = max(0, limit - len(head) - 2)
        return f"{head}?{query[:keep]}…"
    return text[: limit - 1] + "…"


def run_autofill(
    settings: dict,
    password: str,
    logger: Logger,
    no_submit: bool = False,
    no_close: bool = False,
) -> LoginResult:
    """执行一次自动填表：优先独立无头浏览器，认不出页面结构时回退到窗口方式。"""
    uia.ensure_available()
    logger.info("开始检查认证页状态…")

    # 1) 已经在线：顺手把还开着的认证页关掉（"关闭失败后重试"就靠这里生效）
    if settings.get("skipWhenOnline") and netprobe.is_online():
        existing = uia.find_portal_window(settings)
        if existing is not None and settings.get("closeAfterLogin") and not no_close:
            logger.info("网络已在线，但认证页还开着，先做关闭清理…")
            cleanup = uia.close_portal_after_login(
                existing, settings, logger, browser_was_running=True, no_close=no_close
            )
            if not cleanup.success:
                return LoginResult(False, "已在线，但关闭认证页失败", EXIT_FAIL, cleanup.detail)
        logger.ok("当前网络已在线，无需登录")
        return LoginResult.ok("已在线，跳过")

    # 1.5) 独立无头浏览器：不碰本机浏览器、不弹窗口，直接用 DevTools 协议填表
    if settings.get("headlessBrowser", True):
        from . import headless  # 局部导入：headless 反过来要 import 本模块

        if headless.is_available():
            from . import netprobe as _netprobe

            target_url = _netprobe.refresh_portal_url(
                settings, str(settings.get("portalHost") or ""), logger
            )
            logger.info("使用独立无头浏览器（独立配置 + 无窗口）")
            headless_result = headless.run(
                settings, password, logger.paths, logger,
                no_submit=no_submit, url=target_url,
            )
            if headless_result is not None:
                return headless_result
            logger.warning("无头浏览器方式没有完成，回退到常规窗口方式")
        else:
            logger.warning("系统里没有 Edge/Chrome，跳过无头方式")

    window = uia.find_portal_window(settings)
    wait_seconds = int(settings.get("waitSeconds") or 60)
    server_reachable: bool | None = None
    browser_was_running = browser.browser_count() > 0

    if window is not None:
        logger.ok(f"检测到认证页已经打开：{uia.window_title(window)}")
    else:
        # 开机后网络可能还没就绪，先等认证服务器可达，避免打开一个错误页
        host, port = portal_endpoint(settings)
        if host:
            deadline = time.monotonic() + wait_seconds
            reachable = netprobe.tcp_port_open(host, port)
            while not reachable and time.monotonic() < deadline:
                logger.debug(f"等待网络就绪（{host}:{port} 暂不可达）…")
                time.sleep(2)
                reachable = netprobe.tcp_port_open(host, port)
            server_reachable = reachable
            if not reachable:
                logger.warning(f"认证服务器 {host}:{port} 一直不可达，仍然尝试打开页面")

        url = netprobe.refresh_portal_url(settings, str(settings.get("portalHost") or ""), logger)
        logger.info(f"认证页尚未打开，正在用默认浏览器打开：{_short_url(url)}")
        try:
            browser.open_url(url)
        except Exception as exc:
            logger.error(f"打开浏览器失败：{exc}")
            return LoginResult(False, "打开浏览器失败", EXIT_FAIL, f"地址：{url}；错误：{exc}")
        window = uia.wait_portal_window(settings, wait_seconds)

    if window is None:
        reachable_text = "未知" if server_reachable is None else ("是" if server_reachable else "否")
        detail = (
            f"已等待 {wait_seconds} 秒；认证服务器可达={reachable_text}；浏览器进程数={browser.browser_count()}"
        )
        logger.error("没有找到认证页窗口。可能是浏览器启动慢，或默认浏览器拦截了弹窗。")
        return LoginResult(False, "找不到认证页窗口", EXIT_NO_WINDOW, detail)

    uia.focus_window(window)

    fields = uia.wait_credential_fields(window, 25)
    if fields is None:
        logger.warning("页面里没有找到密码输入框（可能已登录成功，或页面还没渲染完）")
        if netprobe.is_online():
            logger.ok("网络已在线，判定为已登录")
            return LoginResult.ok("已在线")
        return LoginResult(
            False,
            "没有找到密码输入框",
            EXIT_FAIL,
            f"窗口标题：{uia.window_title(window)}；{uia.page_control_summary(window)}",
        )

    logger.debug(
        f"找到表单：{fields.edit_count} 个输入框，提交按钮{'有' if fields.submit is not None else '无（改用回车）'}"
    )

    ok_user = True
    if fields.username is not None:
        ok_user = uia.set_element_text(fields.username, str(settings.get("username") or ""), verify="exact")
    else:
        logger.warning("没有识别到账号输入框，只填密码")
    ok_password = uia.set_element_text(fields.password, password, verify="nonempty")

    if not ok_user or not ok_password:
        logger.error("填写账号或密码失败（控件拒绝了写入）")
        return LoginResult(
            False,
            "填写失败",
            EXIT_FAIL,
            f"账号框写入={ok_user}；密码框写入={ok_password}；{uia.page_control_summary(window)}",
        )

    if no_submit or not settings.get("submit"):
        logger.ok("已填写账号密码（按配置不自动提交）")
        return LoginResult.ok("已填写")

    if not uia.submit_login(fields):
        logger.error("提交失败：既没找到登录按钮，回车也没生效")
        return LoginResult(
            False,
            "提交失败",
            EXIT_FAIL,
            f'没有找到名称含"登录/登陆"的按钮或链接；{uia.page_control_summary(window)}',
        )

    logger.info("已提交，等待结果…")

    login_ok = False
    online: bool | None = None  # 最后一次真实探测结果，报错时直接引用，不再重探
    deadline = time.monotonic() + 15
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(1.0, remaining))
        title = uia.window_title(window)
        if uia.SUCCESS_TITLE_RE.search(title):
            logger.ok(f"登录成功（页面提示：{title}）")
            login_ok = True
            break
        # 探测本身要发 HTTP：给它的超时必须从剩余预算里出，否则每轮最多能卡 4 秒，
        # 15 秒的等待会被拖成三十多秒，界面看起来就像卡死了。
        budget = deadline - time.monotonic()
        if budget <= 0.5:
            break
        online = netprobe.is_online(timeout=min(3.0, budget))
        if online:
            logger.ok("登录成功（网络已连通）")
            login_ok = True
            break

    if login_ok:
        cleanup = uia.close_portal_after_login(
            window, settings, logger, browser_was_running=browser_was_running, no_close=no_close
        )
        if not cleanup.success:
            logger.error(f"关闭认证页/浏览器失败：{cleanup.detail}")
            return LoginResult(False, "登录成功，但关闭网页/浏览器失败", EXIT_FAIL, cleanup.detail)
        return LoginResult.ok("登录成功")

    logger.warning("已提交但未确认成功，请检查页面提示（账号密码错误 / 需要验证码 / 已欠费 等）")
    title_now = uia.window_title(window)
    online_text = "未知" if online is None else ("是" if online else "否")
    return LoginResult(
        False,
        "已提交但未确认成功",
        EXIT_FAIL,
        (
            f"提交后 15 秒内未见成功标志；当前窗口标题：{title_now}；"
            f"网络在线={online_text}；{uia.page_control_summary(window)}"
        ),
    )


def report_failure(logger: Logger, result: LoginResult, attempt: int, max_attempts: int, paths) -> None:
    """把失败原因写日志 + 落盘 last-error.txt（开机静默失败后回来查）。"""
    logger.error(f"第 {attempt}/{max_attempts} 次执行失败：{result.message}")
    if result.detail:
        logger.error(f"失败详情：{result.detail}")
    logger.info(f"建议：{suggestion_for(result.message)}")
    save_last_error(paths, logger, result.message, result.detail, attempt, max_attempts)


def _restart_self(delay: float, attempt: int, max_attempts: int, retry_delay: int, extra_args: list[str]) -> int:
    """开机任务场景：等一会儿，然后用新进程重新执行，父进程等待并透传退出码。"""
    time.sleep(delay)
    args = ["--run", "--quiet", "--attempt", str(attempt + 1), "--max-attempts", str(max_attempts),
            "--retry-delay", str(retry_delay)]
    if getattr(sys, "frozen", False):
        command = [sys.executable, *args]
    else:
        command = [sys.executable, str(Path(sys.argv[0]).resolve()), *args]
    command.extend(extra_args)

    try:
        child = subprocess.Popen(command, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return EXIT_FAIL
    return_code = child.wait()
    return return_code


def run_with_retries(
    settings: dict,
    password: str,
    logger: Logger,
    paths,
    max_attempts: int = 0,
    retry_delay: int = 0,
    no_restart: bool = False,
    quiet: bool = False,
    no_close: bool = False,
    attempt: int = 1,
    extra_args: list[str] | None = None,
    on_result=None,
) -> int:
    """失败重试：开机任务用"新进程重启"，手动运行则原地重试。"""
    attempts = max_attempts if max_attempts > 0 else int(settings.get("maxAttempts") or 4)
    attempts = max(attempts, 1)
    delay_base = retry_delay if retry_delay > 0 else int(settings.get("retryDelaySec") or 30)
    delay_base = max(delay_base, 1)

    current = max(attempt, 1)
    extra_args = extra_args or []

    while current <= attempts:
        logger.info(f"===== 第 {current}/{attempts} 次执行 =====")
        try:
            result = run_autofill(settings, password, logger, no_close=no_close)
        except Exception as exc:  # noqa: BLE001 - 兜底，避免开机静默崩溃
            result = LoginResult(False, "程序执行异常", EXIT_FAIL, f"{type(exc).__name__}: {exc}")

        if on_result is not None:
            try:
                on_result(result)
            except Exception:
                pass

        if result.success:
            logger.ok(result.message)
            save_last_result(paths, result, current, attempts, source="task")
            return EXIT_OK

        report_failure(logger, result, current, attempts, paths)

        if no_restart:
            logger.warning("已指定不重试，停止")
            break
        if current >= attempts:
            break

        delay = min(delay_base * current, 180)
        logger.warning(f"{delay} 秒后重新执行（第 {current + 1}/{attempts} 次）…")

        if quiet:
            return _restart_self(delay, current, attempts, delay_base, extra_args)

        time.sleep(delay)
        current += 1

    logger.error(f"已尝试 {min(current, attempts)} 次仍未登录成功，请按上面的原因处理（详情见 logs\\last-error.txt）。")
    try:
        save_last_result(paths, result, min(current, attempts), attempts, source="task")
    except Exception:  # noqa: BLE001 - 记录结果失败不影响主流程
        pass
    return EXIT_FAIL


def no_window_exit_code() -> int:
    return EXIT_NO_WINDOW


def kill_self_later(seconds: int = 2) -> None:  # pragma: no cover - 卸载时用
    time.sleep(seconds)
    os._exit(0)
