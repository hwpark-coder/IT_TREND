"""외부 데이터 수집: OpenAlex(논문), Hacker News, GitHub, 알라딘(국내·외국도서).

모든 응답은 data/radar/cache/<날짜>/ 에 저장해 같은 날 다시 실행하면 재요청하지 않는다.
GitHub은 비로그인 검색이 분당 10회라 천천히 돈다. 환경변수 GITHUB_TOKEN이 있으면 빨라진다.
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
GH_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
OA_KEY = os.environ.get("OPENALEX_API_KEY", "").strip()

_last: dict[str, float] = {}
GAP = {"openalex": 1.2, "hn": 0.2, "github": 2.2 if GH_TOKEN else 6.5, "aladin": 1.0}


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
            self.errors.append((msg.replace(OA_KEY, "KEY") if OA_KEY else msg)[:200])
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

    # ── GitHub ──
    def _gh(self, path: str, q: dict) -> dict | None:
        h = {"User-Agent": "planning-radar", "Accept": "application/vnd.github+json"}
        if GH_TOKEN:
            h["Authorization"] = f"Bearer {GH_TOKEN}"
        return self._json("github", "https://api.github.com/" + path + "?" + urllib.parse.urlencode(q), h)

    def gh_topic_count(self, topic: str) -> int | None:
        d = self._gh("search/repositories", {"q": f"topic:{topic} created:>={self.d(90)} stars:>=20", "per_page": "1"})
        return d.get("total_count") if d else None

    def gh_kr_devs(self, bio_kw: str, n: int = 6) -> list[dict]:
        d = self._gh("search/users", {"q": f'"{bio_kw}" in:bio location:Korea', "sort": "followers", "per_page": str(n)})
        return [{"name": u["login"], "url": u["html_url"]} for u in (d or {}).get("items", [])]

    def gh_new_repos(self, n: int = 15) -> list[dict]:
        d = self._gh("search/repositories", {"q": f"created:>={self.d(45)} stars:>=800", "sort": "stars", "per_page": "60"})
        out = []
        for r in (d or {}).get("items", []):
            # 별만 부풀린 저장소 거르기: 설명이 없거나 포크가 지나치게 적은 것 제외
            if not r.get("description") or r["forks_count"] < r["stargazers_count"] * 0.05:
                continue
            out.append({"name": r["full_name"], "desc": r["description"][:160], "stars": r["stargazers_count"],
                        "lang": r.get("language") or "", "topics": r.get("topics", [])[:6], "url": r["html_url"],
                        "created": r["created_at"][:10]})
        return out[:n]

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
    return {"title": clean(t[0].text_content()), "people": people, "publisher": publisher, "pub": pub, "url": href}


def _people(s: str) -> list[dict]:
    out = []
    for names, role in re.findall(r"([^()]+?)\s*\(([^)]+)\)", s):
        for n in names.split(","):
            n = clean(n).strip("·, ")
            if n and n not in ("외",) and len(n) < 40:
                out.append({"name": re.sub(r"\s*외\s*\d*명?$", "", n), "role": role})
    return out
