from __future__ import annotations

import re
from urllib.parse import urlparse

from .models import Candidate, Deal


EXCLUDE_WORDS = (
    "招聘",
    "兼职",
    "教程",
    "资料",
    "壁纸",
    "图片",
    "表情包",
    "求购",
    "收购",
    "引流",
    "代理",
)

MCDONALDS_ALIASES = ("麦当劳", "麦门", "mcdonald", "mcd", "金拱门")


def tokenize_keyword(keyword: str) -> list[str]:
    tokens = re.split(r"[\s,，。/|+_-]+", keyword.lower())
    return [token for token in tokens if len(token) >= 2]


def looks_like_item_url(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    query = parsed.query.lower()

    if "goofish.com" in host and ("item" in path or "id=" in query or "itemid=" in query):
        return True
    if "goofish" in host and ("item" in path or "id=" in query or "itemid=" in query):
        return True
    if "2.taobao.com" in host and ("item" in path or "id=" in query or "itemid=" in query):
        return True
    if ("goofish.com" in host or "goofish" in host) and path not in ("", "/"):
        return True
    return False


def relevance_score(text: str, keyword: str) -> int:
    lowered = text.lower()
    score = 0

    for alias in MCDONALDS_ALIASES:
        if alias in lowered:
            score += 5

    for token in tokenize_keyword(keyword):
        if token in lowered:
            score += 3

    if "代下单" in text:
        score += 3
    if "券" in text or "套餐" in text:
        score += 2
    if any(word in text for word in EXCLUDE_WORDS):
        score -= 8

    return score


def candidate_to_deal(candidate: Candidate, keyword: str) -> Deal | None:
    if candidate.price is None:
        return None
    if not looks_like_item_url(candidate.url):
        return None

    combined_text = f"{candidate.title} {candidate.raw_text}"
    score = relevance_score(combined_text, keyword)
    if score <= 0:
        return None

    title = clean_title(candidate.title or candidate.raw_text)
    if not title:
        return None

    return Deal(
        title=title,
        price=candidate.price,
        url=candidate.url,
        raw_text=candidate.raw_text,
        score=score,
    )


def clean_title(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    filtered = []
    for line in lines:
        if re.search(r"[¥￥]\s*[0-9]+", line):
            continue
        if len(line) <= 1:
            continue
        filtered.append(line)

    title = " ".join(filtered) if filtered else " ".join(text.split())
    return title[:120]


def rank_deals(candidates: list[Candidate], keyword: str, limit: int) -> list[Deal]:
    seen_urls: set[str] = set()
    deals: list[Deal] = []

    for candidate in candidates:
        deal = candidate_to_deal(candidate, keyword)
        if deal is None or deal.url in seen_urls:
            continue
        seen_urls.add(deal.url)
        deals.append(deal)

    deals.sort(key=lambda deal: (deal.price, -deal.score, deal.title))
    return deals[:limit]
