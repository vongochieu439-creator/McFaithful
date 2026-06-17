from __future__ import annotations

import argparse
import json
import mimetypes
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .ranker import rank_deals
from .state import DEFAULT_STATE_FILE, LoginStateError, login_state_exists, save_login_state
from .xianyu import (
    DEFAULT_USER_DATA_DIR,
    collect_xianyu_candidates_sync,
    open_xianyu_login_sync,
    search_xianyu_deals_sync,
)


WEB_DIR = Path(__file__).resolve().parents[2] / "web"
LOGIN_THREAD: threading.Thread | None = None


class McFaithfulHandler(BaseHTTPRequestHandler):
    server_version = "McFaithful/0.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self.write_json({"ok": True})
            return

        if parsed.path == "/api/state/status":
            self.handle_state_status()
            return

        if parsed.path == "/api/search":
            self.handle_search(parsed.query)
            return

        if parsed.path == "/api/debug":
            self.handle_debug(parsed.query)
            return

        if parsed.path == "/api/login/start":
            self.handle_login_start(parsed.query)
            return

        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/state/import":
            self.handle_state_import()
            return
        self.write_json({"ok": False, "error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def handle_search(self, query: str) -> None:
        params = parse_qs(query)
        keyword = first_value(params, "q").strip()
        max_results = parse_int(first_value(params, "max_results"), default=10, minimum=1, maximum=30)
        headful = parse_bool(first_value(params, "headful"), default=True)
        browser_channel = first_value(params, "browser_channel").strip() or "msedge"

        if not keyword:
            self.write_json({"ok": False, "error": "请输入搜索关键词。"}, status=HTTPStatus.BAD_REQUEST)
            return
        if login_window_is_open():
            self.write_profile_busy_error()
            return

        try:
            deals = search_xianyu_deals_sync(
                keyword,
                max_results=max_results,
                headless=not headful,
                user_data_dir=DEFAULT_USER_DATA_DIR,
                state_file=DEFAULT_STATE_FILE,
                browser_channel=browser_channel,
            )
        except Exception as exc:
            self.write_search_error(exc)
            return

        self.write_json(
            {
                "ok": True,
                "keyword": keyword,
                "count": len(deals),
                "results": [deal.to_dict() for deal in deals],
            }
        )

    def handle_login_start(self, query: str) -> None:
        global LOGIN_THREAD

        params = parse_qs(query)
        browser_channel = first_value(params, "browser_channel").strip() or "msedge"
        timeout_seconds = parse_int(
            first_value(params, "timeout_seconds"),
            default=300,
            minimum=30,
            maximum=1800,
        )

        if login_window_is_open():
            self.write_json(
                {
                    "ok": True,
                    "message": "闲鱼登录窗口已经打开。登录完成后请先关闭那个 Edge 窗口，再回来搜索。",
                    "timeout_seconds": timeout_seconds,
                }
            )
            return

        thread = threading.Thread(
            target=open_xianyu_login_sync,
            kwargs={
                "user_data_dir": DEFAULT_USER_DATA_DIR,
                "state_file": DEFAULT_STATE_FILE,
                "browser_channel": browser_channel,
                "timeout_seconds": timeout_seconds,
            },
            daemon=True,
        )
        thread.start()
        LOGIN_THREAD = thread
        self.write_json(
            {
                "ok": True,
                "message": "已打开闲鱼登录窗口。登录完成后请关闭 Edge 窗口，再回来搜索。",
                "timeout_seconds": timeout_seconds,
            }
        )

    def handle_debug(self, query: str) -> None:
        params = parse_qs(query)
        keyword = first_value(params, "q").strip()
        max_results = parse_int(first_value(params, "max_results"), default=10, minimum=1, maximum=30)
        headful = parse_bool(first_value(params, "headful"), default=True)
        browser_channel = first_value(params, "browser_channel").strip() or "msedge"

        if not keyword:
            self.write_json({"ok": False, "error": "请输入搜索关键词。"}, status=HTTPStatus.BAD_REQUEST)
            return
        if login_window_is_open():
            self.write_profile_busy_error()
            return

        try:
            candidates = collect_xianyu_candidates_sync(
                keyword,
                headless=not headful,
                user_data_dir=DEFAULT_USER_DATA_DIR,
                state_file=DEFAULT_STATE_FILE,
                browser_channel=browser_channel,
            )
            deals = rank_deals(candidates, keyword, max_results)
        except Exception as exc:
            self.write_search_error(exc)
            return

        self.write_json(
            {
                "ok": True,
                "keyword": keyword,
                "candidate_count": len(candidates),
                "ranked_count": len(deals),
                "results": [deal.to_dict() for deal in deals],
                "candidates": [
                    {
                        "title": candidate.title,
                        "price": candidate.price,
                        "url": candidate.url,
                        "raw_text": candidate.raw_text[:300],
                    }
                    for candidate in candidates[:20]
                ],
            }
        )

    def handle_state_status(self) -> None:
        self.write_json(
            {
                "ok": True,
                "exists": login_state_exists(DEFAULT_STATE_FILE),
                "path": str(DEFAULT_STATE_FILE),
            }
        )

    def handle_state_import(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        raw_body = self.rfile.read(length).decode("utf-8") if length else "{}"
        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError:
            self.write_json({"ok": False, "error": "请求体不是有效 JSON。"}, status=HTTPStatus.BAD_REQUEST)
            return

        content = payload.get("content", "")
        try:
            path = save_login_state(content, DEFAULT_STATE_FILE)
        except LoginStateError as exc:
            self.write_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        self.write_json(
            {
                "ok": True,
                "message": "登录态 JSON 已保存，后续搜索将优先使用它。",
                "path": str(path),
            }
        )

    def serve_static(self, request_path: str) -> None:
        relative = unquote(request_path.lstrip("/")) or "index.html"
        static_path = (WEB_DIR / relative).resolve()

        if not str(static_path).startswith(str(WEB_DIR.resolve())) or not static_path.is_file():
            self.write_json({"ok": False, "error": "Not found"}, status=HTTPStatus.NOT_FOUND)
            return

        content_type = mimetypes.guess_type(static_path.name)[0] or "application/octet-stream"
        data = static_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def write_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def write_profile_busy_error(self) -> None:
        self.write_json(
            {
                "ok": False,
                "error": "闲鱼登录窗口还开着，浏览器资料目录正在被占用。",
                "hint": "请先关闭你截图里那个闲鱼 Edge 窗口，然后回到 McFaithful 点搜索。",
            },
            status=HTTPStatus.CONFLICT,
        )

    def write_search_error(self, exc: Exception) -> None:
        message = str(exc)
        hint = "如果刚刚完成登录，请先关闭闲鱼登录窗口，再回来搜索。"
        lowered = message.lower()
        if "profile" in lowered or "user data" in lowered or "singleton" in lowered:
            hint = "这个错误通常表示登录窗口还开着。请关闭闲鱼 Edge 窗口后重试。"
        self.write_json(
            {
                "ok": False,
                "error": message,
                "hint": hint,
            },
            status=HTTPStatus.INTERNAL_SERVER_ERROR,
        )

    def log_message(self, format: str, *args) -> None:
        print("[%s] %s" % (self.log_date_time_string(), format % args))


def first_value(params: dict[str, list[str]], key: str) -> str:
    values = params.get(key)
    return values[0] if values else ""


def parse_bool(value: str, default: bool) -> bool:
    if not value:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def parse_int(value: str, *, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return min(max(parsed, minimum), maximum)


def login_window_is_open() -> bool:
    return LOGIN_THREAD is not None and LOGIN_THREAD.is_alive()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the McFaithful mobile web server.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host. Use 0.0.0.0 for phone access on LAN.")
    parser.add_argument("--port", type=int, default=8000, help="Bind port.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), McFaithfulHandler)
    print(f"McFaithful web server running at http://{args.host}:{args.port}")
    print("Use --host 0.0.0.0 if you want to open it from your phone on the same Wi-Fi.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
