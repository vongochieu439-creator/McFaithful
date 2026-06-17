from dataclasses import asdict, dataclass
from typing import Optional


@dataclass(frozen=True)
class Deal:
    title: str
    price: float
    url: str
    source: str = "xianyu"
    raw_text: str = ""
    score: int = 0

    def to_dict(self) -> dict:
        data = asdict(self)
        data["price_text"] = f"¥{self.price:.2f}"
        return data


@dataclass(frozen=True)
class Candidate:
    title: str
    url: str
    raw_text: str
    price: Optional[float]
