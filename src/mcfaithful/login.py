from __future__ import annotations

import argparse
from pathlib import Path

from .state import DEFAULT_STATE_FILE
from .xianyu import DEFAULT_USER_DATA_DIR, open_xianyu_login_sync


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Open Xianyu login and persist cookies for McFaithful.")
    parser.add_argument(
        "--user-data-dir",
        default=str(DEFAULT_USER_DATA_DIR),
        help="Browser profile directory used to keep Xianyu login state.",
    )
    parser.add_argument(
        "--browser-channel",
        default="msedge",
        help="System browser channel used by Playwright. Use msedge or chrome.",
    )
    parser.add_argument(
        "--browser-executable",
        default=None,
        help="Custom browser executable path. Overrides --browser-channel.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=300,
        help="How long to keep the login browser open before closing it automatically.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print("正在打开闲鱼登录窗口。")
    print(f"登录成功后会自动保存登录态到 {DEFAULT_STATE_FILE}。")
    print("登录完成后请等待窗口自动关闭，或手动关闭 Edge 窗口。")
    open_xianyu_login_sync(
        user_data_dir=Path(args.user_data_dir),
        browser_channel=args.browser_channel or None,
        browser_executable=args.browser_executable,
        timeout_seconds=args.timeout_seconds,
    )
    print("登录窗口已关闭。后续搜索会优先使用登录态 JSON。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
