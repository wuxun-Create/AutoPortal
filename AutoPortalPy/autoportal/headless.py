"""独立无头浏览器（Chromium + DevTools 协议）方式认证。

和原来的做法区别：

* **独立**：用 `--user-data-dir` 指到程序自己的 data/headless-profile，
  完全不碰本机 Edge/Chrome 的配置、书签、登录态；退出时按进程树杀掉。
* **无头**：`--headless=new`，不弹窗口、不抢焦点，开机任务里跑也看不见。
* **不依赖 UIA**：无头没有窗口，UI Automation 找不到控件，所以改用 DevTools 协议
  直接在页面里填表提交；也就不用操心窗口标题、坐标、焦点这些。

依赖只有标准库：`urllib` 拿 `/json/version`，一个最小 WebSocket 客户端跑 `Runtime.evaluate`。

用法（一般不用直接调用，login 会按设置选路）：

    result = run(settings, password, paths, logger)
    if result is None:          # 环境里没有 Chromium 系浏览器，交给原来的方式
        ...
"""

from __future__ import annotations

import base64
import json
import os
import random
import socket
import struct
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from .logging_utils import Logger
from .login import EXIT_FAIL, EXIT_OK, LoginResult, _short_url

# Chromium 系浏览器的常见安装位置（Edge 基本每台 Win10/11 都有）
_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]

# 页面里跑的填表脚本：等控件出现 → 填账号密码 → （可选）点提交 → 看结果
_FILL_JS = r"""
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const cfg = __CFG__;

  // 有些门户把表单塞在同源 iframe 里，主文档看不到 —— 这里把所有能碰到的 document 都当搜索范围
  const roots = () => {
    const list = [document];
    const frames = document.querySelectorAll('iframe, frame');
    for (let i = 0; i < frames.length; i += 1) {
      try {
        if (frames[i].contentDocument) list.push(frames[i].contentDocument);
      } catch (e) {
        /* 跨域就算了 */
      }
    }
    return list;
  };
  const all = (selector) => {
    const out = [];
    roots().forEach((doc) => {
      try {
        Array.prototype.push.apply(out, Array.from(doc.querySelectorAll(selector)));
      } catch (e) {
        /* ignore */
      }
    });
    return out;
  };
  const visible = (el) => {
    if (!el || el.disabled || el.readOnly) return false;
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  };
  const pageText = () => (document.body ? document.body.innerText : '');
  // 成功标志有些门户写在正文里（"您已经成功登录"），有些只改标题或跳转页面，
  // 所以判定时把正文 + 标题 + URL 拼起来一起看。
  const SUCCESS_RE = /您已经成功登录|注销|已登录|上网成功|登录成功|连接成功|success/i;
  const FAIL_RE = /密码不正确|账号或密码|认证失败|登录失败|连接失败|invalid|error/i;
  const haystack = (text) => `${text} ${document.title} ${location.href}`;

  // 2) 等账号密码框（Dr.COM 是 DDDDD / upass，其它门户按 name/type 兜底）
  const findPassword = () => all('input[name="upass"], input[type="password"]').filter(visible)[0] || null;
  const findUsername = (pwd) => {
    const named = all('input[name="DDDDD"], input[name="user_account"], input[name*="user" i], input[name*="account" i], input[id*="user" i], input[id*="account" i]')
      .filter(visible)
      .filter((el) => el !== pwd)[0];
    if (named) return named;
    return all('input[type="text"], input[type="tel"], input[type="number"], input:not([type])')
      .filter(visible)
      .filter((el) => el !== pwd)[0] || null;
  };

  // 页面是异步渲染出来的（Dr.COM 门户整页靠 page.run() 生成）：
  // 这里一起等"密码框出现"或"已登录文案出现"，谁先到算谁。
  let pwd = null;
  let sawOnline = false;
  for (let i = 0; i < 120; i += 1) {
    pwd = findPassword();
    if (pwd) break;
    if (SUCCESS_RE.test(pageText())) {
      sawOnline = true;
      break;
    }
    await sleep(250);
  }
  if (!pwd) {
    if (sawOnline || SUCCESS_RE.test(pageText())) {
      return {ok: true, stage: 'already-online', title: document.title, url: location.href, text: pageText().slice(0, 200)};
    }
    return {ok: false, stage: 'no-fields', title: document.title, url: location.href, text: pageText().slice(0, 240)};
  }

  // 3) 赋值：走原生 setter + 派发事件，React/Vue 受控组件也认
  const setValue = (el, value) => {
    const desc = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value');
    if (desc && desc.set) desc.set.call(el, value);
    else el.value = value;
    el.dispatchEvent(new Event('input', {bubbles: true}));
    el.dispatchEvent(new Event('change', {bubbles: true}));
    el.dispatchEvent(new KeyboardEvent('keyup', {bubbles: true, key: 'a'}));
  };
  const user = findUsername(pwd);
  if (user) setValue(user, cfg.username);
  setValue(pwd, cfg.password);
  if (user) user.dispatchEvent(new Event('blur'));
  pwd.dispatchEvent(new Event('blur'));
  await sleep(200);

  if (!cfg.submit) {
    return {ok: true, stage: 'filled', title: document.title, url: location.href, text: ''};
  }

  // 4) 找提交控件：从最像的往下退，找不到就回车 → 调门户自己的登录函数 → 直接提交表单
  const norm = (el) => (el.innerText || el.value || el.getAttribute('aria-label') || '').replace(/\s+/g, '');
  const lookalike = () => {
    const selectors = [
      'input[name="0MKKey"]',
      'input[type="submit"]',
      'input[type="button"]',
      'input[type="image"]',
      'button',
      '[role="button"]',
      'a',
      '[onclick]',
      '[class*="login" i]',
      '[class*="submit" i]',
      '[class*="btn" i]',
    ];
    for (const selector of selectors) {
      const hit = all(selector)
        .filter(visible)
        .filter((el) => el !== user && el !== pwd)
        .filter((el) => {
          const label = norm(el);
          if (el.getAttribute('type') === 'submit' || el.name === '0MKKey') return true;
          return /连接|登录|登陆|认证|上网|login|signin|connect|submit/i.test(label);
        })[0];
      if (hit) return hit;
    }
    return null;
  };

  let button = null;
  for (let i = 0; i < 12; i += 1) {
    button = lookalike();
    if (button) break;
    await sleep(250);
  }

  const actions = [];
  if (button) {
    actions.push('click:' + button.tagName.toLowerCase() + (button.name ? ':' + button.name : ''));
    button.click();
  } else {
    pwd.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', keyCode: 13, which: 13, bubbles: true}));
    actions.push('enter');
    await sleep(250);

    for (const path of ['page.login', 'login', 'doLogin', 'submitLogin', 'page.submit']) {
      try {
        const fn = path.split('.').reduce((obj, key) => (obj ? obj[key] : null), window);
        if (typeof fn === 'function') {
          fn.call(window);
          actions.push('call:' + path);
          break;
        }
      } catch (e) {
        /* ignore */
      }
    }

    const form = pwd.form || document.forms.f1 || document.forms.PostForm || document.forms[0];
    if (form) {
      try {
        if (form.requestSubmit) form.requestSubmit();
        else form.submit();
        actions.push('submit-form:' + (form.name || '?'));
      } catch (e) {
        actions.push('submit-form-failed');
      }
    }
  }

  // 5) 等结果：成功看文案，也看 URL 里的成功标志（Dr.COM 是 Dr.COMWebLoginID_3.htm）
  let text = '';
  for (let i = 0; i < 40; i += 1) {
    await sleep(400);
    text = pageText();
    if (SUCCESS_RE.test(haystack(text)) || /Dr\.COMWebLoginID_3/i.test(location.href)) break;
    if (FAIL_RE.test(haystack(text))) break;
  }
  const ok = SUCCESS_RE.test(haystack(text)) || /Dr\.COMWebLoginID_3/i.test(location.href);

  // 失败时把附近的候选控件带回去，下次能直接看出按钮长什么样
  const dump = all('input, button, a, [onclick]')
    .filter(visible)
    .slice(0, 10)
    .map((el) => el.tagName.toLowerCase() + (el.getAttribute('type') ? '[' + el.getAttribute('type') + ']' : '') + (el.name ? '#name=' + el.name : '') + '「' + norm(el).slice(0, 10) + '」');

  return {
    ok: ok,
    stage: ok ? 'submitted' : button ? 'submitted-unknown' : 'no-submit',
    title: document.title,
    url: location.href,
    actions: actions,
    controls: dump,
    text: text.slice(0, 240),
  };
})()
"""


# ---------------------------------------------------------------- 浏览器查找
def find_browser() -> Path | None:
    for raw in _CANDIDATES:
        path = Path(raw)
        if path.is_file():
            return path
    # PATH 里找一遍（便携版 / 企业定制版）
    for name in ("msedge.exe", "chrome.exe"):
        for base in os.environ.get("PATH", "").split(os.pathsep):
            candidate = Path(base) / name
            if candidate.is_file():
                return candidate
    return None


def is_available() -> bool:
    return find_browser() is not None


# ---------------------------------------------------------------- 端口 / 进程
def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _http_json(port: int, path: str, timeout: float = 2.0):
    url = f"http://127.0.0.1:{port}{path}"
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "ignore") or "null")


def _wait_devtools(port: int, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            _http_json(port, "/json/version", timeout=1.0)
            return True
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
            time.sleep(0.25)
    return False


def _kill_tree(proc: subprocess.Popen) -> None:
    """整棵进程树杀掉（Chromium 会 fork 一堆子进程）。"""
    try:
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            check=False,
            capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        try:
            proc.kill()
        except OSError:
            pass


# ---------------------------------------------------------------- 最小 WebSocket 客户端
class _WS:
    """只够跑 CDP 的 WebSocket：握手 + 发文本帧 + 收文本帧（含分片）。"""

    def __init__(self, host: str, port: int, path: str, timeout: float = 90.0) -> None:
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(bytes(random.getrandbits(8) for _ in range(16))).decode()
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(handshake.encode())
        self._buf = b""
        head = self._read_until(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise OSError(f"WebSocket 握手失败：{head[:80]!r}")

    def _read_until(self, marker: bytes) -> bytes:
        while marker not in self._buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise OSError("连接被关闭")
            self._buf += chunk
        head, _, self._buf = self._buf.partition(marker)
        return head + marker

    def _recv_exact(self, size: int) -> bytes:
        while len(self._buf) < size:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise OSError("连接被关闭")
            self._buf += chunk
        data, self._buf = self._buf[:size], self._buf[size:]
        return data

    def send(self, text: str) -> None:
        payload = text.encode()
        header = bytearray([0x81])  # FIN + text
        mask_bit = 0x80
        length = len(payload)
        if length < 126:
            header.append(mask_bit | length)
        elif length < 65536:
            header.append(mask_bit | 126)
            header += struct.pack("!H", length)
        else:
            header.append(mask_bit | 127)
            header += struct.pack("!Q", length)
        mask = bytes(random.getrandbits(8) for _ in range(4))
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def recv(self) -> str:
        chunks: list[bytes] = []
        while True:
            b0, b1 = self._recv_exact(2)
            fin = b0 & 0x80
            opcode = b0 & 0x0F
            masked = b1 & 0x80
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if masked else b""
            data = self._recv_exact(length)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x9:  # ping
                self.sock.sendall(b"\x8a\x80" + bytes(4))
                continue
            if opcode == 0x8:  # close
                raise OSError("浏览器关闭了调试连接")
            chunks.append(data)
            if fin:
                return b"".join(chunks).decode("utf-8", "ignore")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def _cdp_call(ws: _WS, msg_id: int, method: str, params: dict | None = None) -> dict:
    ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
    while True:
        message = json.loads(ws.recv())
        if message.get("id") == msg_id:
            return message


# ---------------------------------------------------------------- 主流程
def run(
    settings: dict,
    password: str,
    paths,
    logger: Logger,
    no_submit: bool = False,
    url: str | None = None,
) -> LoginResult | None:
    """跑一次无头认证。返回 None 表示环境不支持（调用方应回退到常规方式）。"""
    browser = find_browser()
    if browser is None:
        logger.warning("没有找到 Edge / Chrome，无头方式跳过")
        return None

    url = url or str(settings.get("url") or "")
    if not url:
        return None

    profile = Path(paths.data_dir) / "headless-profile"
    try:
        profile.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning(f"无法创建无头浏览器配置目录：{exc}")
        return None

    port = _free_port()
    args = [
        str(browser),
        "--headless=new",
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-sync",
        "--disable-extensions",
        "--disable-gpu",
        "--mute-audio",
        "--window-size=1280,900",
        "about:blank",
    ]
    logger.info(f"启动独立无头浏览器：{browser.name}（端口 {port}）")
    creation = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creation)
    except OSError as exc:
        logger.warning(f"无头浏览器启动失败：{exc}")
        return None

    ws: _WS | None = None
    try:
        if not _wait_devtools(port, timeout=15.0):
            logger.warning("无头浏览器没有及时开放调试端口")
            return None

        # 找一个 page 目标（新版 Chrome 启动即带 about:blank 的 page）
        target = None
        for _ in range(20):
            try:
                targets = _http_json(port, "/json") or []
            except (urllib.error.URLError, OSError, ValueError):
                targets = []
            pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
            if pages:
                target = pages[0]
                break
            time.sleep(0.2)
        if target is None:
            logger.warning("没有可用的页面目标")
            return None

        path = target["webSocketDebuggerUrl"].split(f":{port}", 1)[-1]
        ws = _WS("127.0.0.1", port, path)

        _cdp_call(ws, 1, "Page.enable")
        _cdp_call(ws, 2, "Page.navigate", {"url": url})
        logger.debug(f"无头浏览器已打开：{_short_url(url)}")

        expression = _FILL_JS.replace(
            "__CFG__",
            json.dumps(
                {
                    "username": str(settings.get("username") or ""),
                    "password": password,
                    "submit": not no_submit and bool(settings.get("submit", True)),
                },
                ensure_ascii=False,
            ),
        )
        reply = _cdp_call(
            ws,
            3,
            "Runtime.evaluate",
            {"expression": expression, "awaitPromise": True, "returnByValue": True, "userGesture": True},
        )
        outcome = (reply.get("result", {}).get("result", {}) or {}).get("value") or {}
        if not isinstance(outcome, dict):
            logger.warning(f"页面脚本返回了意外结果：{outcome!r}"[:200])
            return None

        stage = str(outcome.get("stage") or "")
        text = str(outcome.get("text") or "").replace("\n", " ")[:120]
        controls = outcome.get("controls") or []
        actions = outcome.get("actions") or []

        if outcome.get("ok"):
            if stage == "filled":
                logger.ok("已用独立无头浏览器填写（未提交）")
                return LoginResult.ok("已填写（无头浏览器）")
            if stage == "already-online":
                logger.ok("页面显示已经登录（注销页），无需再提交")
                return LoginResult.ok("已在线（页面显示已登录）")
            logger.ok("独立无头浏览器登录成功")
            return LoginResult.ok("登录成功（无头浏览器）")

        # 结构不认识（没有账号框 / 没有可点的提交控件）→ 交回原来的窗口方式，
        # 别让"新方式不认这个门户"变成"这次登录失败"。
        if stage in ("no-fields", "no-submit"):
            if stage == "no-fields":
                logger.warning("无头浏览器里没有找到账号密码框，改用常规方式")
            else:
                tried = "、".join(str(a) for a in actions) or "（没有可用动作）"
                shapes = "；".join(str(c) for c in controls[:8]) or "（没有可见控件）"
                logger.warning(f"无头浏览器没找到提交控件，已尝试：{tried}")
                logger.debug(f"页面上的可见控件：{shapes}")
                logger.warning("改用常规窗口方式继续")
            return None

        detail = f"阶段={stage}；页面文案：{text or '（空）'}"
        if actions:
            detail += "；已执行：" + "、".join(str(a) for a in actions)
        logger.error("独立无头浏览器提交后没有看到成功标志")
        return LoginResult(False, "无头浏览器认证未成功", EXIT_FAIL, detail)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        logger.warning(f"无头浏览器流程异常：{type(exc).__name__}: {exc}")
        return None
    finally:
        if ws is not None:
            ws.close()
        if settings.get("closeAfterLogin", True):
            _kill_tree(proc)
            logger.debug("已关闭无头浏览器")
        else:
            logger.info("按设置保留无头浏览器进程（下次会复用同一份配置）")


__all__ = ["EXIT_FAIL", "EXIT_OK", "find_browser", "is_available", "run"]
