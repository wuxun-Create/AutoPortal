"""网络探测：裸请求（不跟随跳转）、在线判定、TCP 可达、会话认证地址刷新。

四个能力：裸 HTTP 请求、在线判定、TCP 端口可达、刷新会话认证地址。
用 http.client 而不是 requests：校园网环境要绕过系统代理，也要拿到 302 的 Location。
"""

from __future__ import annotations

import http.client
import socket
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AutoPortal/2.0 (Python)"

ONLINE_PROBE_204 = "http://connectivitycheck.gstatic.com/generate_204"
ONLINE_PROBE_MSFT = "http://www.msftconnecttest.com/connecttest.txt"
PORTAL_URL_HINTS = ("a79.htm", "/eportal/", "srun_portal")


@dataclass
class BareResponse:
    status: int = 0
    location: str = ""
    body: str = ""
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status > 0 and not self.error


MAX_BODY_BYTES = 256 * 1024


def bare_request(url: str, timeout: float = 5.0, want_body: bool = True) -> BareResponse:
    """发一个不跟随 302 的 GET，返回状态码 / Location / 响应体。

    `want_body=False` 时不读响应体：判定"有没有被劫持"只看状态码和 Location，
    而认证页可能是一整个大页面，在校园网还没开通的时候读它纯属浪费带宽和时间。
    """
    result = BareResponse()
    parts = urlsplit(url)
    if not parts.hostname:
        result.error = "地址无法解析"
        return result

    scheme = (parts.scheme or "http").lower()
    port = parts.port or (443 if scheme == "https" else 80)
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query

    connection_class = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
    connection = None
    try:
        connection = connection_class(parts.hostname, port, timeout=max(float(timeout), 0.5))
        connection.request(
            "GET",
            path,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "*/*",
                "Connection": "close",
                "Cache-Control": "no-cache",
            },
        )
        response = connection.getresponse()
        result.status = int(response.status)
        result.location = response.getheader("Location") or ""
        if want_body:
            try:
                body = response.read(MAX_BODY_BYTES)
                result.body = body.decode("utf-8", errors="replace")
            except (OSError, http.client.HTTPException):
                result.body = ""
    except (TimeoutError, OSError, http.client.HTTPException) as exc:
        result.error = str(exc)
    finally:
        if connection is not None:
            try:
                connection.close()
            except OSError:
                pass
    return result


def is_online(timeout: float = 4.0) -> bool:
    """能否正常上网：拿到 204 或微软连通性文件即认为已认证。

    `timeout` 是整个判定的总预算，不是"每个探针各给这么多"。
    原来两个探针各自超时 4 秒，断网时这里能卡 8 秒多；而登录后判定成功
    的轮询是每秒调一次，一卡就把 15 秒的等待拖成三十多秒。
    """
    started = time.monotonic()
    probe = bare_request(ONLINE_PROBE_204, timeout, want_body=False)
    if probe.status == 204:
        return True
    remaining = timeout - (time.monotonic() - started)
    if remaining < 0.5:  # 预算已经用完，别再开第二个连接
        return False
    probe2 = bare_request(ONLINE_PROBE_MSFT, min(timeout, remaining))
    # 有跳转说明被劫持到认证页了，属于"没认证"
    return probe2.status == 200 and "Microsoft Connect Test" in probe2.body


def tcp_port_open(host: str, port: int, timeout: float = 1.5) -> bool:
    if not host:
        return False
    try:
        with socket.create_connection((host, int(port)), timeout=max(timeout, 0.2)):
            return True
    except (OSError, ValueError):
        return False


def refresh_portal_url(settings: dict, configured_host: str, log=None) -> str:
    """被劫持时 302 给出的地址带着本次会话的 wlanuserip / usermac，比配置里的更可靠。"""
    configured = str(settings.get("url") or "")
    if not settings.get("refreshUrl"):
        return configured

    probe = bare_request(ONLINE_PROBE_204, 5.0, want_body=False)
    location = (probe.location or "").strip()
    if not location:
        return configured

    if location.startswith("/") and configured_host:
        location = f"http://{configured_host}{location}"

    if configured_host:
        try:
            same_host = (urlsplit(location).hostname or "").lower() == configured_host.lower()
        except ValueError:
            same_host = False
        if same_host:
            if log:
                log.debug(f"已获取到本次会话的认证地址：{location}")
            return location
        if log:
            log.warning(f"跳转地址主机与配置不符（{location}），继续使用配置地址")
        return configured
    return location
