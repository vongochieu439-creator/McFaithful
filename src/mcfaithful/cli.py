from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DEFAULT_USER_DATA_DIR = Path(".browser") / "xianyu"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcfaithful",
        description="Search Xianyu for cheap McDonald's related links.",
    )
    parser.add_argument("keyword", help="Search keyword, for example: 麦当劳 板烧鸡腿堡 套餐 代下单")
    parser.add_argument("--max-results", type=int, default=10, help="Number of cheapest links to return.")
    parser.add_argument("--headful", action="store_true", help="Show browser window. Useful for first-time login.")
    parser.add_argument(
        "--user-data-dir",
        default=str(DEFAULT_USER_DATA_DIR),
        help="Browser profile directory used to keep Xianyu login state.",
    )
    parser.add_argument(
        "--browser-channel",
        default="msedge",
        help="System browser channel used by Playwright. Use msedge, chrome, or empty string for bundled Chromium.",
    )
    parser.add_argument(
        "--browser-executable",
        default=None,
        help="Custom browser executable path. Overrides --browser-channel.",
    )
    parser.add_argument("--timeout-ms", type=int, default=30000, help="Page load timeout in milliseconds.")
    parser.add_argument("--json", action="store_true", help="Output raw JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        from .xianyu import search_xianyu_deals_sync

        deals = search_xianyu_deals_sync(
            args.keyword,
            max_results=args.max_results,
            headless=not args.headful,
            user_data_dir=Path(args.user_data_dir),
            browser_channel=args.browser_channel or None,
            browser_executable=args.browser_executable,
            timeout_ms=args.timeout_ms,
        )
    except Exception as exc:
        print(f"搜索失败：{exc}", file=sys.stderr)
        print("建议先运行：python -m mcfaithful \"麦当劳 套餐\" --headful，然后在浏览器里完成登录。", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps([deal.to_dict() for deal in deals], ensure_ascii=False, indent=2))
        return 0

    if not deals:
        print("没有找到可排序的候选链接。可以换关键词，或用 --headful 检查是否需要登录/验证码。")
        return 0

    print(f"关键词：{args.keyword}")
    print(f"最便宜的 {len(deals)} 个候选链接：")
    for index, deal in enumerate(deals, start=1):
        print()
        print(f"{index}. ¥{deal.price:.2f} | {deal.title}")
        print(f"   {deal.url}")
        print(f"   匹配分：{deal.score}")

    return 0
