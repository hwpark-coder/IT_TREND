"""알라딘 컴퓨터/모바일 주간 베스트셀러 수집 (HTML 파싱)."""
from __future__ import annotations

import re

from lxml import html

from .common import Book, clean, fetch, parse_pub_month, to_float, to_int

CID = "351"  # 국내도서 > 컴퓨터/모바일
BASE = "https://www.aladin.co.kr"
LIST_URL = BASE + "/shop/common/wbest.aspx?BestType=Bestseller&BranchType=1&CID={cid}&page={page}&cnt=50&SortOrder=1"


def collect(limit: int = 50) -> list[Book]:
    books: list[Book] = []
    page = 1
    while len(books) < limit and page <= 4:
        raw = fetch(LIST_URL.format(cid=CID, page=page), referer=BASE)
        doc = html.fromstring(raw.decode("utf-8", errors="replace"))
        boxes = doc.xpath('//div[contains(@class,"ss_book_box")]')
        if not boxes:
            break
        for box in boxes:
            b = _parse(box)
            if b and all(x.item_id != b.item_id for x in books):
                books.append(b)
        page += 1
    books.sort(key=lambda b: b.rank)
    return books[:limit]


def _parse(box) -> Book | None:
    item_id = box.get("itemid", "")
    rank_txt = box.xpath('.//td[@width="25"]//div')
    rank = to_int(rank_txt[0].text_content()) if rank_txt else None
    t = box.xpath('.//a[@class="bo3"]')
    if not rank or not t:
        return None
    lis = box.xpath('.//div[@class="ss_book_list"][1]/ul/li')
    # 제목 줄 다음이 저자|출판사|출간월, 그다음 가격, 평점 줄
    info_li = next((li for li in lis if "|" in li.text_content() and li.xpath('.//a[contains(@href,"AuthorSearch")]')), None)
    authors, publisher, pub = "", "", None
    if info_li is not None:
        authors = ", ".join(clean(a.text_content()) for a in info_li.xpath('.//a[contains(@href,"AuthorSearch")]'))
        pubs = info_li.xpath('.//a[contains(@href,"PublisherSearch")]')
        publisher = clean(pubs[0].text_content()) if pubs else ""
        pub = parse_pub_month(info_li.text_content().split("|")[-1])
    price_li = next((li for li in lis if "원" in li.text_content() and ("할인" in li.text_content() or "→" in li.text_content())), None)
    price = sale_price = None
    if price_li is not None:
        nums = re.findall(r"([\d,]+)원", price_li.text_content())
        if nums:
            price = to_int(nums[0])
            sale_price = to_int(nums[1]) if len(nums) > 1 else price
    star = box.xpath('.//span[@class="star_score"]')
    sp = box.xpath('.//span[@class="sales_point"]')
    rv = box.xpath('.//a[contains(@href,"CommentReview")]')
    cover = box.xpath('.//img[contains(@class,"front_cover")]/@src')
    sub = box.xpath('.//span[@class="ss_f_g2"]')
    return Book(
        store="aladin",
        rank=rank,
        title=clean(t[0].text_content()),
        subtitle=clean(sub[0].text_content()).lstrip("- ").strip() if sub else "",
        authors=authors,
        publisher=publisher,
        pub_month=pub,
        price=price,
        sale_price=sale_price,
        rating=to_float(star[0].text_content()) if star else None,
        reviews=to_int(rv[0].text_content()) if rv else None,
        sales_point=to_int(sp[0].text_content()) if sp else None,
        url=f"{BASE}/shop/wproduct.aspx?ItemId={item_id}",
        cover=cover[0] if cover else "",
        item_id=item_id,
    )
