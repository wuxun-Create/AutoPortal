"""诊断报告：环境 / 配置 / 状态 / 上次失败 / 浏览器窗口 / 认证页控件。"""

from __future__ import annotations

import platform

from . import browser, netprobe, tasks, uia
from .app_paths import Paths, is_frozen
from .settings import is_configured, portal_endpoint, read_settings


def default_browser() -> str:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"SOFTWARE\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice",
        ) as key:
            return str(winreg.QueryValueEx(key, "ProgId")[0])
    except Exception:
        return "(未知)"


def build_report(paths: Paths) -> list[tuple[str, str]]:
    """返回 [(级别, 文本)]，级别用于界面着色：host/title/ok/warn/err/muted。"""
    lines: list[tuple[str, str]] = []
    settings = read_settings(paths)
    has_password = paths.secret.is_file()

    lines.append(("title", "── 环境 ──"))
    kind = "打包 exe" if is_frozen() else "源码运行"
    lines.append(("muted", f"Python     : {platform.python_version()}（{kind}）"))
    lines.append(("muted", f"系统       : {platform.platform()}"))
    lines.append(("muted", f"程序目录   : {paths.root}"))
    lines.append(("muted", f"默认浏览器 : {default_browser()}"))
    lines.append(("muted", f"uiautomation 可用: {'是' if uia.UIA_AVAILABLE else '否 ' + uia._UIA_ERROR}"))

    lines.append(("", ""))
    lines.append(("title", "── 配置 ──"))
    lines.append(("text", f"认证页地址 : {settings.get('url')}"))
    lines.append(("text", f"账号       : {settings.get('username') or '(未设置)'}"))
    lines.append(("text", f"密码       : {'已加密保存（DPAPI）' if has_password else '(未设置)'}"))
    lines.append(
        (
            "text",
            "自动提交   : {}；已在线跳过：{}；刷新地址：{}".format(
                settings.get("submit"), settings.get("skipWhenOnline"), settings.get("refreshUrl")
            ),
        )
    )
    lines.append(
        (
            "text",
            "关闭策略   : {}；等待秒数：{}；最多尝试：{} 次；重试间隔：{} 秒".format(
                settings.get("closeBrowserPolicy"),
                settings.get("waitSeconds"),
                settings.get("maxAttempts"),
                settings.get("retryDelaySec"),
            ),
        )
    )

    lines.append(("", ""))
    lines.append(("title", "── 状态 ──"))
    lines.append(("text", f"开机任务   : {tasks.task_summary()}"))
    online = netprobe.is_online()
    lines.append(("ok" if online else "warn", f"当前在线   : {'是' if online else '否'}"))
    host, port = portal_endpoint(settings)
    if host:
        reachable = netprobe.tcp_port_open(host, port)
        lines.append(
            ("ok" if reachable else "err", f"认证服务器 : {host}:{port} {'可达' if reachable else '不可达'}")
        )
    lines.append(("text", f"已配置     : {'是' if is_configured(paths, settings) else '否'}"))

    if paths.last_error.is_file():
        lines.append(("", ""))
        lines.append(("title", "── 上次失败 ──"))
        try:
            for row in paths.last_error.read_text(encoding="utf-8", errors="ignore").splitlines()[:6]:
                lines.append(("warn", row))
        except OSError:
            pass

    lines.append(("", ""))
    lines.append(("title", "── 浏览器窗口 ──"))
    try:
        rows = uia.describe_windows(settings)
    except Exception as exc:
        rows = []
        lines.append(("err", f"枚举窗口失败：{exc}"))
    if not rows:
        lines.append(("warn", "没有发现浏览器窗口"))
    matched = None
    for row in rows:
        flag = " ← 判定为认证页" if row["portal"] else ""
        lines.append(("ok" if row["portal"] else "text", f"[{row['index']}] {row['class']} | {row['title']}{flag}"))
        if row["url"]:
            lines.append(("muted", f"      地址栏：{row['url']}"))
        if row["portal"] and matched is None:
            matched = row["window"]

    if matched is not None:
        lines.append(("", ""))
        lines.append(("title", "── 认证页控件 ──"))
        info = uia.describe_fields(matched)
        if info["found"]:
            lines.append(("text", f"用户名框   : id={info['username_id']} name={info['username_name'] or '(无)'}"))
            lines.append(("text", f"密码框     : id={info['password_id']} name={info['password_name'] or '(无)'}"))
            lines.append(("text", f"登录按钮   : {info['submit_name'] or '(没找到，将用回车提交)'}"))
        else:
            lines.append(("warn", "没有找到密码输入框。页面里的可编辑控件："))
            for edit in info.get("edits", []) or [("(无)",)]:
                if isinstance(edit, dict):
                    lines.append(
                        ("muted", f"  id={edit['id'] or '-':<14} name={edit['name'] or '-':<18} 密码框={edit['password']}")
                    )

    lines.append(("", ""))
    lines.append(("muted", f"日志目录   : {paths.log_dir}"))
    return lines


def build_report_text(paths: Paths) -> str:
    return "\n".join(f"{text}" for _level, text in build_report(paths))


def probe_online_and_browser() -> dict:
    return {
        "online": netprobe.is_online(),
        "browsers": browser.browser_count(),
        "task": tasks.task_summary(),
    }
