"""외부 데이터 수집: OpenAlex(논문), Hacker News, 알라딘(국내·외국도서, 세일즈포인트 포함),
잠재 저자용 브런치(작가·구독자)·인프런(강사·수강생)·유튜브(YOUTUBE_API_KEY가 있을 때만).

모든 응답은 data/radar/cache/<날짜>/ 에 저장해 같은 날 다시 실행하면 재요청하지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

from lxml import html

from trend.collectors.common import clean, fetch, parse_pub_month

ROOT = Path(__file__).resolve().parent.parent
CACHE_ROOT = ROOT / "data" / "radar" / "cache"
OA_KEY = os.environ.get("OPENALEX_API_KEY", "").strip()
YT_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}

_last: dict[str, float] = {}
GAP = {"openalex": 1.2, "hn": 0.2, "aladin": 1.0, "brunch": 0.6, "inflearn": 0.6, "youtube": 0.2}


class Src:
    def __init__(self, today: date):
        self.today = today
        self.cache = CACHE_ROOT / today.isoformat()
        self.cache.mkdir(parents=True, exist_ok=True)
        self.errors: list[str] = []

    # ── 공통 ──
    def _get(self, kind: str, url: str, headers: dict | None = None, cache_url: str | None = None) -> bytes | None:
        key = self.cache / (kind + "-" + hashlib.md5((cache_url or url).encode()).hexdigest()[:20])
        if key.exists():
            return key.read_bytes()
        wait = GAP[kind] - (time.time() - _last.get(kind, 0))
        if wait > 0:
            time.sleep(wait)
        _last[kind] = time.time()
        try:
            if headers:
                import urllib.request
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=30) as r:
                    data = r.read()
            else:
                data = fetch(url, retries=2, timeout=30)
        except Exception as e:  # noqa: BLE001
            msg = f"{kind}: {e}"
            for k in (OA_KEY, YT_KEY):
                if k:
                    msg = msg.replace(k, "KEY")
            self.errors.append(msg[:200])
            return None
        key.write_bytes(data)
        return data

    def _json(self, kind: str, url: str, headers: dict | None = None, cache_url: str | None = None) -> dict | None:
        raw = self._get(kind, url, headers, cache_url)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            self.errors.append(f"{kind}: JSON 아님 {url[:80]}")
            return None

    def d(self, days: int) -> str:
        return (self.today - timedelta(days=days)).isoformat()

    # ── OpenAlex ──
    # 키 없이 쓰면 같은 IP가 하루 약 100회를 나눠 쓴다. OPENALEX_API_KEY(무료 발급)를 두면 넉넉해진다.
    def _oa(self, q: dict) -> dict | None:
        if OA_KEY:
            q = q | {"api_key": OA_KEY}
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(q)
        return self._json("openalex", url, cache_url=url.replace(OA_KEY, "KEY") if OA_KEY else None)

    def oa_years(self, query: str | None) -> dict[int, int]:
        """연도별 논문 수(올해·작년·재작년). query 없으면 전체 논문 수(정규화 기준)."""
        f = f"from_publication_date:{self.today.year - 2}-01-01,to_publication_date:{self.today.isoformat()}"
        if query:
            f = f"title_and_abstract.search:{query}," + f
        d = self._oa({"filter": f, "group_by": "publication_year"})
        return {int(g["key"]): g["count"] for g in (d or {}).get("group_by", []) if g["key"].isdigit()}

    def oa_kr_authors(self, query: str, n: int = 6) -> list[dict]:
        f = (f"title_and_abstract.search:{query},from_publication_date:{self.d(730)},"
             "authorships.institutions.country_code:KR,authors_count:<16")
        d = self._oa({"filter": f, "group_by": "authorships.author.id"})
        out = []
        for g in (d or {}).get("group_by", [])[:n]:
            aid = g["key"].rsplit("/", 1)[-1]
            out.append({"name": g.get("key_display_name") or aid, "works": g["count"],
                        "url": f"https://openalex.org/authors/{aid}"})
        return out

    # ── Hacker News ──
    def hn_count(self, query: str, start_days: int, end_days: int) -> int | None:
        a = int(time.time()) - start_days * 86400
        b = int(time.time()) - end_days * 86400
        q = {"query": query, "tags": "story", "restrictSearchableAttributes": "title",
             "numericFilters": f"created_at_i>{a},created_at_i<={b},points>=10", "hitsPerPage": "0",
             "typoTolerance": "false"}
        d = self._json("hn", "https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(q))
        return d.get("nbHits") if d else None

    def hn_top(self, days: int = 30, n: int = 15) -> list[dict]:
        a = int(time.time()) - days * 86400
        q = {"tags": "story", "numericFilters": f"created_at_i>{a},points>=300", "hitsPerPage": "60"}
        d = self._json("hn", "https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(q))
        hits = sorted((d or {}).get("hits", []), key=lambda h: -(h.get("points") or 0))[:n]
        return [{"title": h["title"], "points": h["points"], "comments": h.get("num_comments") or 0,
                 "url": f"https://news.ycombinator.com/item?id={h['objectID']}",
                 "date": (h.get("created_at") or "")[:10]} for h in hits]

    # ── 알라딘 ──
    def aladin(self, keyword: str, foreign: bool = False) -> dict:
        target = "Foreign" if foreign else "Book"
        url = ("https://www.aladin.co.kr/search/wsearchresult.aspx?" +
               urllib.parse.urlencode({"SearchTarget": target, "KeyWord": keyword, "SortOrder": "2", "ViewRowCount": "50"}))
        raw = self._get("aladin", url)
        res = {"total": None, "books": [], "url": url}
        if raw is None:
            return res
        doc = html.fromstring(raw.decode("utf-8", errors="replace"))
        m = re.search(r"총\s*([\d,]+)\s*건", doc.text_content())
        res["total"] = int(m.group(1).replace(",", "")) if m else 0
        for box in doc.xpath('//div[contains(@class,"ss_book_box")]'):
            b = _aladin_book(box)
            if b:
                res["books"].append(b)
        return res


    # ── 브런치: 주제 글을 쓴 작가 ──
    def brunch_articles(self, keyword: str, n: int = 80) -> list[dict]:
        url = ("https://api.brunch.co.kr/v1/search/article?" +
               urllib.parse.urlencode({"q": keyword, "page": 1, "pageSize": n, "highlighter": "n", "escape": "y", "sortBy": "accu"}))
        d = self._json("brunch", url, UA)
        out = []
        for a in ((d or {}).get("data") or {}).get("list") or []:
            pid = a.get("profileId")
            if not pid or not a.get("title"):
                continue
            out.append({"pid": pid, "name": (a.get("profile") or {}).get("userName") or pid, "title": clean(a["title"]),
                        "summary": clean(a.get("contentSummary") or "")[:200], "no": a.get("no"),
                        "date": date.fromtimestamp((a.get("publishTimestamp") or 0) / 1000).isoformat()})
        return out

    def brunch_profile(self, pid: str) -> dict | None:
        d = self._json("brunch", f"https://api.brunch.co.kr/v1/profile/@{urllib.parse.quote(pid)}", UA)
        p = (d or {}).get("data")
        if not p:
            return None
        return {"name": p.get("userName") or pid, "followers": p.get("followerCount") or 0,
                "articles": p.get("articleCount") or 0, "magazines": p.get("magazineCount") or 0,
                "desc": _scrub(p.get("description") or ""), "detail": _scrub(p.get("descriptionDetail") or "")}

    # ── 인프런: 주제 강의를 연 강사 ──
    def inflearn(self, keyword: str, n: int = 30) -> list[dict]:
        url = ("https://course-api.inflearn.com/client/api/v2/courses/search?" +
               urllib.parse.urlencode({"keyword": keyword, "page_number": 1, "pageSize": n, "types": "ONLINE",
                                       "sort": "POPULAR", "lang": "ko"}))
        d = self._json("inflearn", url, UA)
        out = []
        for it in ((d or {}).get("data") or {}).get("items") or []:
            c, ins = it.get("course") or {}, it.get("instructor") or {}
            if not ins.get("id") or not c.get("title"):
                continue
            out.append({"iid": ins["id"], "name": clean(ins.get("name") or ""), "title": clean(c["title"]),
                        "summary": clean(c.get("description") or "")[:200], "students": c.get("studentCount") or 0,
                        "date": (c.get("publishedAt") or "")[:10], "slug": c.get("slug") or str(c.get("id"))})
        return out

    # ── 유튜브(선택): YOUTUBE_API_KEY가 있을 때만. 주제당 약 101 할당량(하루 무료 10,000) ──
    def youtube(self, keyword: str) -> list[dict]:
        if not YT_KEY:
            return []
        q = {"part": "snippet", "type": "video", "q": keyword, "regionCode": "KR", "relevanceLanguage": "ko",
             "maxResults": 25, "publishedAfter": f"{self.d(365)}T00:00:00Z"}
        url = "https://www.googleapis.com/youtube/v3/search?" + urllib.parse.urlencode(q)
        d = self._json("youtube", url + "&key=" + YT_KEY, cache_url=url)
        vids = (d or {}).get("items") or []
        ids = list(dict.fromkeys(v["snippet"]["channelId"] for v in vids if v.get("snippet")))[:50]
        if not ids:
            return []
        url = "https://www.googleapis.com/youtube/v3/channels?" + urllib.parse.urlencode({"part": "snippet,statistics", "id": ",".join(ids)})
        ch = {c["id"]: c for c in ((self._json("youtube", url + "&key=" + YT_KEY, cache_url=url) or {}).get("items") or [])}
        out = []
        for v in vids:
            s, c = v.get("snippet") or {}, ch.get((v.get("snippet") or {}).get("channelId"))
            if not c:
                continue
            st = c.get("statistics") or {}
            out.append({"cid": c["id"], "name": clean(c["snippet"].get("title") or ""), "title": clean(s.get("title") or ""),
                        "summary": clean(s.get("description") or "")[:200], "date": (s.get("publishedAt") or "")[:10],
                        "subs": int(st.get("subscriberCount") or 0), "vid": (v.get("id") or {}).get("videoId"),
                        "desc": _scrub(c["snippet"].get("description") or "")})
        return out


def _scrub(s: str) -> str:
    """연락처(메일·전화·카톡 ID)는 저장하지 않는다."""
    s = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "", s)
    s = re.sub(r"\d{2,4}[-.\s]\d{3,4}[-.\s]\d{4}", "", s)
    s = re.sub(r"(카톡|카카오톡|오픈채팅|문의|연락)[^\n]*", "", s)
    return clean(s)[:400]


def _aladin_book(box) -> dict | None:
    t = box.xpath('.//a[@class="bo3"]')
    if not t:
        return None
    info = next((li for li in box.xpath('.//div[@class="ss_book_list"][1]/ul/li')
                 if "|" in li.text_content() and re.search(r"\((지은이|옮긴이|엮은이|글|감수)", li.text_content())), None)
    people, publisher, pub = [], "", None
    if info is not None:
        parts = [clean(p) for p in info.text_content().split("|")]
        people = _people(parts[0])
        publisher = parts[1] if len(parts) > 1 else ""
        pub = parse_pub_month(parts[-1])
    href = t[0].get("href", "")
    sub = box.xpath('.//span[@class="ss_f_g2"]')
    sp = box.xpath('.//span[@class="sales_point"]')
    return {"title": clean(t[0].text_content()), "sub": clean(sub[0].text_content()).lstrip("- ").strip() if sub else "",
            "people": people, "publisher": publisher, "pub": pub, "url": href,
            "sales": int(re.sub(r"[^\d]", "", sp[0].text_content()) or 0) if sp else 0}


def _people(s: str) -> list[dict]:
    out = []
    for names, role in re.findall(r"([^()]+?)\s*\(([^)]+)\)", s):
        for n in names.split(","):
            n = clean(n).strip("·, ")
            if n and n not in ("외",) and len(n) < 40:
                out.append({"name": re.sub(r"\s*외\s*\d*명?$", "", n), "role": role})
    return out
