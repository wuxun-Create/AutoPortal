"""AutoPortal React 版 · Python ↔ JS 桥接层。

界面是 `dist/` 里的 React 应用，所有动作都通过 `ApiProxy.call(method, args)` 打到这里。
这一层只做三件事：
1. 提供程序的目录与数据目录（data/ 与 logs/）；
2. 把 settings / login / tasks / diagnostics / fonts / templates 这些模块包装成可被前端调用的方法；
3. 把日志和状态用事件推给前端（前端每 280 ms 轮询一次 poll_events）。
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

WEBVIEW_ROOT = Path(__file__).resolve().parent.parent


def _ensure_autoportal_on_path() -> None:
    """找到纯 Python 版的 `autoportal` 包并加进 sys.path。

    * 源码运行：AutoPortal_React/../AutoPortalPy/autoportal
    * 打包运行：exe 里已经带上（_MEIPASS），其次看同级的 AutoPortalPy
    """
    candidates = [
        WEBVIEW_ROOT,
        WEBVIEW_ROOT.parent / "AutoPortalPy",
        Path(getattr(sys, "_MEIPASS", WEBVIEW_ROOT)),
    ]
    for base in candidates:
        try:
            if (Path(base) / "autoportal" / "__init__.py").is_file():
                entry = str(Path(base))
                if entry not in sys.path:
                    sys.path.insert(0, entry)
                return
        except OSError:
            continue


_ensure_autoportal_on_path()

from autoportal import (  # noqa: E402
    __app_name__,
    __app_title__,
    __author__,
    __author_email2__,
    __author_email__,
    __version__,
    browser,
    diagnostics,
    fonts,
    login,
    netprobe,
    secrets_win,
    tasks,
    templates,
    uia,
    uninstall,
)
from autoportal.app_paths import Paths  # noqa: E402
from autoportal.logging_utils import Logger, save_last_result  # noqa: E402
from autoportal.settings import (  # noqa: E402
    DEFAULT_SETTINGS,
    _coerce,
    is_configured,
    portal_host_from_url,
    read_settings,
    save_settings,
)

# 开机任务名：界面、静默执行、卸载三处都用这一个常量
TASK_NAME = "AutoPortal-AutoFill-React"

_LOG_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\s+\[([A-Z]+)\]\s?(.*)$")


def _split_log_line(line: str, level: str = "INFO") -> tuple[str, str]:
    """把一整行日志拆成 (时间戳, 内容)；拆不出来就原样返回。"""
    match = _LOG_RE.match(str(line).strip())
    if match:
        return match.group(1), match.group(3)
    return "", str(line).strip()
INT_KEYS = ("waitSeconds", "maxAttempts", "retryDelaySec", "closeWaitSeconds", "delaySeconds")
BOOL_KEYS = ("submit", "skipWhenOnline", "refreshUrl", "closeAfterLogin", "autoStart", "diagnoseOnStart")
POLICY_VALUES = ("auto", "always", "never")


def _seed_from_installed(root: Path) -> None:
    """首次运行时，从已安装的主程序那儿继承账号/密码/开关，不用重新配置。"""
    target = Path(root) / "data"
    if (target / "settings.json").is_file():
        return
    appdata = os.environ.get("LOCALAPPDATA")
    if not appdata:
        return
    source = Path(appdata) / "Programs" / "AutoPortal" / "data"
    if not source.is_dir():
        return
    try:
        target.mkdir(parents=True, exist_ok=True)
        for name in ("settings.json", "secret.dat"):
            item = source / name
            if item.is_file():
                shutil.copy2(item, target / name)
    except OSError:
        pass


class JsPaths(Paths):
    """程序自己的目录：程序目录下 data/ 与 logs/。"""

    def __init__(self, root: Path) -> None:
        _seed_from_installed(root)
        super().__init__(config_path=str(Path(root) / "data" / "settings.json"))
        self.root = Path(root)
        self.data_dir = self.root / "data"
        self.settings = self.data_dir / "settings.json"
        self.secret = self.data_dir / "secret.dat"
        self.log_dir = self.root / "logs"
        self.assets = self.root / "assets"
        self.icon = self.assets / "app.ico"
        self.last_error = self.log_dir / "last-error.txt"


def app_root() -> Path:
    """打包后是 exe 所在目录；源码运行时是仓库里的 AutoPortal_React/。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


class Bridge:
    def __init__(self, paths: JsPaths, logger: Logger) -> None:
        self.paths = paths
        self.logger = logger
        self.window: Any = None
        self._busy = False
        self._lock = threading.Lock()
        self._events: queue.Queue[dict] = queue.Queue()
        self._diag_running = False
        self._font_cache: tuple[int, list[dict]] | None = None
        logger.subscribe(self._on_log)

    # ------------------------------------------------------------------ 事件
    def _emit(self, event: str, payload: Any) -> None:
        """只入队，不做任何跨线程/跨进程调用（evaluate_js 必须由 UI 线程执行）。"""
        try:
            self._events.put_nowait({"event": event, "data": payload})
        except Exception:  # noqa: BLE001
            pass

    def _drain_events(self) -> int:
        """清空事件队列，返回丢掉几条。

        界面还没连上时写的日志（例如启动那几行）也会进队列；
        如果不清，前端 bootstrap 从文件读一遍、poll 又收到一遍 → 界面里每条都出现两次。
        """
        dropped = 0
        while True:
            try:
                self._events.get_nowait()
                dropped += 1
            except queue.Empty:
                break
        return dropped

    def poll_events(self, limit: int = 40) -> list:
        """前端定时来取事件。

        不用 window.evaluate_js 反向推：EdgeChromium 后端里 evaluate_js 必须跑在
        UI 线程，从工作线程调用会静默失败甚至卡死界面。轮询最稳。
        """
        out = []
        for _ in range(max(1, min(int(limit), 100))):
            try:
                out.append(self._events.get_nowait())
            except queue.Empty:
                break
        return out

    def _on_log(self, line: str, level: str) -> None:
        """Logger 的回调是 listener(line, level)，line 形如 `2026-11-17 20:00:00 [INFO] 内容`。

        之前把参数顺序写错（还多要了一个 stamp），Logger 内部 try/except 把异常吞了，
        结果前端一条实时日志都收不到——这就是"主页日志和日志页不同步"的根因。
        """
        stamp, message = _split_log_line(str(line), str(level))
        self._emit("log", {"level": level, "message": message, "stamp": stamp, "line": str(line)})

    # ------------------------------------------------------------------ 状态
    def _settings_view(self, settings: dict) -> dict:
        data = dict(DEFAULT_SETTINGS)
        data.update({k: v for k, v in settings.items() if not str(k).startswith("_")})
        data.pop("password", None)

        # 老版本升上来时 templateId 是空的：如果有模板的账号/地址正好和当前配置一致，
        # 就默认把它当成"已选中"，省得用户以为"模板没记住"（只影响界面，不写盘）。
        if not str(data.get("templateId") or ""):
            account = str(data.get("username") or "").strip()
            url = str(data.get("url") or "").strip()
            if account:
                for item in templates.list_items(self.paths):
                    if item.get("broken") or item.get("account") != account:
                        continue
                    content = templates.read_item(self.paths, item.get("id") or "") or {}
                    if url and content.get("url") and content.get("url") != url:
                        continue
                    data["templateId"] = item.get("id") or ""
                    break
        return data

    def _state(self) -> dict:
        # 注意：这里不要顺手调 tasks.task_summary()/task_installed()。
        # 它们每次都会起一个 schtasks.exe 子进程（40 ms 上下），而 _state() 每刷一次
        # 界面要跑两遍 —— 原来那两个返回值根本没人用，纯属白烧 80 ms。
        # 真实状态由 _task_status() 统一查（内部有 2.5 秒缓存）。
        settings = read_settings(self.paths)
        return {
            "appName": __app_name__,
            "appTitle": __app_title__,
            "version": __version__,
            "author": __author__,
            "authorEmail": __author_email__,
            "authorEmail2": __author_email2__,
            "root": str(self.paths.root),
            "configPath": str(self.paths.settings),
            "logDir": str(self.paths.log_dir),
            "settings": self._settings_view(settings),
            "configured": is_configured(self.paths, settings),
            "hasPassword": secrets_win.has_password(self.paths.secret),
            "portalHost": portal_host_from_url(str(settings.get("url") or "")),
            "task": self._task_status(),
            "fonts": self._font_list(),
            "busy": self._busy,
            "lastResult": self._read_last_result(),
        }

    def bootstrap(self) -> dict:
        """前端启动时拿一次全量状态。"""
        state = self._state()  # 里面已经带了 fonts，不用再算一遍
        state["theme"] = "dark" if read_settings(self.paths).get("theme") != "light" else "light"
        state["logs"] = self._read_log_lines()
        state["lastError"] = self._read_last_error()
        demo = os.environ.get("APJS_DEMO", "")
        state["demo"] = [p for p in demo.split(",") if p]
        state["debug"] = os.environ.get("APJS_DEBUG", "")
        # 不在启动时同步探测联网：没网时那 1.2 秒会白等，界面还等着渲染。
        # 状态由前端启动后调 test_network（线程里跑）通过 "test" 事件回填。
        state["online"] = None
        # 快照已经包含到当前为止的所有行，队列里那些"界面未连接时"的日志事件要丢掉，
        # 否则前端会把同一行再追加一次（历史上「界面已启动」出现两条就是这个原因）。
        self._drain_events()
        return state

    def refresh(self) -> dict:
        """立刻返回当前状态，联网探测放到后台线程，结果用 "state" 事件推。"""
        state = self._state()

        def worker() -> None:
            fresh = self._state()
            fresh["online"] = netprobe.is_online()
            self._emit("state", fresh)

        threading.Thread(target=worker, daemon=True).start()
        return state

    # ---------------------------------------------------------------- 免责声明
    def accept_disclaimer(self) -> dict:
        """首次启动点「确认」后写一个标记，以后不再弹。"""
        settings = read_settings(self.paths)
        settings["disclaimerAccepted"] = True
        try:
            save_settings(self.paths, settings)
        except OSError as exc:
            return {"ok": False, "message": f"写入失败：{exc}", "state": self._state()}
        self.logger.info("已确认免责声明。")
        return {"ok": True, "state": self._state()}

    # ---------------------------------------------------------------- 密码
    def reveal_password(self) -> dict:
        """把已保存的密码交给界面预填（本地 DPAPI 解密，只有设置页会主动要）。

        注意：不放进 _state()，避免密码明文跟着每次状态刷新到处跑。
        """
        try:
            password = secrets_win.load_password(self.paths.secret) or ""
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": f"读取密码失败：{exc}", "password": ""}
        return {"ok": True, "password": password}

    # ---------------------------------------------------------------- 账号模板
    def list_templates(self) -> dict:
        """列出已保存的模板（不含密码）。"""
        return {"ok": True, "items": templates.list_items(self.paths)}

    def save_template(self, payload: dict | None = None) -> dict:
        """把「地址 + 标题关键字 + 账号 + 密码」存成一条模板；同名字等于覆盖。"""
        payload = dict(payload or {})
        content = {
            "url": str(payload.get("url") or "").strip(),
            "pageTitle": str(payload.get("pageTitle") or "").strip(),
            "username": str(payload.get("username") or "").strip(),
            "password": str(payload.get("password") or ""),
        }
        if not content["password"]:
            # 表单里密码留空时，用已经保存的那个，避免存出一条没有密码的模板
            content["password"] = secrets_win.load_password(self.paths.secret) or ""
        ok, message, items = templates.save_item(
            self.paths, str(payload.get("name") or ""), content, str(payload.get("id") or "")
        )
        return {"ok": ok, "message": message, "items": items}

    def apply_template(self, template_id: str = "") -> dict:
        """套用模板：地址 / 标题关键字 / 账号写回设置，密码写回 secret.dat。"""
        content = templates.read_item(self.paths, str(template_id or ""))
        if content is None:
            return {
                "ok": False,
                "message": "这条模板解不开（换了 Windows 用户或文件损坏）",
                "items": templates.list_items(self.paths),
                "state": self._state(),
            }

        settings = read_settings(self.paths)
        for key in ("url", "pageTitle", "username"):
            if content.get(key):
                settings[key] = content[key]
        # 记住"当前选中哪条模板"，下次打开界面下拉还能停在这条
        settings["templateId"] = str(template_id or "")

        if content.get("password"):
            try:
                secrets_win.save_password(self.paths.secret, content["password"])
            except Exception as exc:  # noqa: BLE001
                return {
                    "ok": False,
                    "message": f"密码写入失败：{exc}",
                    "items": templates.list_items(self.paths),
                    "state": self._state(),
                }

        try:
            save_settings(self.paths, settings)
        except OSError as exc:
            return {"ok": False, "message": f"配置写入失败：{exc}", "items": templates.list_items(self.paths)}

        return {
            "ok": True,
            "message": f"已套用模板「{content.get('name') or ''}」",
            "items": templates.list_items(self.paths),
            "state": self._state(),
        }

    def delete_template(self, template_id: str = "") -> dict:
        ok, message, items = templates.delete_item(self.paths, str(template_id or ""))
        if ok:
            settings = read_settings(self.paths)
            if str(settings.get("templateId") or "") == str(template_id or ""):
                settings["templateId"] = ""
                try:
                    save_settings(self.paths, settings)
                except OSError:
                    pass
        return {"ok": ok, "message": message, "items": items}

    def _read_log_lines(self, limit: int = 400) -> list[dict]:
        """读当天日志，字段和实时事件保持一致：stamp / level / message / line。"""
        path = self.paths.today_log()
        try:
            # 只读文件尾部：日志一天天变长，全量读进来只为取最后几百行不划算
            size = path.stat().st_size
            with path.open("rb") as handle:
                if size > 256 * 1024:
                    handle.seek(size - 256 * 1024)
                    handle.readline()  # 丢掉被截断的半行
                text = handle.read().decode("utf-8", errors="ignore")
        except OSError:
            return []
        lines = [line for line in text.splitlines() if line.strip()]
        out: list[dict] = []
        for raw in lines[-limit:]:
            level = "INFO"
            for candidate in ("ERROR", "WARN", "OK", "DEBUG", "INFO"):
                if f"[{candidate}]" in raw:
                    level = candidate
                    break
            stamp, message = _split_log_line(raw, level)
            out.append({"level": level, "stamp": stamp, "message": message, "line": raw})
        return out

    def _read_last_result(self) -> dict | None:
        """最近一次执行结果（成功也记），界面「上次结果」用。"""
        import json as _json

        try:
            raw = self.paths.last_result.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return None
        try:
            data = _json.loads(raw)
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def _read_last_error(self) -> dict | None:
        try:
            text = self.paths.last_error.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return None
        if not text.strip():
            return None
        data: dict[str, str] = {}
        for line in text.splitlines():
            for key in ("时间", "尝试", "原因", "详情", "建议", "程序"):
                if line.strip().startswith(key):
                    for sep in ("：", ":"):
                        if sep in line:
                            data[key] = line.split(sep, 1)[1].strip()
                            break
        return {"raw": text.strip(), **data}

    # -- 字体 -----------------------------------------------------------
    def _font_dir(self) -> Path:
        return self.paths.data_dir / "fonts"

    def _user_fonts(self) -> list[dict]:
        """扫描 data/fonts 里用户上传的字体（不依赖 Tk，打包后也能用）。"""
        out: list[dict] = []
        folder = self._font_dir()
        try:
            files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".ttf", ".otf", ".ttc"))
        except OSError:
            return out
        seen: set[str] = set()
        for path in files:
            family = ""
            try:
                family = fonts.family_from_file(path) or ""
            except Exception:  # noqa: BLE001
                family = ""
            family = family or path.stem
            if family in seen:  # 同名文件只列一次，避免下拉里出现重复项
                continue
            seen.add(family)
            out.append({
                "display": family,
                "value": family,
                "kind": "user",
                "file": path.name,
            })
        return out

    def _font_dir_stamp(self) -> int:
        """data/fonts 的修改时间，用来判断字体列表要不要重算。"""
        try:
            return int(self._font_dir().stat().st_mtime_ns)
        except OSError:
            return 0

    def _font_list(self) -> list[dict]:
        # 列表只跟 data/fonts 里的文件有关；目录没动就直接复用上次结果，
        # 免得每次刷状态都去开一遍字体文件。
        stamp = self._font_dir_stamp()
        cached = getattr(self, "_font_cache", None)
        if cached is not None and cached[0] == stamp:
            return [dict(item) for item in cached[1]]

        result = self._font_list_uncached()
        self._font_cache = (stamp, [dict(item) for item in result])
        return result

    def _font_list_uncached(self) -> list[dict]:
        result: list[dict] = list(self._user_fonts())
        seen = {item["value"] for item in result}

        curated: list[tuple[str, str]] = []
        try:
            curated = fonts.curated_families(fonts.system_families())
        except Exception:  # noqa: BLE001
            curated = []
        if not curated:
            curated = [
                ("微软雅黑", "Microsoft YaHei UI"),
                ("宋体", "SimSun"),
                ("黑体", "SimHei"),
                ("楷体", "KaiTi"),
                ("等线", "DengXian"),
                ("仿宋", "FangSong"),
            ]
        for display, value in curated:
            if value in seen:
                continue
            seen.add(value)
            result.append({"display": display, "value": value, "kind": "system"})
        return result

    def save(self, payload: dict | None = None) -> dict:
        """保存配置。支持只传一部分字段（快捷开关就只传一个键）。"""
        payload = dict(payload or {})
        settings = read_settings(self.paths)
        errors: list[str] = []

        # ---- 文本字段 ----
        for key in ("url", "pageTitle", "username", "templateId"):
            if key in payload:
                settings[key] = str(payload.get(key) or "").strip()

        # ---- 数字 / 布尔 ----
        for key in ("waitSeconds", "maxAttempts", "retryDelaySec", "closeWaitSeconds", "delaySeconds",
                    "submit", "refreshUrl", "skipWhenOnline", "closeAfterLogin", "diagnoseOnStart",
                    "headlessBrowser"):
            if key in payload:
                settings[key] = _coerce(key, payload[key])

        # ---- 枚举 ----
        if "closeBrowserPolicy" in payload:
            policy = str(payload.get("closeBrowserPolicy") or "auto").strip().lower()
            settings["closeBrowserPolicy"] = policy if policy in ("auto", "always", "never") else "auto"

        if "fontFamily" in payload:
            settings["fontFamily"] = str(payload.get("fontFamily") or "").strip()

        # ---- 校验 ----
        url = str(settings.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            errors.append("认证页地址要以 http:// 或 https:// 开头")
        if "username" in payload and not str(settings.get("username") or "").strip():
            errors.append("账号不能为空")

        ranges = (
            ("waitSeconds", 1, 300, "等待网络秒数"),
            ("maxAttempts", 1, 10, "最多尝试次数"),
            ("retryDelaySec", 1, 600, "首次重试间隔"),
            ("closeWaitSeconds", 0, 60, "关闭等待"),
            ("delaySeconds", 0, 600, "开机延迟"),
        )
        for key, low, high, label in ranges:
            if key not in payload:
                continue
            value = settings.get(key)
            if not isinstance(value, int) or not (low <= value <= high):
                errors.append(f"{label}要在 {low}–{high} 之间")

        if errors:
            return {"ok": False, "errors": errors, "state": self._state()}

        # ---- 密码：留空表示不改 ----
        password = str(payload.get("password") or "")
        if password:
            try:
                secrets_win.save_password(self.paths.secret, password)
                settings["fontFamily"] = settings.get("fontFamily", "")
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "errors": [f"密码保存失败：{exc}"], "state": self._state()}

        try:
            save_settings(self.paths, settings)
        except OSError as exc:
            return {"ok": False, "errors": [f"写入配置失败：{exc}"], "state": self._state()}

        self.logger.ok("配置已保存。")
        if password:
            self.logger.ok("密码已加密保存（DPAPI）。")
        return {"ok": True, "errors": [], "state": self._state()}

    def set_theme(self, theme: str) -> dict:
        """切换深浅色并持久化（前端点主题按钮走这里）。"""
        value = str(theme or "").strip().lower()
        if value not in ("dark", "light", "system"):
            value = "dark"
        settings = read_settings(self.paths)
        settings["theme"] = value
        save_settings(self.paths, settings)
        self.logger.info(f"界面主题：{value}")
        return {"ok": True, "theme": value, "state": self._state()}

    def set_font(self, family: str) -> dict:
        settings = read_settings(self.paths)
        settings["fontFamily"] = "" if family in ("", "default") else family
        save_settings(self.paths, settings)
        self.logger.info(f"界面字体：{family or '默认'}")
        return {"ok": True, "family": settings["fontFamily"], "fonts": self._font_list()}

    def upload_font(self) -> dict:
        """弹出文件选择框，把字体注册到本进程并保存。"""
        try:
            import webview  # 延迟导入：只有真正需要时才用
            picked = self.window.create_file_dialog(
                webview.OPEN_DIALOG, allow_multiple=False,
                file_types=("字体文件 (*.ttf;*.otf;*.ttc)", "所有文件 (*.*)"),
            )
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": f"打开文件对话框失败：{exc}"}
        if not picked:
            return {"ok": False, "message": "已取消"}
        source = Path(picked[0])
        try:
            stored = fonts.store_font(source, self.paths.data_dir / "fonts")
            family = fonts.family_from_file(stored)
            if not family:
                return {"ok": False, "message": "这个字体文件读不出字族名，换一个试试"}
            fonts.register_font_file(stored)
            settings = read_settings(self.paths)
            settings["fontFamily"] = family
            settings["fontFile"] = str(stored.name)
            save_settings(self.paths, settings)
            self.logger.ok(f"已安装字体：{family}")
            return {
                "ok": True,
                "family": family,
                "file": stored.name,
                "fonts": self._font_list(),
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": f"字体安装失败：{exc}"}

    def delete_font(self, family: str = "") -> dict:
        """删除用户上传的字体（系统字体不动）；删的是当前字体时回落到默认。"""
        family = str(family or "").strip()
        if not family:
            return {"ok": False, "message": "先选中要删除的字体"}

        targets = [item for item in self._user_fonts() if item["value"] == family]
        if not targets:
            return {"ok": False, "message": "这是系统字体，不能删除", "fonts": self._font_list()}

        removed = 0
        for item in targets:
            path = self._font_dir() / item["file"]
            try:
                path.unlink()
                removed += 1
            except OSError as exc:
                return {"ok": False, "message": f"删除失败：{exc}", "fonts": self._font_list()}

        # 重新登记剩下的字体，避免进程里留着已删字体的句柄
        try:
            fonts.unregister_all()
            for item in self._font_list():
                if item.get("kind") == "user":
                    fonts.register_font_file(self._font_dir() / item["file"])
        except Exception:  # noqa: BLE001
            pass

        settings = read_settings(self.paths)
        if str(settings.get("fontFamily") or "") == family:
            settings["fontFamily"] = ""
            settings["fontFile"] = ""
            save_settings(self.paths, settings)
        self.logger.ok(f"已删除字体：{family}")
        return {"ok": True, "removed": removed, "family": family, "fonts": self._font_list()}

    # ------------------------------------------------------------------ 动作
    def login(self, no_submit: bool = False) -> dict:
        if self._busy:
            return {"ok": False, "message": "正在执行，请稍候"}
        settings = read_settings(self.paths)
        if not is_configured(self.paths, settings):
            return {"ok": False, "message": "还没配置账号或密码", "needSettings": True}
        password = secrets_win.load_password(self.paths.secret)
        if not password:
            return {"ok": False, "message": "密码解密失败，请重新输入密码", "needSettings": True}

        with self._lock:
            self._busy = True
        self._emit("busy", True)

        def worker() -> None:
            try:
                with uia.uia_thread_context():
                    result = login.run_autofill(
                        settings, password, self.logger,
                        no_submit=no_submit, no_close=not bool(settings.get("closeAfterLogin")),
                    )
            except Exception as exc:  # noqa: BLE001
                result = login.LoginResult(False, "程序执行异常", 1, f"{type(exc).__name__}: {exc}")
            try:
                save_last_result(self.paths, result, 1, int(settings.get("maxAttempts") or 1), source="gui")
            except Exception:  # noqa: BLE001
                pass
            with self._lock:
                self._busy = False
            self._emit("result", {
                "success": bool(result.success),
                "message": result.message,
                "detail": result.detail or "",
                "state": self._state(),
            })
            self._emit("busy", False)

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True, "started": True}

    def test_network(self, quiet: bool = False) -> dict:
        def worker() -> None:
            online = netprobe.is_online()
            if not quiet:
                self.logger.log("网络已连通（可以正常上网）。" if online else "尚未认证：204 探针没有通过。",
                                "OK" if online else "WARN")
            self._emit("test", {"online": online, "quiet": bool(quiet)})

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True, "queued": True}

    def open_portal(self) -> dict:
        settings = read_settings(self.paths)
        url = str(settings.get("url") or "")
        if not url:
            return {"ok": False, "message": "还没有认证页地址"}
        browser.open_url(url)
        self.logger.info("已用默认浏览器打开认证页。")
        return {"ok": True}

    def diagnose(self) -> dict:
        """异步跑诊断：立刻返回，分段进度 + 结果都走事件，界面不会一直卡在"生成中"。"""
        if self._diag_running:
            return {"ok": True, "queued": True, "running": True}
        self._diag_running = True
        self._emit("diagnose_start", None)

        def progress(text: str) -> None:
            self._emit("diagnose_progress", {"text": text})

        def worker() -> None:
            lines: list[tuple[str, str]] = []
            try:
                progress("读取环境与配置…")
                basics = diagnostics.build_report_base(self.paths) if hasattr(diagnostics, "build_report_base") else []
                progress("枚举浏览器窗口（可能需要几秒）…")
                with uia.uia_thread_context():
                    lines = diagnostics.build_report(self.paths)
                if not lines:
                    lines = basics
            except Exception as exc:  # noqa: BLE001
                detail = f"{type(exc).__name__}: {exc}"
                try:
                    partial = diagnostics.build_report(self.paths, skip_ui=True)  # type: ignore[call-arg]
                except Exception:  # noqa: BLE001
                    partial = []
                lines = (partial or []) + [("err", f"界面部分诊断失败：{detail}")]
            finally:
                self._diag_running = False
            if not lines:
                lines = [("err", "没有拿到任何诊断内容，请把 logs 目录一起发出来。")]
            try:
                self.logger.ok("诊断完成，报告已显示在「诊断」页。")
            except Exception:  # noqa: BLE001
                pass
            self._emit("diagnose", {"lines": [{"level": lv, "text": tx} for lv, tx in lines]})

        def watchdog() -> None:
            for waited, note in ((6, "仍在枚举窗口…"), (12, "窗口太多，正在整理…"), (25, "快好了…")):
                time.sleep(waited)
                if not self._diag_running:
                    return
                progress(note)
            if self._diag_running:
                self._diag_running = False
                self._emit("diagnose", {"lines": [
                    {"level": "warn", "text": "诊断超时（30 秒），界面枚举可能被系统挡住。"},
                    {"level": "text", "text": r"可以点「打开日志目录」把 logs\diagnose.txt 发出来。"},
                ]})

        threading.Thread(target=worker, daemon=True).start()
        threading.Thread(target=watchdog, daemon=True).start()
        return {"ok": True, "queued": True}

    def logs(self) -> dict:
        return {"ok": True, "lines": self._read_log_lines(), "path": str(self.paths.today_log())}

    def clear_logs(self) -> dict:
        path = self.paths.today_log()
        try:
            path.write_text("", encoding="utf-8")
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "message": str(exc)}

    def open_folder(self, kind: str) -> dict:
        mapping = {
            "program": self.paths.root,
            "data": self.paths.data_dir,
            "logs": self.paths.log_dir,
            "fonts": self.paths.data_dir / "fonts",
        }
        target = mapping.get(kind, self.paths.root)
        try:
            os.startfile(str(target))  # noqa: S606 - 打开资源管理器
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc)}

    # -- 开机自启：计划任务 → 启动文件夹快捷方式 ------------------------------
    def _startup_link(self) -> Path | None:
        appdata = os.environ.get("APPDATA")
        if not appdata:
            return None
        return Path(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup",
                    "AutoPortal 开机自启.lnk")

    def _startup_link_exists(self) -> bool:
        link = self._startup_link()
        try:
            return bool(link and link.is_file())
        except OSError:
            return False

    def _make_startup_link(self) -> bool:
        link = self._startup_link()
        if link is None:
            return False
        exe = self._exe()
        script = (
            "$ErrorActionPreference='Stop';"
            "$w=New-Object -ComObject WScript.Shell;"
            f"$s=$w.CreateShortcut('{link}');"
            f"$s.TargetPath='{exe}';"
            "$s.Arguments='--run --quiet';"
            f"$s.WorkingDirectory='{self.paths.root}';"
            f"$s.IconLocation='{exe}';"
            "$s.Description='AutoPortal 校园网自动认证';"
            "$s.Save()"
        )
        try:
            subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                            "-WindowStyle", "Hidden", "-Command", script],
                           capture_output=True, timeout=40, check=False)
        except Exception:  # noqa: BLE001
            pass
        return self._startup_link_exists()

    def _remove_startup_link(self) -> bool:
        link = self._startup_link()
        if link is None:
            return False
        try:
            if link.is_file():
                link.unlink()
                return True
        except OSError:
            pass
        return False

    def _task_status(self) -> dict:
        installed = False
        kind = "none"
        summary = "未注册"
        try:
            if self._startup_link_exists():
                installed, kind, summary = True, "startup", "已开（启动项）"
            else:
                state = tasks.task_installed(TASK_NAME)
                if state:
                    installed, kind, summary = True, "task", "已开（任务）"
                else:
                    summary = tasks.task_summary(TASK_NAME) or "未注册"
        except Exception:  # noqa: BLE001
            pass
        return {"installed": installed, "kind": kind, "summary": summary}

    def _write_autostart_flag(self, value: bool) -> None:
        """把 settings.autoStart 和真实状态对齐，避免"开关是开的、其实没装"。"""
        try:
            settings = read_settings(self.paths)
            if bool(settings.get("autoStart")) != bool(value):
                settings["autoStart"] = bool(value)
                save_settings(self.paths, settings)
        except Exception:  # noqa: BLE001
            pass

    def install_task(self) -> dict:
        settings = read_settings(self.paths)
        delay = int(settings.get("delaySeconds") or 20)
        ok = False
        try:
            ok = bool(tasks.install_task(TASK_NAME, delay, self.logger))
        except Exception as exc:  # noqa: BLE001
            self.logger.warning(f"计划任务注册失败：{exc}")
        # 这台机器上计划任务被策略禁止，退回到启动文件夹（不需要任何权限）
        if not ok and not self._task_status()["installed"] and self._make_startup_link():
            self.logger.ok("计划任务被系统拒绝，已改用「启动文件夹」开机启动项。")
            ok = True
        status = self._task_status()
        ok = bool(ok or status["installed"])
        self._write_autostart_flag(ok)
        if not ok:
            self.logger.warning("开机自启没能装成功：计划任务被拒，启动文件夹也写不进去。")
        return {"ok": ok, "task": status}

    def remove_task(self) -> dict:
        removed_task = False
        try:
            removed_task = bool(tasks.remove_task(TASK_NAME, self.logger))
        except Exception:  # noqa: BLE001
            pass
        removed_link = self._remove_startup_link()
        status = self._task_status()
        if status["installed"]:
            self.logger.warning(f"开机自启还有残留：{status['summary']}")
        elif removed_task or removed_link:
            self.logger.ok("已关闭开机自启。")
        else:
            self.logger.info("开机自启本来就没有注册，无需关闭。")
        self._write_autostart_flag(False)
        return {"ok": True, "task": status}

    def ensure_autostart(self) -> dict:
        """启动自检：配置说开着但系统里没有，就自动补装一次；反之清掉残留。"""
        status = self._task_status()
        try:
            wanted = bool(read_settings(self.paths).get("autoStart"))
        except Exception:  # noqa: BLE001
            wanted = False

        if wanted and not status["installed"]:
            self.logger.warning("设置里开机自启是开的，但系统里找不到——正在自动补装…")
            result = self.install_task()
            return {"ok": result["ok"], "task": result["task"], "repaired": True}
        if not wanted and status["installed"]:
            self.logger.info("设置里开机自启是关的，正在清理残留自启项…")
            self.remove_task()
            return {"ok": True, "task": self._task_status(), "cleaned": True}
        self._write_autostart_flag(status["installed"])
        return {"ok": True, "task": status}

    def uninstall(self) -> dict:
        """关任务 + 删数据/日志，然后删整个程序目录。"""
        try:
            tasks.remove_task(TASK_NAME, self.logger)
        except Exception:  # noqa: BLE001
            pass
        try:
            uninstall.purge(self.paths, self.logger, remove_folder=True, task_name=TASK_NAME)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc)}

    def js_report(self, payload: dict) -> dict:
        r"""前端把当前页面/错误情况回传，方便调试（写到 logs\js-report.json）。"""
        try:
            target = self.paths.log_dir / "js-report.json"
            target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": str(exc)}

    def quit(self) -> dict:
        threading.Timer(0.2, lambda: self.window.destroy() if self.window else None).start()
        return {"ok": True}

    # ------------------------------------------------------------------ 工具
    def _exe(self) -> Path:
        return Path(sys.executable).resolve() if getattr(sys, "frozen", False) else self.paths.root / "AutoPortalReact.exe"


class ApiProxy:
    """只把 bridge 包一层很薄的代理交给 pywebview。

    pywebview 会遍历对象成员来生成 window.pywebview.api；Bridge 里带着窗口引用、
    线程队列这类成员时，遍历会静默失败（前端看到 api 是空对象）。用一个只有一两个
    方法的代理最稳，具体调用走 call(name, args) 分发。
    """

    def __init__(self, bridge: Bridge) -> None:
        object.__setattr__(self, "_bridge", bridge)

    # -- 给 pywebview 用的入口 -------------------------------------------------
    def call(self, method: str, args: list | None = None) -> Any:
        args = args or []
        target = getattr(self._bridge, str(method), None)
        if target is None or str(method).startswith("_"):
            return {"ok": False, "message": f"没有这个方法：{method}"}
        try:
            return target(*args)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": f"{type(exc).__name__}: {exc}"}

    def poll(self) -> list:
        try:
            return self._bridge.poll_events()
        except Exception:  # noqa: BLE001
            return []

    def ping(self) -> dict:
        return {"ok": True}


def make_paths() -> JsPaths:
    paths = JsPaths(app_root())
    paths.ensure_dirs()
    _seed_from_python_version(paths)
    return paths


def _seed_from_python_version(paths: JsPaths) -> None:
    """第一次运行时，从已安装的纯 Python 版复制配置和密码，省得重填。"""
    if paths.settings.exists():
        return
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "AutoPortal",
        Path.home() / "Desktop" / "自动连接宽带" / "AutoPortalPy",
    ]
    for root in candidates:
        source_settings = root / "data" / "settings.json"
        if not source_settings.is_file():
            continue
        try:
            shutil.copy2(source_settings, paths.settings)
            source_secret = root / "data" / "secret.dat"
            if source_secret.is_file():
                shutil.copy2(source_secret, paths.secret)
        except OSError:
            continue
        break


def create_logger(paths: JsPaths) -> Logger:
    logger = Logger(paths)
    logger.clear_old_logs(7)
    return logger
