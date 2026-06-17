from __future__ import annotations

import asyncio
import json
from pathlib import Path
from urllib.parse import quote_plus

from playwright.async_api import Page, Response, async_playwright

from .models import Candidate, Deal
from .price import parse_price
from .ranker import rank_deals
from .state import DEFAULT_STATE_FILE


DEFAULT_USER_DATA_DIR = Path(".browser") / "xianyu"
DEFAULT_LOGIN_URL = "https://www.goofish.com"
SEARCH_API_FRAGMENT = "/h5/mtop.taobao.idlemtopsearch.pc.search/1.0/"


async def search_xianyu_deals(
    keyword: str,
    max_results: int = 10,
    *,
    headless: bool = True,
    user_data_dir: str | Path = DEFAULT_USER_DATA_DIR,
    state_file: str | Path = DEFAULT_STATE_FILE,
    browser_channel: str | None = "msedge",
    browser_executable: str | None = None,
    timeout_ms: int = 30000,
) -> list[Deal]:
    """Search Xianyu and return the cheapest matching deal links."""
    candidates = await collect_xianyu_candidates(
        keyword,
        headless=headless,
        user_data_dir=user_data_dir,
        state_file=state_file,
        browser_channel=browser_channel,
        browser_executable=browser_executable,
        timeout_ms=timeout_ms,
    )
    return rank_deals(candidates, keyword, max_results)


async def collect_xianyu_candidates(
    keyword: str,
    *,
    headless: bool = True,
    user_data_dir: str | Path = DEFAULT_USER_DATA_DIR,
    state_file: str | Path = DEFAULT_STATE_FILE,
    browser_channel: str | None = "msedge",
    browser_executable: str | None = None,
    timeout_ms: int = 30000,
) -> list[Candidate]:
    """Search Xianyu and return raw extracted candidates before ranking."""
    state_path = Path(state_file)
    if state_path.exists():
        return await collect_xianyu_candidates_from_state(
            keyword,
            headless=headless,
            state_file=state_path,
            browser_channel=browser_channel,
            browser_executable=browser_executable,
            timeout_ms=timeout_ms,
        )

    user_data_path = Path(user_data_dir)
    state_path = Path(state_file)
    search_url = build_search_url(keyword)

    async with async_playwright() as p:
        browser_options = {
            "user_data_dir": str(user_data_path),
            "headless": headless,
            "viewport": {"width": 1366, "height": 900},
            "locale": "zh-CN",
            "args": [
                "--disable-blink-features=AutomationControlled",
            ],
        }
        if browser_executable:
            browser_options["executable_path"] = browser_executable
        elif browser_channel:
            browser_options["channel"] = browser_channel

        context = await p.chromium.launch_persistent_context(
            **browser_options,
        )
        page = await context.new_page()
        api_response: Response | None = None

        def capture_search_response(response: Response) -> None:
            nonlocal api_response
            if api_response is None and is_search_results_response(response):
                api_response = response

        page.on("response", capture_search_response)

        try:
            await page.goto(search_url, wait_until="domcontentloaded", timeout=timeout_ms)
            for _ in range(max(timeout_ms // 500, 1)):
                if api_response is not None:
                    break
                await page.wait_for_timeout(500)

            if await is_likely_logged_in(page):
                state_path.parent.mkdir(parents=True, exist_ok=True)
                await context.storage_state(path=str(state_path))

            if api_response is not None and api_response.ok:
                candidates = parse_search_results_json(await api_response.json())
                if candidates:
                    return candidates

            await scroll_search_results(page)
            candidates = await extract_candidates(page)
        finally:
            page.remove_listener("response", capture_search_response)
            await context.close()

    return candidates


async def collect_xianyu_candidates_from_state(
    keyword: str,
    *,
    headless: bool = True,
    state_file: str | Path = DEFAULT_STATE_FILE,
    browser_channel: str | None = "msedge",
    browser_executable: str | None = None,
    timeout_ms: int = 30000,
) -> list[Candidate]:
    """Search Xianyu using a Playwright storage_state JSON file."""
    state_path = Path(state_file)
    snapshot = json.loads(state_path.read_text(encoding="utf-8"))
    search_url = build_search_url(keyword)

    async with async_playwright() as p:
        launch_options = {
            "headless": headless,
            "args": ["--disable-blink-features=AutomationControlled"],
        }
        if browser_executable:
            launch_options["executable_path"] = browser_executable
        elif browser_channel:
            launch_options["channel"] = browser_channel

        browser = await p.chromium.launch(**launch_options)
        context_options = build_context_options(snapshot)
        context_options["storage_state"] = str(state_path)
        context = await browser.new_context(**context_options)
        page = await context.new_page()

        api_response: Response | None = None

        def capture_search_response(response: Response) -> None:
            nonlocal api_response
            if api_response is None and is_search_results_response(response):
                api_response = response

        page.on("response", capture_search_response)
        try:
            await page.goto(search_url, wait_until="domcontentloaded", timeout=timeout_ms)
            for _ in range(max(timeout_ms // 500, 1)):
                if api_response is not None:
                    break
                await page.wait_for_timeout(500)

            if api_response is not None and api_response.ok:
                candidates = parse_search_results_json(await api_response.json())
                if candidates:
                    await context.storage_state(path=str(state_path))
                    return candidates

            await page.wait_for_timeout(2500)
            await scroll_search_results(page)
            candidates = await extract_candidates(page)
            await context.storage_state(path=str(state_path))
            return candidates
        finally:
            page.remove_listener("response", capture_search_response)
            await context.close()
            await browser.close()


def build_search_url(keyword: str) -> str:
    return f"https://www.goofish.com/search?q={quote_plus(keyword)}"


async def open_xianyu_login(
    *,
    user_data_dir: str | Path = DEFAULT_USER_DATA_DIR,
    state_file: str | Path = DEFAULT_STATE_FILE,
    browser_channel: str | None = "msedge",
    browser_executable: str | None = None,
    timeout_seconds: int = 300,
) -> None:
    """Open a visible browser so the user can log in and persist cookies."""
    user_data_path = Path(user_data_dir)
    async with async_playwright() as p:
        browser_options = {
            "user_data_dir": str(user_data_path),
            "headless": False,
            "viewport": {"width": 1366, "height": 900},
            "locale": "zh-CN",
            "args": [
                "--disable-blink-features=AutomationControlled",
            ],
        }
        if browser_executable:
            browser_options["executable_path"] = browser_executable
        elif browser_channel:
            browser_options["channel"] = browser_channel

        context = await p.chromium.launch_persistent_context(**browser_options)
        page = await context.new_page()
        try:
            await page.goto(DEFAULT_LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
            await wait_for_login_window(context, page, Path(state_file), timeout_seconds)
        finally:
            await context.close()


async def wait_for_login_window(context, page: Page, state_file: Path, timeout_seconds: int) -> None:
    for _ in range(max(timeout_seconds, 1)):
        if page.is_closed():
            return
        if await is_likely_logged_in(page):
            state_file.parent.mkdir(parents=True, exist_ok=True)
            await context.storage_state(path=str(state_file))
            await page.wait_for_timeout(5000)
            return
        await page.wait_for_timeout(1000)


async def is_likely_logged_in(page: Page) -> bool:
    try:
        text = await page.evaluate("() => document.body ? document.body.innerText : ''")
    except Exception:
        return False
    return "订单" in text and ("发布闲置" in text or "消息" in text)


async def scroll_search_results(page: Page) -> None:
    for _ in range(4):
        await page.mouse.wheel(0, 1400)
        await page.wait_for_timeout(900)


async def extract_candidates(page: Page) -> list[Candidate]:
    rows = await page.evaluate(
        """
        () => {
          const rows = [];
          const seen = new Set();
          const normalize = (href) => {
            try {
              return new URL(href, window.location.href).toString();
            } catch {
              return href;
            }
          };
          const pricePattern = /[\\u00a5\\uffe5]\\s*\\d+(?:\\.\\d{1,2})?|\\d+(?:\\.\\d{1,2})?\\s*\\u5143/;
          const pushRow = (title, href, rawText) => {
            const normalized = normalize(href || '');
            const text = (rawText || '').trim();
            const key = `${normalized}|${text.slice(0, 80)}`;
            if (!normalized || !text || seen.has(key)) return;
            seen.add(key);
            rows.push({ title: (title || text).trim(), href: normalized, rawText: text });
          };
          const pickContainer = (anchor) => {
            let node = anchor;
            for (let i = 0; i < 8 && node && node.parentElement; i += 1) {
              const parent = node.parentElement;
              const text = (parent.innerText || '').trim();
              if (pricePattern.test(text)) {
                return parent;
              }
              node = parent;
            }
            return anchor;
          };
          const findLinkedElement = (container) => {
            let node = container;
            for (let i = 0; i < 5 && node; i += 1) {
              if (node.matches && node.matches('a[href]')) return node;
              const inner = node.querySelector && node.querySelector('a[href*="item"], a[href*="id="], a[href]');
              if (inner) return inner;
              node = node.parentElement;
            }
            return null;
          };

          Array.from(document.querySelectorAll('a[href]')).forEach((anchor) => {
            const container = pickContainer(anchor);
            const rawText = (container.innerText || anchor.innerText || '').trim();
            const title =
              (anchor.getAttribute('title') || anchor.getAttribute('aria-label') || anchor.innerText || rawText).trim();
            if (pricePattern.test(rawText)) {
              pushRow(title, anchor.getAttribute('href'), rawText);
            }
          });

          Array.from(document.querySelectorAll('body *')).forEach((node) => {
            const text = (node.innerText || '').trim();
            if (!text || text.length > 600 || !pricePattern.test(text)) return;

            let container = node;
            for (let i = 0; i < 6 && container.parentElement; i += 1) {
              const parentText = (container.parentElement.innerText || '').trim();
              if (parentText.length > text.length && parentText.length <= 900 && pricePattern.test(parentText)) {
                container = container.parentElement;
              }
            }
            const linked = findLinkedElement(container);
            if (!linked) return;
            const rawText = (container.innerText || text).trim();
            const title =
              (linked.getAttribute('title') || linked.getAttribute('aria-label') || linked.innerText || rawText).trim();
            pushRow(title, linked.getAttribute('href'), rawText);
          });

          return rows;
        }
        """
    )

    candidates: list[Candidate] = []
    for row in rows:
        raw_text = str(row.get("rawText", ""))
        candidates.append(
            Candidate(
                title=str(row.get("title", "")),
                url=str(row.get("href", "")),
                raw_text=raw_text,
                price=parse_price(raw_text),
            )
        )

    return candidates


def search_xianyu_deals_sync(
    keyword: str,
    max_results: int = 10,
    *,
    headless: bool = True,
    user_data_dir: str | Path = DEFAULT_USER_DATA_DIR,
    state_file: str | Path = DEFAULT_STATE_FILE,
    browser_channel: str | None = "msedge",
    browser_executable: str | None = None,
    timeout_ms: int = 30000,
) -> list[Deal]:
    return asyncio.run(
        search_xianyu_deals(
            keyword,
            max_results,
            headless=headless,
            user_data_dir=user_data_dir,
            state_file=state_file,
            browser_channel=browser_channel,
            browser_executable=browser_executable,
            timeout_ms=timeout_ms,
        )
    )


def collect_xianyu_candidates_sync(
    keyword: str,
    *,
    headless: bool = True,
    user_data_dir: str | Path = DEFAULT_USER_DATA_DIR,
    state_file: str | Path = DEFAULT_STATE_FILE,
    browser_channel: str | None = "msedge",
    browser_executable: str | None = None,
    timeout_ms: int = 30000,
) -> list[Candidate]:
    return asyncio.run(
        collect_xianyu_candidates(
            keyword,
            headless=headless,
            user_data_dir=user_data_dir,
            state_file=state_file,
            browser_channel=browser_channel,
            browser_executable=browser_executable,
            timeout_ms=timeout_ms,
        )
    )


def open_xianyu_login_sync(
    *,
    user_data_dir: str | Path = DEFAULT_USER_DATA_DIR,
    state_file: str | Path = DEFAULT_STATE_FILE,
    browser_channel: str | None = "msedge",
    browser_executable: str | None = None,
    timeout_seconds: int = 300,
) -> None:
    asyncio.run(
        open_xianyu_login(
            user_data_dir=user_data_dir,
            state_file=state_file,
            browser_channel=browser_channel,
            browser_executable=browser_executable,
            timeout_seconds=timeout_seconds,
        )
    )


def is_search_results_response(response: Response) -> bool:
    request = getattr(response, "request", None)
    return SEARCH_API_FRAGMENT in response.url and getattr(request, "method", "") == "POST"


def build_context_options(snapshot: dict) -> dict:
    options = {
        "viewport": {"width": 1366, "height": 900},
        "locale": "zh-CN",
        "timezone_id": "Asia/Shanghai",
    }
    headers = snapshot.get("headers") if isinstance(snapshot, dict) else None
    env = snapshot.get("env") if isinstance(snapshot, dict) else None
    if isinstance(headers, dict):
        user_agent = headers.get("User-Agent") or headers.get("user-agent")
        if user_agent:
            options["user_agent"] = user_agent
        accept_language = headers.get("Accept-Language") or headers.get("accept-language")
        if accept_language:
            options["locale"] = accept_language.split(",", 1)[0].strip()
    if isinstance(env, dict):
        navigator = env.get("navigator") or {}
        screen = env.get("screen") or {}
        intl = env.get("intl") or {}
        if isinstance(navigator, dict) and navigator.get("userAgent"):
            options["user_agent"] = navigator["userAgent"]
        if isinstance(intl, dict) and intl.get("timeZone"):
            options["timezone_id"] = intl["timeZone"]
        if isinstance(screen, dict):
            width = screen.get("width")
            height = screen.get("height")
            if isinstance(width, (int, float)) and isinstance(height, (int, float)):
                options["viewport"] = {"width": int(width), "height": int(height)}
    return options


def parse_search_results_json(json_data: dict) -> list[Candidate]:
    items = safe_get(json_data, "data", "resultList", default=[])
    candidates: list[Candidate] = []
    if not isinstance(items, list):
        return candidates

    for item in items:
        main = safe_get(item, "data", "item", "main", "exContent", default={})
        link = safe_get(item, "data", "item", "main", "targetUrl", default="")
        title = safe_get(main, "title", default="")
        price_text = parse_price_text(safe_get(main, "price", default=[]))
        seller = safe_get(main, "userNickName", default="")
        area = safe_get(main, "area", default="")
        raw_text = " ".join(part for part in (title, price_text, seller, area) if part)
        url = normalize_goofish_url(str(link))
        candidates.append(
            Candidate(
                title=str(title or raw_text),
                url=url,
                raw_text=raw_text,
                price=parse_price(price_text or raw_text),
            )
        )

    return candidates


def parse_price_text(value) -> str:
    if isinstance(value, list):
        return "".join(str(part.get("text", "")) for part in value if isinstance(part, dict)).replace("当前价", "").strip()
    return str(value or "").strip()


def normalize_goofish_url(url: str) -> str:
    if url.startswith("fleamarket://"):
        return url.replace("fleamarket://", "https://www.goofish.com/", 1)
    return url


def safe_get(data, *keys, default=None):
    current = data
    for key in keys:
        try:
            current = current[key]
        except (KeyError, TypeError, IndexError):
            return default
    return current
