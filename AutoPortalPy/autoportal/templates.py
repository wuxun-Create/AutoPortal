"""账号模板：把「认证页地址 + 登录页标题关键字 + 账号 + 密码」存成一套，随时切换。

* 存放位置：`data/templates.json`
* 每条模板只留 `id / name / created / updated` 是明文，**内容是整块 DPAPI 加密**的
  （`secrets_win.protect`），换了 Windows 用户或换了机器就解不开 —— 和密码本身同等待遇。
* 一个名字对应一条模板：同名字保存等于覆盖，省得列表里堆一堆「校园网(2)」。

和 `settings.json` 的关系：模板只是"素材库"，套用模板时才把内容写回设置与 `secret.dat`。
"""

from __future__ import annotations

import base64
import json
import secrets
from datetime import datetime
from pathlib import Path

from . import secrets_win

STORE_NAME = "templates.json"
VERSION = 1
MAX_ITEMS = 50
MAX_NAME = 40
CONTENT_KEYS = ("url", "pageTitle", "username", "password")


def store_path(paths) -> Path:
    return Path(paths.data_dir) / STORE_NAME


# ---------------------------------------------------------------- 读写
def _load(paths) -> dict:
    path = store_path(paths)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
            return {"version": VERSION, "items": []}
        return {"version": VERSION, "items": [item for item in raw["items"] if isinstance(item, dict)]}
    except (OSError, ValueError):
        return {"version": VERSION, "items": []}


def _dump(paths, data: dict) -> None:
    path = store_path(paths)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _encrypt(content: dict) -> str:
    payload = json.dumps(content, ensure_ascii=False).encode("utf-8")
    return base64.b64encode(secrets_win.protect(payload)).decode("ascii")


def _decrypt(blob: str) -> dict | None:
    try:
        raw = secrets_win.unprotect(base64.b64decode(blob.encode("ascii")))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001  换用户 / 文件损坏都会走到这里
        return None


def _summary(item: dict) -> dict:
    """列表用：只带名字和一条能认出来的账号，不返回密码。"""
    content = _decrypt(item.get("blob") or "") or {}
    return {
        "id": item.get("id") or "",
        "name": item.get("name") or "未命名",
        "created": item.get("created") or "",
        "updated": item.get("updated") or "",
        "account": str(content.get("username") or ""),
        "broken": not content,
    }


# ---------------------------------------------------------------- 对外接口
def list_items(paths) -> list[dict]:
    return [_summary(item) for item in _load(paths)["items"]]


def save_item(paths, name: str, content: dict, template_id: str = "") -> tuple[bool, str, list[dict]]:
    """保存或覆盖一条模板。返回 (ok, 提示/错误, 最新列表)。"""
    name = str(name or "").strip()[:MAX_NAME]
    if not name:
        return False, "模板名不能为空", list_items(paths)

    clean = {key: str(content.get(key) or "").strip() for key in CONTENT_KEYS}
    if not clean["url"] and not clean["username"]:
        return False, "模板里至少要有认证页地址或账号", list_items(paths)
    if clean["url"] and not clean["url"].lower().startswith(("http://", "https://")):
        return False, "认证页地址要以 http:// 或 https:// 开头", list_items(paths)

    data = _load(paths)
    items = data["items"]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    target = None
    if template_id:
        target = next((item for item in items if item.get("id") == template_id), None)
    if target is None:
        target = next((item for item in items if (item.get("name") or "") == name), None)
    if target is None:
        if len(items) >= MAX_ITEMS:
            return False, f"模板最多存 {MAX_ITEMS} 条，先删几条", list_items(paths)
        target = {"id": f"tpl-{secrets.token_hex(4)}", "created": now}
        items.append(target)

    target["name"] = name
    target["updated"] = now
    target["blob"] = _encrypt(clean)

    _dump(paths, data)
    return True, f"已保存模板「{name}」", list_items(paths)


def read_item(paths, template_id: str) -> dict | None:
    """取出解密后的内容（套用模板用）。"""
    for item in _load(paths)["items"]:
        if item.get("id") == template_id:
            content = _decrypt(item.get("blob") or "")
            if content is None:
                return None
            return {"id": item.get("id"), "name": item.get("name"), **{k: str(content.get(k) or "") for k in CONTENT_KEYS}}
    return None


def delete_item(paths, template_id: str) -> tuple[bool, str, list[dict]]:
    data = _load(paths)
    before = len(data["items"])
    data["items"] = [item for item in data["items"] if item.get("id") != template_id]
    if len(data["items"]) == before:
        return False, "没有找到这条模板", list_items(paths)
    _dump(paths, data)
    return True, "模板已删除", list_items(paths)


__all__ = ["CONTENT_KEYS", "delete_item", "list_items", "read_item", "save_item", "store_path"]
