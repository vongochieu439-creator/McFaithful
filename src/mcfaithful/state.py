from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DEFAULT_STATE_DIR = Path("state")
DEFAULT_STATE_FILE = DEFAULT_STATE_DIR / "xianyu_state.json"


class LoginStateError(ValueError):
    pass


def normalize_login_state(content: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(content, str):
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise LoginStateError("登录态内容不是有效 JSON。") from exc
    else:
        payload = content

    if not isinstance(payload, dict):
        raise LoginStateError("登录态 JSON 顶层必须是对象。")

    cookies = payload.get("cookies")
    origins = payload.get("origins", [])
    if not isinstance(cookies, list):
        raise LoginStateError("登录态 JSON 必须包含 cookies 数组。")
    if not isinstance(origins, list):
        origins = []

    return {
        "cookies": cookies,
        "origins": origins,
    }


def save_login_state(content: str | dict[str, Any], path: str | Path = DEFAULT_STATE_FILE) -> Path:
    normalized = normalize_login_state(content)
    state_path = Path(path)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return state_path


def load_login_state(path: str | Path = DEFAULT_STATE_FILE) -> dict[str, Any]:
    state_path = Path(path)
    if not state_path.exists():
        raise LoginStateError(f"登录态文件不存在：{state_path}")
    return normalize_login_state(state_path.read_text(encoding="utf-8"))


def login_state_exists(path: str | Path = DEFAULT_STATE_FILE) -> bool:
    try:
        load_login_state(path)
    except (OSError, LoginStateError):
        return False
    return True
