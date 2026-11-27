"""开机自启计划任务：注册 / 查询 / 删除 / 自动补注册。

优先用 PowerShell 的 ScheduledTasks 模块（能设"仅网络可用时启动"等细节），
失败再退回 schtasks.exe（兼容性最好）。
"""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

DEFAULT_TASK_NAME = "AutoPortal-AutoFill"
TASK_DESCRIPTION = "登录后自动打开校园网认证页并填写账号密码（AutoPortal Python 版）"

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# 查询一次任务要起一个 schtasks.exe 子进程（40 ms 上下），而界面每刷一次状态都会查。
# 计划任务状态不会毫秒级变化，短时间缓存一下；任何注册/删除动作都会主动作废缓存。
_QUERY_TTL = 2.5
_QUERY_CACHE: dict[str, tuple[float, bool | None]] = {}
_QUERY_LOCK = threading.Lock()


def invalidate_cache(name: str = DEFAULT_TASK_NAME) -> None:
    """注册/删除任务后调用，强制下一次查询走真实系统状态。"""
    with _QUERY_LOCK:
        _QUERY_CACHE.pop(name, None)


def _run(args: list[str], timeout: float = 40) -> subprocess.CompletedProcess:
    return subprocess.run(
        args,
        capture_output=True,
        creationflags=CREATE_NO_WINDOW,
        timeout=timeout,
        check=False,  # 返回码由调用方判断，不在这里抛异常
    )


def _decode(data: bytes) -> str:
    for encoding in ("utf-8", "mbcs", "gbk"):
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def user_account() -> str:
    domain = os.environ.get("USERDOMAIN", "")
    name = os.environ.get("USERNAME", "")
    return f"{domain}\\{name}" if domain else name


def self_command() -> tuple[str, str]:
    """计划任务要执行的命令：打包后是 exe 自己，源码运行时是 pythonw + main.py。"""
    if getattr(sys, "frozen", False):
        return sys.executable, "--run --quiet"

    main_py = Path(sys.argv[0]).resolve()
    if main_py.suffix.lower() not in (".py", ".pyw"):
        main_py = Path(__file__).resolve().parent.parent / "main.py"
    python = Path(sys.executable)
    pythonw = python.with_name("pythonw.exe")
    exe = pythonw if pythonw.is_file() else python
    return str(exe), f'"{main_py}" --run --quiet'


def _ps_quote(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def _run_powershell(script: str) -> tuple[int, str]:
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    shell = _powershell_path()
    try:
        result = _run([shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    return result.returncode, _decode(result.stdout + result.stderr)


def _powershell_path() -> str:
    system_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    candidate = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if candidate.is_file():
        return str(candidate)
    return "powershell.exe"


# ------------------------------------------------------------------ 查询
def task_installed(name: str = DEFAULT_TASK_NAME, use_cache: bool = True) -> bool | None:
    """True 已注册 / False 未注册 / None 无法判断。

    `use_cache=False` 用于注册/删除之后必须拿到真实结果的场合。
    """
    if use_cache:
        with _QUERY_LOCK:
            hit = _QUERY_CACHE.get(name)
        if hit is not None and time.monotonic() - hit[0] < _QUERY_TTL:
            return hit[1]

    state = _query_task(name)
    with _QUERY_LOCK:
        _QUERY_CACHE[name] = (time.monotonic(), state)
    return state


def _query_task(name: str) -> bool | None:
    try:
        result = _run(["schtasks.exe", "/query", "/tn", name])
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        return True
    output = _decode(result.stdout + result.stderr).lower()
    if any(word in output for word in ("cannot find", "不存在", "找不到", "no msft")):
        return False
    return None


def task_summary(name: str = DEFAULT_TASK_NAME) -> str:
    state = task_installed(name)
    return {True: "已注册", False: "未注册", None: "无法判断"}[state]


# ------------------------------------------------------------------ 创建
def install_task(
    name: str = DEFAULT_TASK_NAME,
    delay_seconds: int = 20,
    logger=None,
) -> bool:
    exe, args = self_command()
    workdir = str(Path(exe).parent if getattr(sys, "frozen", False) else Path(sys.argv[0]).resolve().parent)
    user = user_account()
    delay = max(int(delay_seconds), 0)

    script = f"""
$ErrorActionPreference = 'Stop'
$user = {_ps_quote(user)}
$action = New-ScheduledTaskAction -Execute {_ps_quote(exe)} -Argument {_ps_quote(args)} -WorkingDirectory {_ps_quote(workdir)}
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$trigger.Delay = {_ps_quote(f'PT{delay}S')}
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RunOnlyIfNetworkAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName {_ps_quote(name)} -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force -Description {_ps_quote(TASK_DESCRIPTION)} | Out-Null
""".strip()

    invalidate_cache(name)
    code, output = _run_powershell(script)
    ok = code == 0 and task_installed(name, use_cache=False) is True
    if ok:
        if logger:
            logger.ok(f"已注册开机任务（延迟 {delay} 秒）：{name}")
        return True
    if logger:
        detail = (output or "").strip().splitlines()[:3]
        logger.debug("ScheduledTasks 注册失败，改用 schtasks：" + " | ".join(detail))

    # ---- schtasks 兜底 ----
    command = f'\\"{exe}\\" {args}'
    schtasks_args = [
        "schtasks.exe", "/create", "/tn", name, "/tr", command,
        "/sc", "ONLOGON", "/delay", f"0000:{min(delay, 59):02d}",
        "/ru", user, "/it", "/rl", "LIMITED", "/f",
    ]
    try:
        result = _run(schtasks_args)
    except (OSError, subprocess.TimeoutExpired) as exc:
        if logger:
            logger.error(f"调用 schtasks 失败：{exc}")
        return False
    if result.returncode != 0:
        if logger:
            logger.error(
                f"创建计划任务失败（schtasks 退出码 {result.returncode}）："
                + _decode(result.stdout + result.stderr).strip()
            )
        return False
    if logger:
        logger.ok(f"已用 schtasks 注册开机任务：{name}")

    invalidate_cache(name)
    check = task_installed(name, use_cache=False)
    if check is False:
        if logger:
            logger.error("虽然执行了注册命令，但查询不到该任务，可能被组策略禁止。")
        return False
    return True


# ------------------------------------------------------------------ 删除
def remove_task(name: str = DEFAULT_TASK_NAME, logger=None) -> bool:
    if task_installed(name, use_cache=False) is False:
        if logger:
            logger.info("开机任务本来就不存在，跳过")
        return True

    script = f"""
$ErrorActionPreference = 'Stop'
Unregister-ScheduledTask -TaskName {_ps_quote(name)} -Confirm:$false
"""
    invalidate_cache(name)
    code, _output = _run_powershell(script.strip())
    if code == 0 and task_installed(name, use_cache=False) is not True:
        invalidate_cache(name)
        if logger:
            logger.ok("已删除开机任务")
        return True

    try:
        result = _run(["schtasks.exe", "/delete", "/tn", name, "/f"])
    except (OSError, subprocess.TimeoutExpired) as exc:
        if logger:
            logger.error(f"删除开机任务失败：{exc}")
        return False

    invalidate_cache(name)
    if result.returncode == 0:
        if logger:
            logger.ok("已删除开机任务（schtasks）")
        return True
    if logger:
        logger.error("删除开机任务失败：" + _decode(result.stdout + result.stderr).strip())
    return False


def repair_if_needed(name: str, delay_seconds: int, logger) -> None:
    """每次运行都确认任务还在，被清理软件删掉就自动补回来。"""
    state = task_installed(name)
    if state is True:
        return
    if state is False:
        logger.warning("检测到开机任务缺失，正在重新注册…")
    try:
        install_task(name, delay_seconds, logger)
    except Exception as exc:  # pragma: no cover - 兜底
        logger.warning(f"补注册任务失败：{exc}")
