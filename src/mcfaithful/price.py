import re
from typing import Optional


PRICE_PATTERNS = (
    re.compile(r"[¥￥]\s*([0-9]+(?:\.[0-9]{1,2})?)"),
    re.compile(r"([0-9]+(?:\.[0-9]{1,2})?)\s*元"),
)


def parse_price(text: str) -> Optional[float]:
    """Extract the first plausible RMB price from page text."""
    compact = " ".join(text.split())
    for pattern in PRICE_PATTERNS:
        match = pattern.search(compact)
        if not match:
            continue

        price = float(match.group(1))
        if 0 < price < 10000:
            return price

    return None


def price_sort_key(price: float) -> tuple[int, float]:
    return (0, price)
