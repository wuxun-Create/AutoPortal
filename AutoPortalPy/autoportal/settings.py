"""配置读写：默认值补全、类型校验、原子写入 settings.json。"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlsplit

from .app_paths import Paths

DEFAULT_URL = (
    "http://182.98.163.154:1500/a79.htm"
    "?wlanuserip=100.73.68.102"
    "&wlanacname=JX-NC-ECL-BAS-1.MAN.ME60-X16"
    "&wlanacip=220.177.168.156"
    "&usermac=cf82a5edd8f3284fadb5c317626f574f84f811381eb70bdc"
)

# 默认配置（新增键直接加在这里，读的时候会自动补全）
DEFAULT_SETTINGS: dict[str, Any] = {
    "url": DEFAULT_URL,
    "username": "",
    "portalHost": "182.98.163.154",
    "pageTitle": "上网登录页",
    "submit": True,
    "refreshUrl": True,
    "skipWhenOnline": True,
    "waitSeconds": 60,
    "autoStart": True,
    "maxAttempts": 4,
    "retryDelaySec": 30,
    "closeAfterLogin": True,
    "closeBrowserPolicy": "auto",  # auto | always | never
    "closeWaitSeconds": 8,
    # ↓ 界面相关的配置
    "theme": "dark",  # dark | light | system
    "delaySeconds": 20,  # 开机延迟，注册任务时用
    "diagnoseOnStart": True,
    "headlessBrowser": True,
    "templateId": "",
    "disclaimerAccepted": False,  # 首次启动的免责声明是否点过确认       # 上次选中的账号模板（保存设置时一起落盘）   # 用独立无头浏览器认证（不碰本机浏览器）
    "fontFamily": "",  # 空 = 默认微软雅黑 UI；也可以填系统字体族名
    "fontFile": "",  # 自定义字体：相对程序目录的路径（data/fonts/xxx.ttf）
}

BOOL_KEYS = {
    "submit",
    "refreshUrl",
    "skipWhenOnline",
    "autoStart",
    "closeAfterLogin",
    "diagnoseOnStart",
    "headlessBrowser",
    "disclaimerAccepted",
}
INT_KEYS = {"waitSeconds", "maxAttempts", "retryDelaySec", "closeWaitSeconds", "delaySeconds"}


def _coerce(key: str, value: Any) -> Any:
    try:
        if key in BOOL_KEYS:
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "y", "on")
            return bool(value)
        if key in INT_KEYS:
            return int(value)
    except (TypeError, ValueError):
        return DEFAULT_SETTINGS.get(key)
    return value


def read_settings(paths: Paths) -> dict[str, Any]:
    """读配置：文件不存在或损坏都退回默认值，并且补齐缺失键。"""
    data: dict[str, Any] = {}
    try:
        if paths.settings.is_file():
            raw = paths.settings.read_text(encoding="utf-8-sig")
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                data = loaded
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        data = {}

    settings: dict[str, Any] = {}
    for key, default in DEFAULT_SETTINGS.items():
        value = data.get(key, default)
        settings[key] = _coerce(key, value) if value is not None else default

    policy = str(settings.get("closeBrowserPolicy") or "auto").strip().lower()
    if policy not in ("auto", "always", "never"):
        policy = "auto"
    settings["closeBrowserPolicy"] = policy

    theme = str(settings.get("theme") or "dark").strip().lower()
    if theme not in ("dark", "light", "system"):
        theme = "dark"
    settings["theme"] = theme

    # 认证页主机跟随 url，避免改地址忘改 host 导致认不出窗口
    host = portal_host_from_url(str(settings["url"]))
    if host:
        settings["portalHost"] = host
    return settings


def save_settings(paths: Paths, settings: dict[str, Any]) -> None:
    paths.ensure_dirs()
    ordered = {key: settings.get(key, default) for key, default in DEFAULT_SETTINGS.items()}
    paths.settings.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def portal_host_from_url(url: str) -> str:
    try:
        return urlsplit(str(url).strip()).hostname or ""
    except ValueError:
        return ""


def portal_endpoint(settings: dict[str, Any]) -> tuple[str, int]:
    """从认证页地址取 host:port（用于判断开机后网络是否就绪）。"""
    host, port = "", 80
    try:
        parts = urlsplit(str(settings.get("url") or ""))
        if parts.hostname:
            host = parts.hostname
            port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
    except ValueError:
        pass
    if not host:
        fallback = str(settings.get("portalHost") or "")
        if fallback and ":" not in fallback and "/" not in fallback:
            host = fallback
    return host, port


def is_configured(paths: Paths, settings: dict[str, Any]) -> bool:
    return bool(str(settings.get("username") or "").strip()) and paths.secret.is_file()
