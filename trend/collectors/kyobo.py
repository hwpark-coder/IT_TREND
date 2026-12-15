"""교보문고 온라인 일간 베스트 > 국내도서 > 컴퓨터/IT 수집.

교보문고 베스트 페이지는 브라우저에서 목록 데이터를 불러오는 방식이라
일반 HTTP 요청으로는 목록을 받을 수 없다. 그래서 Playwright(헤드리스 크롬)로
공개 페이지를 사람이 보는 것과 똑같이 열고, 그 페이지가 화면을 그리려고 받은
목록 응답을 읽는다. 페이지당 20권, 기본 3페이지(60위)까지 본다.

필요: pip install playwright && python -m playwright install chromium
"""
from __future__ import annotations

import json

from .common import Book, clean, parse_pub_month

PAGE_URL = "https://store.kyobobook.co.kr/bestseller/online/daily/domestic/33?page={page}"
COVER = "https://contents.kyobobook.co.kr/sih/fit-in/200x0/pdt/{isbn}.jpg"
DETAIL = "https://product.kyobobook.co.kr/detail/{sid}"


def collect(limit: int = 50) -> list[Book]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise RuntimeError(
            "교보문고 수집에는 Playwright가 필요합니다: "
            "pip install playwright && python -m playwright install chromium"
        ) from e

    rows: list[dict] = []
    with sync_playwright() as p:
        browser = _launch(p)
        page = browser.new_page(locale="ko-KR")
        for n in range(1, (limit + 19) // 20 + 1):
            with page.expect_response(
                lambda r: "best-seller/online" in r.url and "saleCmdtClstCode=33" in r.url,
                timeout=30000,
            ) as resp_info:
                page.goto(PAGE_URL.format(page=n), wait_until="domcontentloaded")
            body = resp_info.value.json()
            rows.extend((body.get("data") or {}).get("bestSeller") or [])
        browser.close()

    books: list[Book] = []
    seen: set[str] = set()
    for r in rows:
        sid = r.get("saleCmdtid") or ""
        if not sid or sid in seen:
            continue
        seen.add(sid)
        books.append(_to_book(r))
    books.sort(key=lambda b: b.rank)
    return books[:limit]


def _launch(p):
    """PC에 설치된 Edge → Chrome → Playwright 내장 크로미움 순으로 시도."""
    errors = []
    for channel in ("msedge", "chrome", None):
        try:
            return p.chromium.launch(headless=True, channel=channel) if channel else p.chromium.launch(headless=True)
        except Exception as e:  # 해당 브라우저 없음
            errors.append(f"{channel or 'chromium'}: {str(e).splitlines()[0]}")
    raise RuntimeError("사용할 수 있는 브라우저가 없습니다 — " + " / ".join(errors))


def _to_book(r: dict) -> Book:
    isbn = str(r.get("cmdtCode") or "")
    rel = str(r.get("rlseDate") or "")
    prev = r.get("frmrRnkn")
    return Book(
        store="kyobo",
        rank=int(r.get("prstRnkn") or 0),
        title=clean(r.get("cmdtName")),
        authors=clean(r.get("chrcName")),
        publisher=clean(r.get("pbcmName")),
        pub_month=parse_pub_month(f"{rel[:4]}-{rel[4:6]}") if len(rel) >= 6 else None,
        price=r.get("price"),
        sale_price=r.get("sapr"),
        rating=r.get("buyRevwRvgr"),
        reviews=r.get("buyRevwNumc"),
        tags=[t for t in [clean(r.get("revwEmtnKywrName"))] if t],
        url=DETAIL.format(sid=r.get("saleCmdtid")),
        cover=COVER.format(isbn=isbn) if isbn else "",
        item_id=str(r.get("saleCmdtid")),
        isbn=isbn,
        prev_rank=int(prev) if prev else None,
        description=clean(r.get("inbukCntt"))[:600],
    )


if __name__ == "__main__":  # 단독 테스트용
    print(json.dumps([b.to_dict() for b in collect(5)], ensure_ascii=False, indent=1))
