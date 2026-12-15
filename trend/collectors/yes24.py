"""예스24 IT 모바일 베스트셀러 수집 (HTML 파싱)."""
from __future__ import annotations

import re

from lxml import html

from .common import Book, clean, fetch, parse_pub_month, to_float, to_int

CATEGORY = "001001003"  # 국내도서 > IT 모바일
BASE = "https://www.yes24.com"
LIST_URL = BASE + "/Product/Category/BestSeller?categoryNumber={cat}&pageNumber={page}&pageSize={size}"


def collect(limit: int = 50) -> list[Book]:
    books: list[Book] = []
    page, size = 1, 40
    while len(books) < limit and page <= 5:
        raw = fetch(LIST_URL.format(cat=CATEGORY, page=page, size=size), referer=BASE)
        doc = html.fromstring(raw.decode("utf-8", errors="replace"))
        items = doc.xpath('//ul[@id="yesBestList"]/li[@data-goods-no]')
        if not items:
            break
        for li in items:
            b = _parse(li)
            if b and all(x.item_id != b.item_id for x in books):
                books.append(b)
        page += 1
    books.sort(key=lambda b: b.rank)
    return books[:limit]


def _first(node, xp: str) -> str:
    r = node.xpath(xp)
    if not r:
        return ""
    return clean(r[0] if isinstance(r[0], str) else r[0].text_content())


def _parse(li) -> Book | None:
    rank = to_int(_first(li, './/em[contains(@class,"ico") and contains(@class,"rank")]'))
    title = _first(li, './/a[@class="gd_name"]')
    if not rank or not title:
        return None
    gid = li.get("data-goods-no", "")
    authors = ", ".join(clean(a.text_content()) for a in li.xpath('.//span[contains(@class,"info_auth")]/a'))
    sale = li.xpath('.//div[contains(@class,"info_price")]//strong[contains(@class,"txt_num")]//em')
    orig = li.xpath('.//div[contains(@class,"info_price")]//span[contains(@class,"dash")]//em')
    sale_price = to_int(sale[0].text_content()) if sale else None
    price = to_int(orig[0].text_content()) if orig else sale_price
    reviews = _first(li, './/span[@class="rating_rvCount"]//em[contains(@class,"txC_blue")]')
    tags = [clean(t.text_content()).lstrip("#") for t in li.xpath('.//div[contains(@class,"info_tag")]//a')]
    img = li.xpath('.//img[contains(@class,"lazy")]/@data-original')
    return Book(
        store="yes24",
        rank=rank,
        title=title,
        subtitle=_first(li, './/span[@class="gd_nameE"]'),
        authors=authors,
        publisher=_first(li, './/span[contains(@class,"info_pub")]'),
        pub_month=parse_pub_month(_first(li, './/span[contains(@class,"info_date")]')),
        price=price,
        sale_price=sale_price,
        rating=to_float(_first(li, './/span[@class="rating_grade"]//em')),
        reviews=to_int(reviews),
        sales_point=to_int(re.sub(r"판매지수", "", _first(li, './/span[@class="saleNum"]'))),
        tags=[t for t in tags if t][:10],
        url=f"{BASE}/product/goods/{gid}",
        cover=img[0] if img else "",
        item_id=gid,
    )
