"""UI Automation 驱动浏览器：找认证页窗口、填账号密码、点提交、关页面。

设计要点：
  * 顶层窗口用 Win32 EnumWindows 枚举，再用 `ControlFromHandle` 建 UIA 控件对象
    —— 桌面根节点的 UIA 子树在某些环境下是空的，直接走 RootElement 会找不到窗口；
  * 控件树用"显式遍历 + 上限"，避免超深 DOM 卡死；
  * ValuePattern 写值失败时退回"聚焦 → 全选 → 剪贴板粘贴"，中文/特殊符号都安全；
  * 关页面/关浏览器沿用原策略：auto / always / never。
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import re
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from . import proc

try:  # 允许在没有装 uiautomation 的机器上导入本模块（界面仍能用，只是不能自动填表）
    import uiautomation as auto  # type: ignore

    UIA_AVAILABLE = True
    _UIA_ERROR = ""
except Exception as exc:  # pragma: no cover - 依赖缺失时才会走到
    auto = None  # type: ignore
    UIA_AVAILABLE = False
    _UIA_ERROR = str(exc)

if UIA_AVAILABLE:  # 别让它往程序目录里丢 @AutomationLog.txt
    try:
        auto.Logger.SetLogFile("")
    except Exception:
        pass


BROWSER_CLASS_RE = re.compile(r"Chrome_WidgetWin_1|MozillaWindowClass|IEFrame|MozillaWindow", re.IGNORECASE)
SKIP_CLASS_RE = re.compile(
    r"CabinetWClass|ConsoleWindowClass|Progman|Shell_TrayWnd|TaskListThumbnailWnd", re.IGNORECASE
)
NOISE_EDIT_RE = re.compile(r"地址|搜索|search|Address", re.IGNORECASE)
USER_LABEL_RE = re.compile(r"账号|帐号|用户名|学号|卡号|user|account|login|uid", re.IGNORECASE)
PASS_LABEL_RE = re.compile(r"密码|pass(word|wd)?", re.IGNORECASE)
SKIP_BUTTON_RE = re.compile(r"忘记|找回|注册|广告|下载")
LOGIN_BUTTON_RE = re.compile(r"^\s*(登录|登陆|连接|上线|进入|上网|Login|Sign\s?in)\s*$|登录|登陆|Login", re.IGNORECASE)
PORTAL_URL_RE = re.compile(r"a79\.htm|/eportal/|srun_portal", re.IGNORECASE)
PORTAL_TITLE_RE = re.compile(r"上网登录|认证页|登录页")
SUCCESS_TITLE_RE = re.compile(r"成功|在线|已登录")

MAX_DEPTH = 48
MAX_NODES = 6000

_user32 = ctypes.WinDLL("user32", use_last_error=True)


class UiaNotAvailable(RuntimeError):
    pass


def ensure_available() -> None:
    if not UIA_AVAILABLE:
        raise UiaNotAvailable(
            "缺少 uiautomation 组件，无法自动填表。" + (f"（{_UIA_ERROR}）" if _UIA_ERROR else "")
        )


@contextmanager
def uia_thread_context():
    """在工作线程里用 UIA：必须先给该线程初始化 COM（uiautomation 自带上下文管理器）。"""
    initializer = getattr(auto, "UIAutomationInitializerInThread", None) if UIA_AVAILABLE else None
    if initializer is None:
        yield
        return
    with initializer(debug=False):
        yield


# ------------------------------------------------------------------ 窗口枚举
@dataclass
class WinObj:
    """一个顶层窗口：Win32 句柄 + 缓存下来的 UIA 控件对象。"""

    hwnd: int
    class_name: str
    title: str
    pid: int
    _control: Any = None

    @property
    def control(self) -> Any:
        ensure_available()
        if self._control is None:
            try:
                self._control = auto.ControlFromHandle(self.hwnd)
            except Exception:
                self._control = None
        return self._control

    @property
    def is_browser(self) -> bool:
        return bool(BROWSER_CLASS_RE.search(self.class_name))

    def __str__(self) -> str:  # pragma: no cover - 调试用
        return f"WinObj(hwnd={self.hwnd}, class={self.class_name!r}, title={self.title[:40]!r})"


def enumerate_windows(min_title: bool = True) -> list[WinObj]:
    """用 EnumWindows 列出可见顶层窗口（比 UIA 根节点枚举稳）。"""
    found: list[WinObj] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def callback(hwnd, lparam):  # noqa: ARG001
        try:
            if not _user32.IsWindowVisible(hwnd):
                return True
            length = _user32.GetWindowTextLengthW(hwnd)
            if min_title and length <= 0:
                return True
            title_buf = ctypes.create_unicode_buffer(max(length, 1) + 1)
            _user32.GetWindowTextW(hwnd, title_buf, max(length, 1) + 1)
            class_buf = ctypes.create_unicode_buffer(256)
            _user32.GetClassNameW(hwnd, class_buf, 256)
            pid = wt.DWORD()
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.append(
                WinObj(
                    hwnd=int(hwnd),
                    class_name=class_buf.value,
                    title=title_buf.value,
                    pid=int(pid.value),
                )
            )
        except Exception:
            pass
        return True

    try:
        _user32.EnumWindows(callback, 0)
    except Exception:
        return found
    return found


def top_windows() -> list[WinObj]:
    return enumerate_windows()


def control_of(win: WinObj | Any) -> Any:
    return win.control if isinstance(win, WinObj) else win


# ------------------------------------------------------------------ 控件属性
def _attr(control: Any, name: str, default: Any = "") -> Any:
    try:
        value = getattr(control, name)
    except Exception:
        return default
    return default if value is None else value


def _text(control: Any, name: str) -> str:
    if control is None:
        return ""
    value = _attr(control, name, "")
    try:
        return "" if value is None else str(value)
    except Exception:
        return ""


def control_type(control: Any) -> str:
    return _text(control, "ControlTypeName")


def is_password(control: Any) -> bool:
    try:
        return bool(_attr(control, "IsPassword", False))
    except Exception:
        return False


def rect_of(control: Any) -> tuple[int, int, int, int] | None:
    rect = _attr(control, "BoundingRectangle", None)
    if rect is None:
        return None
    try:
        return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
    except Exception:
        try:
            return (int(rect[0]), int(rect[1]), int(rect[2]), int(rect[3]))
        except Exception:
            return None


def get_pattern(control: Any, pattern_name: str) -> Any | None:
    if control is None:
        return None
    try:
        pattern_id = getattr(auto.PatternId, pattern_name)
    except Exception:
        return None
    try:
        return control.GetPattern(pattern_id)
    except Exception:
        return None


def iter_descendants(root: Any, max_depth: int = MAX_DEPTH, limit: int = MAX_NODES):
    """广度优先遍历控件树（带深度/数量上限）。

    用 deque：原来是 `queue.pop(0)`，在 list 上是 O(n) 的搬移，
    控件树一大（几千节点）光排队就是平方级开销。
    """
    if root is None:
        return
    queue: deque[tuple[Any, int]] = deque([(root, 0)])
    seen = 0
    while queue:
        node, depth = queue.popleft()
        yield node
        seen += 1
        if seen >= limit or depth >= max_depth:
            continue
        try:
            children = node.GetChildren() or []
        except Exception:
            children = []
        for child in children:
            queue.append((child, depth + 1))


def collect_types(
    root: Any,
    type_names: tuple[str, ...] | list[str] | set[str],
    max_depth: int = MAX_DEPTH,
    limit: int = MAX_NODES,
) -> dict[str, list[Any]]:
    """一次遍历同时收集多种控件类型，返回 {类型名: [控件…]}（广度优先顺序）。

    UIA 每读一个属性都是一次跨进程调用，`find_by_type` 每要一种类型就要走一遍
    整棵控件树。找一次表单要 Edit + Button + Hyperlink 三类，原来等于把同一棵树
    走三遍；合并成一遍就省掉三分之二往返。
    """
    buckets: dict[str, list[Any]] = {name: [] for name in type_names}
    if root is None:
        return buckets
    for node in iter_descendants(root, max_depth=max_depth, limit=limit):
        bucket = buckets.get(control_type(node))
        if bucket is not None:
            bucket.append(node)
    return buckets


def find_by_type(root: Any, type_name: str, limit: int = MAX_NODES) -> list[Any]:
    if root is None:
        return []
    found: list[Any] = []
    for node in iter_descendants(root, limit=limit):
        try:
            if control_type(node) == type_name:
                found.append(node)
        except Exception:
            continue
    return found


def find_first_by_type(root: Any, type_name: str, limit: int = MAX_NODES, max_depth: int = MAX_DEPTH) -> Any | None:
    """广度优先找第一个指定类型的控件，命中立刻停。

    `find_by_type(...)[0]` 会把整个上限范围内的节点都枚举完才返回第一个，
    找 DocumentControl 这种"一定在浅层"的容器时纯属浪费。
    """
    if root is None:
        return None
    for node in iter_descendants(root, max_depth=max_depth, limit=limit):
        if control_type(node) == type_name:
            return node
    return None


# ------------------------------------------------------------------ 认证页识别
ADDRESS_IDS = ("addressEditBox", "omnibox")


def window_url(win: WinObj | Any, allow_keyboard: bool = False) -> str:
    """读 Chromium 系浏览器地址栏；UIA 读不到时可选退回 Ctrl+L / Ctrl+C。

    读不到就返回空串（缺 uiautomation、控件已销毁都算），不往外抛：
    调用方都是"用它来判断/展示"，拿不到地址不该让整个扫描流程崩掉。
    """
    try:
        control = control_of(win)
    except Exception:
        control = None
    if control is None:
        return ""
    # 两个 AutomationId 一次遍历都收下来（原来是每个 id 各走一遍控件树），
    # 再按 addressEditBox 优先的顺序取，语义与原来一致。
    found: dict[str, Any] = {}
    try:
        for node in iter_descendants(control, max_depth=12, limit=1200):
            automation_id = _text(node, "AutomationId")
            if automation_id in ADDRESS_IDS and automation_id not in found:
                found[automation_id] = node
                if len(found) == len(ADDRESS_IDS):
                    break
    except Exception:
        found = {}
    for automation_id in ADDRESS_IDS:
        node = found.get(automation_id)
        if node is None:
            continue
        pattern = get_pattern(node, "ValuePattern")
        if pattern is not None:
            try:
                return str(pattern.Value or "")
            except Exception:
                continue
    if allow_keyboard and isinstance(win, WinObj):
        return _url_via_keyboard(win)
    return ""


# --------------------------------------------------------------- 地址栏缓存
# 扫描认证页时，每轮都要给每个浏览器窗口读一次地址栏 = 走一遍该窗口的控件树。
# 等待窗口的循环 0.8 秒一轮、最长 60 秒，几十轮下来是几千次跨进程调用。
# 标题没变就说明还在同一个页面，短时间内的地址栏结果可以复用。
_URL_CACHE: dict[tuple[int, str], tuple[float, str]] = {}
_URL_CACHE_TTL = 2.0
_URL_CACHE_MAX = 200


def clear_url_cache() -> None:
    _URL_CACHE.clear()


def cached_window_url(win: WinObj | Any) -> str:
    """读地址栏，但同一个 (hwnd, 标题) 在 2 秒内只真读一次。"""
    if not isinstance(win, WinObj):
        return window_url(win)
    key = (win.hwnd, win.title)
    now = time.monotonic()
    hit = _URL_CACHE.get(key)
    if hit is not None and now - hit[0] < _URL_CACHE_TTL:
        return hit[1]
    if len(_URL_CACHE) > _URL_CACHE_MAX:
        _URL_CACHE.clear()
    url = window_url(win)
    _URL_CACHE[key] = (now, url)
    return url


def _url_via_keyboard(win: WinObj) -> str:
    """兜底：Ctrl+L 选中地址栏 → Ctrl+C → 读剪贴板。"""
    try:
        focus_window(win)
        time.sleep(0.2)
        proc.hotkey(proc.VK_CONTROL, 0x4C)  # Ctrl+L
        time.sleep(0.2)
        proc._key(proc.VK_CONTROL)  # noqa: SLF001 - 同包内部工具
        proc.press(0x43)  # Ctrl+C
        proc._key(proc.VK_CONTROL, up=True)  # noqa: SLF001
        time.sleep(0.2)
        text = auto.GetClipboardText() if UIA_AVAILABLE else ""
        return str(text or "").strip()
    except Exception:
        return ""


def _portal_verdict(win: WinObj | Any, settings: dict) -> tuple[bool, int]:
    """一次算完"是不是认证页"和"有多像"，地址栏最多读一次。

    原来 is_portal_window() 判完，portal_score() 又把同一个地址栏读一遍；
    现在合并成一次判定，非浏览器窗口连控件树都不用碰。
    """
    if win is None:
        return False, 0
    if isinstance(win, WinObj):
        if SKIP_CLASS_RE.search(win.class_name):
            return False, 0
        if win.pid == os.getpid():
            return False, 0
        if not win.is_browser:
            return False, 0
        title = window_title(win)
    else:  # 直接传控件
        class_name = _text(win, "ClassName")
        if SKIP_CLASS_RE.search(class_name):
            return False, 0
        if not BROWSER_CLASS_RE.search(class_name):
            return False, 0
        title = _text(win, "Name")

    page_title = str(settings.get("pageTitle") or "")
    host = str(settings.get("portalHost") or "").lower()

    # 加分公式与原 portal_score 完全一致：标题关键字 100、地址栏主机 50、
    # 地址栏页面特征 20、通用标题特征 10。差别只在于地址栏走缓存读一次，
    # 而不是像原来那样由 is_portal_window 和 portal_score 各读一遍。
    score = 0
    if page_title and page_title in title:
        score += 100
    if PORTAL_TITLE_RE.search(title):
        score += 10

    low = cached_window_url(win).lower()
    if low:
        if host and host in low:
            score += 50
        if PORTAL_URL_RE.search(low):
            score += 20

    matched = score >= 10  # 标题命中、页面特征命中、或地址栏命中任一条都算
    return matched, score


def is_portal_window(win: WinObj | Any, settings: dict) -> bool:
    matched, _score = _portal_verdict(win, settings)
    return matched


def portal_score(win: WinObj, settings: dict) -> int:
    """给候选窗口打分：标题关键字命中 > 地址栏主机命中 > 通用特征。

    这样即使同时开着好几个像认证页的窗口，也会优先选配置里那个。
    """
    _matched, score = _portal_verdict(win, settings)
    return score


def find_portal_window(settings: dict) -> WinObj | None:
    """找认证页窗口：多个都像认证页时，按 portal_score 选最像的那个。"""
    best: WinObj | None = None
    best_score = -1
    for win in top_windows():
        try:
            matched, score = _portal_verdict(win, settings)
            if not matched:
                continue
            if score > best_score:
                best, best_score = win, score
        except Exception:
            continue
    return best


def wait_portal_window(settings: dict, timeout: float = 60.0, poll: float = 0.8) -> WinObj | None:
    deadline = time.monotonic() + max(float(timeout), 0)
    while time.monotonic() < deadline:
        win = find_portal_window(settings)
        if win is not None:
            return win
        time.sleep(poll)
    return find_portal_window(settings)


def window_alive(win: WinObj | Any) -> bool:
    if win is None:
        return False
    if isinstance(win, WinObj):
        try:
            return bool(_user32.IsWindow(win.hwnd))
        except Exception:
            return False
    try:
        _ = win.Name
        return True
    except Exception:
        return False


def window_title(win: WinObj | Any) -> str:
    if isinstance(win, WinObj):
        try:
            length = _user32.GetWindowTextLengthW(win.hwnd)
            buf = ctypes.create_unicode_buffer(max(length, 1) + 1)
            _user32.GetWindowTextW(win.hwnd, buf, max(length, 1) + 1)
            if buf.value:
                return buf.value
        except Exception:
            pass
        return win.title
    return _text(win, "Name")


def wait_window_gone(win: WinObj | Any, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + max(float(timeout), 0)
    while time.monotonic() < deadline:
        if not window_alive(win):
            return True
        time.sleep(0.3)
    return not window_alive(win)


def wait_portal_page_gone(win: WinObj | Any, settings: dict, timeout: float = 6.0) -> bool:
    deadline = time.monotonic() + max(float(timeout), 0)
    while time.monotonic() < deadline:
        if not window_alive(win):
            return True
        if not is_portal_window(win, settings):
            return True
        time.sleep(0.3)
    return False


def focus_window(win: WinObj | Any) -> None:
    if win is None:
        return
    control = control_of(win)
    try:
        if control is not None:
            control.SetFocus()
    except Exception:
        pass
    try:
        if isinstance(win, WinObj):
            proc.focus_hwnd(win.hwnd)
        else:
            hwnd = int(_attr(win, "NativeWindowHandle", 0) or 0)
            if hwnd:
                proc.focus_hwnd(hwnd)
    except Exception:
        pass
    time.sleep(0.3)


def page_root(win: WinObj | Any) -> Any:
    control = control_of(win)
    document = find_first_by_type(control, "DocumentControl", limit=800)
    return document if document is not None else control


# ------------------------------------------------------------------ 表单定位
@dataclass
class CredentialFields:
    username: Any = None
    password: Any = None
    submit: Any = None
    edit_count: int = 0


def _strip_noise(edits: list[Any]) -> list[Any]:
    kept = []
    for edit in edits:
        automation_id = _text(edit, "AutomationId")
        name = _text(edit, "Name")
        if automation_id == "addressEditBox":
            continue
        if name and NOISE_EDIT_RE.search(name):
            continue
        kept.append(edit)
    return kept


def _fields_in_root(root: Any) -> CredentialFields | None:
    if root is None:
        return None
    try:
        # 一遍遍历同时拿输入框 / 按钮 / 链接（原来是三次独立遍历，等于把树走三遍）
        buckets = collect_types(root, ("EditControl", "ButtonControl", "HyperlinkControl"), limit=6000)
        edits = _strip_noise(buckets["EditControl"])
        if not edits:
            return None

        password_edit = next((edit for edit in edits if is_password(edit)), None)
        if password_edit is None:
            for edit in edits:
                if PASS_LABEL_RE.search(f"{_text(edit, 'Name')} {_text(edit, 'AutomationId')}"):
                    password_edit = edit
                    break
        if password_edit is None:
            return None

        username_edit = None
        for edit in edits:
            if is_password(edit):
                continue
            label = " ".join(
                (_text(edit, "Name"), _text(edit, "AutomationId"), _text(edit, "HelpText"))
            )
            if USER_LABEL_RE.search(label):
                username_edit = edit
                break
        if username_edit is None:  # 退回：密码框前面最近的文本框
            # 先按对象身份找，找不到再比对一次 RuntimeId（原来是每个 edit 都比一次，
            # GetRuntimeId 是跨进程调用，几十个输入框就是几十次往返）
            password_index = next((i for i, edit in enumerate(edits) if edit is password_edit), None)
            if password_index is None:
                password_runtime_id = _runtime_id(password_edit)
                if password_runtime_id is not None:
                    password_index = next(
                        (i for i, edit in enumerate(edits) if _runtime_id(edit) == password_runtime_id),
                        None,
                    )
            if password_index is not None:
                for back in range(password_index - 1, -1, -1):
                    if not is_password(edits[back]):
                        username_edit = edits[back]
                        break
        if username_edit is None:
            username_edit = next((edit for edit in edits if not is_password(edit)), None)

        candidates = buckets["ButtonControl"] + buckets["HyperlinkControl"]
        submit = None
        best_score = 99
        for candidate in candidates:
            name = _text(candidate, "Name")
            if not name or SKIP_BUTTON_RE.search(name):
                continue
            score = _submit_score(name)
            if score < best_score:
                best_score = score
                submit = candidate
            if best_score == 0:
                break

        return CredentialFields(
            username=username_edit,
            password=password_edit,
            submit=submit,
            edit_count=len(edits),
        )
    except Exception:
        return None


def _runtime_id(control: Any) -> tuple | None:
    try:
        return tuple(control.GetRuntimeId())
    except Exception:
        return None


def _same(a: Any, b: Any) -> bool:
    if a is b:
        return True
    left, right = _runtime_id(a), _runtime_id(b)
    return left is not None and left == right


EXACT_SUBMIT_RE = re.compile(r"^(登\s*录|登\s*陆|登入|连接|上线|上网|Login|Sign\s?in|Log\s?in)$", re.IGNORECASE)


def _submit_score(name: str) -> int:
    """0 = 就是登录按钮；1 = 名字里含"登录"；99 = 不像。

    优先精确匹配，避免把浏览器自带的"登录以同步数据"这类按钮当成交登录按钮。
    """
    text = name.strip()
    if not text:
        return 99
    if EXACT_SUBMIT_RE.match(text):
        return 0
    if LOGIN_BUTTON_RE.search(text):
        return 1 if len(text) <= 8 else 2
    return 99


def credential_fields(win: WinObj | Any) -> CredentialFields | None:
    if win is None:
        return None
    control = control_of(win)
    seen: set[str] = set()
    for root in (page_root(win), control):
        if root is None:
            continue
        try:
            key = ",".join(str(part) for part in root.GetRuntimeId())
        except Exception:
            key = str(id(root))
        if key in seen:
            continue
        seen.add(key)
        fields = _fields_in_root(root)
        if fields is not None:
            return fields
    return None


def wait_credential_fields(win: WinObj | Any, timeout: float = 25.0, poll: float = 0.7) -> CredentialFields | None:
    deadline = time.monotonic() + max(float(timeout), 0)
    while time.monotonic() < deadline:
        fields = credential_fields(win)
        if fields is not None:
            return fields
        time.sleep(poll)
    return credential_fields(win)


def page_control_summary(win: WinObj | Any) -> str:
    """报错现场快照：几个输入框、几个按钮、按钮都叫什么。"""
    try:
        root = page_root(win)
        buckets = collect_types(root, ("EditControl", "ButtonControl", "HyperlinkControl"), limit=4000)
        edits = _strip_noise(buckets["EditControl"])
        buttons = buckets["ButtonControl"] + buckets["HyperlinkControl"]
        names = [name for name in (_text(b, "Name") for b in buttons) if name]
        if not names:
            name_text = "无"
        elif len(names) > 3:
            name_text = " / ".join(names[:3]) + " …"
        else:
            name_text = " / ".join(names)
        password_count = sum(1 for edit in edits if is_password(edit))
        return f"输入框 {len(edits)} 个（其中密码框 {password_count} 个）；按钮/链接：{name_text}"
    except Exception:
        return "无法读取页面控件"


# --------------------------------------------------------------- 写入与提交
def focus_element(element: Any) -> None:
    try:
        element.SetFocus()
    except Exception:
        pass
    try:
        top = element.GetTopLevelControl()
        hwnd = int(_attr(top, "NativeWindowHandle", 0) or 0)
        if hwnd:
            proc.focus_hwnd(hwnd)
    except Exception:
        pass


def set_element_text(element: Any, text: str, verify: str = "none") -> bool:
    """先试 ValuePattern（最稳）；写不进去就聚焦后用剪贴板粘贴。"""
    if element is None:
        return False

    pattern = get_pattern(element, "ValuePattern")
    if pattern is not None:
        try:
            pattern.SetValue(text)
            time.sleep(0.15)
            if verify == "none":
                return True
            try:
                now = str(pattern.Value or "")
            except Exception:
                now = ""
            if (verify == "exact" and now == text) or (verify == "nonempty" and now):
                return True
        except Exception:
            pass

    try:
        focus_element(element)
        time.sleep(0.15)
        proc.ctrl_a()
        proc.press(proc.VK_DELETE)
        if not proc.paste_text(text):
            raise RuntimeError("剪贴板粘贴失败")
        time.sleep(0.15)
        return True
    except Exception:
        return False


def invoke_element(element: Any) -> bool:
    if element is None:
        return False
    pattern = get_pattern(element, "InvokePattern")
    if pattern is not None:
        try:
            pattern.Invoke()
            time.sleep(0.2)
            return True
        except Exception:
            pass
    try:
        legacy = element.GetLegacyIAccessiblePattern()
        if legacy is not None:
            legacy.DoDefaultAction()
            time.sleep(0.2)
            return True
    except Exception:
        pass
    try:
        focus_element(element)
        proc.enter()
        time.sleep(0.15)
        return True
    except Exception:
        return False


def submit_login(fields: CredentialFields) -> bool:
    if fields is None:
        return False
    if fields.submit is not None and invoke_element(fields.submit):
        return True
    if fields.password is not None:
        try:
            focus_element(fields.password)
            time.sleep(0.15)
            proc.enter()
            return True
        except Exception:
            pass
    return False


# --------------------------------------------------------------- 关闭清理
def portal_tab_count(win: WinObj | Any) -> int:
    """只数窗口顶部区域的 TabItem，避免把网页内部的 Tab 控件算进来。"""
    control = control_of(win)
    if control is None:
        return 0
    try:
        items = find_by_type(control, "TabItemControl", limit=1200)
        if not items:
            return 0
        window_rect = rect_of(control)
        top_edge = window_rect[1] if window_rect else 0
        count = 0
        for item in items:
            item_rect = rect_of(item)
            if item_rect is None or (item_rect[1] - top_edge) < 110:
                count += 1
        return count
    except Exception:
        return 0


@dataclass
class CleanupResult:
    success: bool = True
    detail: str = ""
    closed_window: bool = False


def close_portal_after_login(
    win: WinObj | Any,
    settings: dict,
    logger,
    browser_was_running: bool = True,
    no_close: bool = False,
) -> CleanupResult:
    """登录成功后的清理：关认证页 → 按策略关浏览器。"""
    if no_close or not settings.get("closeAfterLogin"):
        return CleanupResult(True, "按配置不关闭", False)

    policy = str(settings.get("closeBrowserPolicy") or "auto").lower()
    if policy not in ("auto", "always", "never"):
        policy = "auto"

    if not window_alive(win):
        win = find_portal_window(settings)

    closed_window = False
    close_whole_window = False

    if win is None:
        logger.ok("认证页已经不在（浏览器可能已自行关闭）")
    else:
        tab_count = portal_tab_count(win)
        if policy == "always" or (policy == "auto" and (not browser_was_running or tab_count == 1)):
            close_whole_window = True

        logger.debug(
            "准备清理：策略={}，标签页数={}，浏览器此前是否已在运行={}，关闭整个窗口={}".format(
                policy, tab_count if tab_count else "未知", browser_was_running, close_whole_window
            )
        )

        focus_window(win)

        if close_whole_window:
            closed_by_pattern = False
            pattern = get_pattern(control_of(win), "WindowPattern")
            if pattern is not None:
                try:
                    pattern.Close()
                    closed_by_pattern = True
                except Exception as exc:
                    logger.debug(f"WindowPattern.Close 失败：{exc}，改用快捷键")
            if not closed_by_pattern:
                try:
                    if isinstance(win, WinObj):
                        proc.focus_hwnd(win.hwnd)
                    proc.alt_f4()
                except Exception:
                    pass

            wait_seconds = int(settings.get("closeWaitSeconds") or 8)
            if not wait_window_gone(win, wait_seconds):
                return CleanupResult(False, f"发出关闭指令后 {wait_seconds} 秒，认证页窗口仍然存在", False)
            closed_window = True
            logger.ok("认证页窗口已关闭")
        else:
            try:
                if isinstance(win, WinObj):
                    proc.focus_hwnd(win.hwnd)
                time.sleep(0.25)
                title_before = window_title(win)
                proc.ctrl_w()
            except Exception as exc:
                return CleanupResult(False, f"发送 Ctrl+W 失败：{exc}", False)

            gone = wait_portal_page_gone(win, settings, 6.0)
            if not gone:
                # 标题变了说明标签页确实被关掉/切换了，只是窗口还在
                gone = window_title(win) != title_before
            if not gone:
                return CleanupResult(False, "按 Ctrl+W 后认证页仍然显示", False)
            logger.ok("认证页标签已关闭（浏览器保持打开）")

    should_stop_browser = policy == "always" or (policy == "auto" and not browser_was_running)
    if should_stop_browser:
        deadline = time.monotonic() + 6
        pids = proc.pids_of("msedge.exe")
        while pids and time.monotonic() < deadline:
            time.sleep(0.5)
            pids = proc.pids_of("msedge.exe")
        if pids:
            logger.warning(f"Edge 仍在运行（{len(pids)} 个进程），正在结束…")
            proc.kill_pids(pids)
            time.sleep(1.0)
            pids = proc.pids_of("msedge.exe")
        if pids:
            return CleanupResult(False, f"尝试结束后仍有 {len(pids)} 个 Edge 进程在运行", closed_window)
        logger.ok("Edge 已关闭")

    return CleanupResult(True, "", closed_window)


# ------------------------------------------------------------------ 诊断辅助
def describe_windows(settings: dict) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index, win in enumerate(top_windows()):
        try:
            is_browser = win.is_browser
            matched = is_portal_window(win, settings)
            if not (is_browser or matched):
                continue
            rows.append(
                {
                    "index": index,
                    "class": win.class_name,
                    "title": win.title.replace("\r", " ").replace("\n", " "),
                    "url": window_url(win) if is_browser else "",
                    "portal": matched,
                    "window": win,
                }
            )
        except Exception:
            continue
    return rows


def describe_fields(win: WinObj | Any) -> dict[str, Any]:
    info: dict[str, Any] = {"found": False, "edits": []}
    fields = credential_fields(win)
    if fields is None:
        root = page_root(win)
        edits = _strip_noise(find_by_type(root, "EditControl", limit=2000))
        info["edits"] = [
            {
                "id": _text(edit, "AutomationId"),
                "name": _text(edit, "Name"),
                "password": is_password(edit),
            }
            for edit in edits
        ]
        return info
    info.update(
        {
            "found": True,
            "username_id": _text(fields.username, "AutomationId") if fields.username else "",
            "username_name": _text(fields.username, "Name") if fields.username else "",
            "password_id": _text(fields.password, "AutomationId"),
            "password_name": _text(fields.password, "Name"),
            "submit_name": _text(fields.submit, "Name") if fields.submit else "",
            "edit_count": fields.edit_count,
        }
    )
    return info


def title_of(win: WinObj | Any) -> str:
    return window_title(win)
