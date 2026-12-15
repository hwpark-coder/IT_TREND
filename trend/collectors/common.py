"""공통 유틸: HTTP 요청, 숫자/날짜 파싱, 도서 레코드 형식."""
from __future__ import annotations

import re
import time
import urllib.request
from dataclasses import dataclass, field, asdict

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


def fetch(url: str, *, referer: str | None = None, retries: int = 2, timeout: int = 20) -> bytes:
    headers = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}
    if referer:
        headers["Referer"] = referer
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - 네트워크 오류는 재시도
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"요청 실패: {url} ({last})")


def to_int(s: str | None) -> int | None:
    if not s:
        return None
    d = re.sub(r"[^\d]", "", s)
    return int(d) if d else None


def to_float(s: str | None) -> float | None:
    if not s:
        return None
    m = re.search(r"\d+(?:\.\d+)?", s)
    return float(m.group(0)) if m else None


def parse_pub_month(s: str | None) -> str | None:
    """'2026년 08월', '2026.08.15', '2026-08' 등을 'YYYY-MM'으로."""
    if not s:
        return None
    m = re.search(r"(20\d{2})\s*[년.\-/]\s*(\d{1,2})", s)
    if not m:
        return None
    return f"{m.group(1)}-{int(m.group(2)):02d}"


def clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


@dataclass
class Book:
    store: str               # kyobo | yes24 | aladin
    rank: int
    title: str
    subtitle: str = ""
    authors: str = ""
    publisher: str = ""
    pub_month: str | None = None   # YYYY-MM
    price: int | None = None       # 정가
    sale_price: int | None = None  # 판매가
    rating: float | None = None
    reviews: int | None = None
    sales_point: int | None = None  # 예스24 판매지수 / 알라딘 세일즈포인트
    tags: list[str] = field(default_factory=list)
    url: str = ""
    cover: str = ""
    item_id: str = ""
    isbn: str = ""
    prev_rank: int | None = None   # 서점이 직접 제공하는 직전 순위(교보)
    description: str = ""

    def to_dict(self) -> dict:
        return asdict(self)
