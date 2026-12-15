"""주제별 신호 수집 → 점수 계산 → 저자 후보 정리. 대상은 바이브코더·직장인 등 일반 독자.

점수(0~100, 주제끼리 비교한 백분위)
  국내 수요  알라딘에서 그 주제 책들이 얼마나 팔리는지(관련 책 세일즈포인트 합)
  상승세    최근 12개월 신간이 판매를 차지하는 비중 + IT 베스트셀러 진입 권수(트렌드 트래커 데이터)
            + Hacker News 화제 증가율 + 논문 비중 증가율(인문·과학·경영)
  진입 여지  최근 18개월 신간 1권당 수요. 수요에 비해 새 책이 적을수록 높다
  해외 출간  알라딘 외국도서 최근 18개월 신간 수
  기회 점수 = 수요 35% + 상승세 35% + 진입 여지 20% + 해외 출간 10%
"""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from .sources import OA_KEY, Src
from .topics import FIELDS, TOPICS, openalex_query

ROOT = Path(__file__).resolve().parent.parent
EXAM = re.compile(r"공무원\s?(시험|합격)|기사\s?(필기|실기)|자격증|모의고사|기출|수험|문제집|자습서|평가문제|검정|교과서|\d{4}년용|컴활|ITQ|컴퓨터활용능력|시나공|이기적|산업기사|정보처리|정보보안기사|필기|실기")
AI_RE = re.compile(r"AI|인공지능|GPT|LLM|에이전트|클로드|제미나이|코딩|자동화|노코드|프롬프트|파이썬|생성형", re.I)
W = {"demand": 0.35, "momentum": 0.35, "room": 0.20, "overseas": 0.10}
MOM_W = {"recent_share": 0.4, "best": 0.3, "hn": 0.15, "paper": 0.15}
RESEARCHER_TOPICS_NO_KEY = 15


def _months(today: date, ym: str | None) -> int | None:
    if not ym:
        return None
    y, m = map(int, ym.split("-"))
    return (today.year - y) * 12 + today.month - m


def _books(res: dict, today: date, pat: re.Pattern | None) -> list[dict]:
    """수험서·중복판을 빼고, pat이 있으면 제목·부제에 주제어가 있는 책만 남긴다."""
    out, seen = [], set()
    for b in res["books"]:
        text = b["title"] + " " + b.get("sub", "")
        if EXAM.search(text) or (pat and not pat.search(text)):
            continue
        base = re.sub(r"\[[^\]]*\]|\((큰글자|큰글씨|개정|특별|리커버)[^)]*\)|\s+", "", b["title"])[:30]
        if base in seen:
            continue
        seen.add(base)
        age = _months(today, b["pub"])
        out.append(b | {"age": age, "translated": any(p["role"] == "옮긴이" for p in b["people"]),
                        "recent": age is not None and -3 <= age <= 18, "fresh": age is not None and -3 <= age <= 12})
    return out


def _pct(vals: dict[str, float | None]) -> dict[str, float | None]:
    xs = sorted(v for v in vals.values() if v is not None)
    out = {}
    for k, v in vals.items():
        if v is None or not xs:
            out[k] = None
        else:
            out[k] = round(100 * (sum(x < v for x in xs) + 0.5 * sum(x == v for x in xs)) / len(xs), 1)
    return out


def _wmean(pairs):
    pairs = [(w, v) for w, v in pairs if v is not None]
    tw = sum(w for w, _ in pairs)
    return round(sum(w * v for w, v in pairs) / tw, 1) if tw else None


def _bestsellers(today: date) -> tuple[str | None, list[dict]]:
    """트렌드 트래커가 모은 3대 서점 IT 베스트셀러(기준일 이전 가장 최근 것)."""
    snaps = sorted(p for p in (ROOT / "data" / "snapshots").glob("20*.json") if p.stem <= today.isoformat())
    if not snaps:
        return None, []
    d = json.loads(snaps[-1].read_text(encoding="utf-8"))
    best: dict[str, dict] = {}
    for store, books in d["stores"].items():
        for b in books:
            k = re.sub(r"\s+", "", b["title"])[:24]
            if k not in best or b["rank"] < best[k]["rank"]:
                best[k] = {"title": b["title"], "sub": b.get("subtitle", ""), "rank": b["rank"], "store": store,
                           "url": b.get("url", ""), "publisher": b.get("publisher", ""), "authors": b.get("authors", "")}
    return snaps[-1].stem, sorted(best.values(), key=lambda b: b["rank"])


def _best_match(t: dict, b: dict) -> bool:
    text = b["title"] + " " + b["sub"]
    return bool(re.search(t["match"], text, re.I)) and bool(AI_RE.search(text)) and not EXAM.search(text)


def collect(today: date, log=print) -> dict:
    src = Src(today)
    y = today.year if today.month >= 7 else today.year - 1
    best_date, best = _bestsellers(today)
    ctrl = src.oa_years(None) if any(t.get("en") for t in TOPICS) else {}
    rows = []
    for i, t in enumerate(TOPICS, 1):
        log(f"  [{i}/{len(TOPICS)}] {FIELDS[t['field']]} · {t['name']}")
        pat = re.compile(t["match"], re.I)
        r = {k: t[k] for k in ("id", "field", "name", "ko", "foreign")}
        q = openalex_query(t)
        if q:
            oa = src.oa_years(q)
            if oa.get(y) and oa.get(y - 1) and ctrl.get(y) and ctrl.get(y - 1):
                r["papers"], r["papers_prev"] = oa[y], oa[y - 1]
                r["paper_growth"] = round((oa[y] / ctrl[y]) / (oa[y - 1] / ctrl[y - 1]), 3)
        r["paper_year"] = y
        r["hn"] = src.hn_count(t["hn"], 90, 0)
        r["hn_prev"] = src.hn_count(t["hn"], 180, 90)
        if r["hn"] is not None and r["hn_prev"] is not None:
            r["hn_growth"] = round((r["hn"] + 3) / (r["hn_prev"] + 3), 3)

        dom = src.aladin(t["ko"])
        books = _books(dom, today, pat)[:30]
        r["kr_total"], r["kr_url"] = dom["total"], dom["url"].replace("ViewRowCount=50", "ViewRowCount=25")
        if dom["total"] is not None:
            r["demand_raw"] = sum(b["sales"] for b in books)
            r["kr_count"] = len(books)
            r["kr_recent"] = sum(b["recent"] for b in books)
            fresh = sum(b["sales"] for b in books if b["fresh"])
            r["recent_share"] = round(fresh / r["demand_raw"], 3) if r["demand_raw"] else 0
            r["room_raw"] = round(r["demand_raw"] / (r["kr_recent"] + 1))
        r["kr_books"] = books
        r["best"] = [b for b in best if _best_match(t, b)][:8]
        r["best_n"] = len(r["best"]) if best else None

        fo = src.aladin(t["foreign"], foreign=True)
        fbooks = _books(fo, today, None)
        r["fo_recent"] = sum(b["recent"] for b in fbooks) if fo["total"] is not None else None
        r["fo_books"] = [b for b in fbooks if b["recent"]][:6]
        r["fo_total"], r["fo_url"] = fo["total"], fo["url"].replace("ViewRowCount=50", "ViewRowCount=25")
        rows.append(r)

    _score(rows)
    rows.sort(key=lambda r: -(r["score"] or 0))

    n_res = 0
    for r in rows:
        t = next(x for x in TOPICS if x["id"] == r["id"])
        q = openalex_query(t)
        if q and (OA_KEY or n_res < RESEARCHER_TOPICS_NO_KEY):
            r["researchers"] = src.oa_kr_authors(q)
            n_res += 1
        else:
            r["researchers"] = [] if not q else None
        _authors(r)
        r["why"] = _why(r, best_date)

    outside = [b for b in best if not EXAM.search(b["title"] + " " + b["sub"])
               and not any(_best_match(t, b) for t in TOPICS)][:15]
    signals = {"hn": src.hn_top(), "outside": outside, "best_date": best_date}
    for s in signals["hn"]:
        s["match"] = [x["id"] for x in TOPICS if re.search(r"\b" + re.escape(x["hn"].lower()) + r"\b", s["title"].lower())][:3]

    return {"date": today.isoformat(), "fields": FIELDS, "weights": W, "topics": rows, "signals": signals,
            "errors": src.errors[:30], "has_oa_key": bool(OA_KEY), "audience": "general"}


def _score(rows: list[dict]) -> None:
    def col(k, f=lambda v: v):
        return {r["id"]: (f(r[k]) if r.get(k) is not None else None) for r in rows}
    p_dem = _pct(col("demand_raw", math.log1p))
    p_share = _pct(col("recent_share"))
    p_best = _pct(col("best_n"))
    p_hn = _pct(col("hn_growth"))
    p_pap = _pct(col("paper_growth"))
    p_room = _pct(col("room_raw", math.log1p))
    p_fo = _pct(col("fo_recent"))
    for r in rows:
        k = r["id"]
        r["demand"] = p_dem[k]
        r["momentum"] = _wmean([(MOM_W["recent_share"], p_share[k]), (MOM_W["best"], p_best[k]),
                                (MOM_W["hn"], p_hn[k]), (MOM_W["paper"], p_pap[k])])
        r["room"] = p_room[k]
        r["overseas"] = p_fo[k]
        r["score"] = _wmean([(W["demand"], r["demand"]), (W["momentum"], r["momentum"]),
                             (W["room"], r["room"]), (W["overseas"], r["overseas"])])
        d, m = r["demand"] or 0, r["momentum"] or 0
        r["zone"] = "기회" if d >= 50 and m >= 50 else "신흥" if m >= 50 else "성숙" if d >= 50 else "비주류"


def _authors(r: dict) -> None:
    """국내 저자(번역서가 아닌 책의 지은이)와 역자. 관련 책 판매가 많은 순. 한빛 계열이면 표시."""
    authors, translators = defaultdict(list), defaultdict(list)
    for b in r["kr_books"]:
        for p in b["people"]:
            if p["role"] == "옮긴이":
                translators[p["name"]].append(b)
            elif not b["translated"] and p["role"] in ("지은이", "글", "엮은이"):
                authors[p["name"]].append(b)

    def pack(d):
        out = []
        for name, bs in d.items():
            if len(name) > 12 or re.search(r"연구소|편집부|위원회|협회|팀|재단|센터|조사실|연구원|출판|콘텐츠|컨텐츠|기획실|그룹", name):
                continue
            top = max(bs, key=lambda b: b["sales"])
            out.append({"name": name, "books": len(bs), "sales": sum(b["sales"] for b in bs), "latest": top["title"],
                        "pub": top["pub"], "publisher": top["publisher"], "url": top["url"],
                        "hanbit": any("한빛" in b["publisher"] for b in bs)})
        out.sort(key=lambda a: -a["sales"])
        return out[:8]

    r["kr_authors"] = pack(authors)
    r["translators"] = pack(translators)
    r["kr_books"] = sorted(r["kr_books"], key=lambda b: -b["sales"])[:8]
    for b in r["kr_books"]:
        b["people"] = ", ".join(f"{p['name']}({p['role']})" for p in b["people"][:4])
    for b in r["fo_books"]:
        b["people"] = ", ".join(p["name"] for p in b["people"][:3])


def _why(r: dict, best_date: str | None) -> list[str]:
    out = []
    if r.get("demand_raw") is not None:
        out.append(f"알라딘 관련 국내서 {r['kr_count']}권의 세일즈포인트 합 {r['demand_raw']:,}")
        out.append(f"그중 최근 12개월 신간이 판매의 {round(r['recent_share'] * 100)}%를 차지해요")
        out.append(f"최근 18개월 신간 {r['kr_recent']}권 → 신간 1권당 세일즈포인트 {r['room_raw']:,}")
    if r.get("best_n") is not None:
        out.append(f"{best_date} 3대 서점 IT 베스트셀러에 관련 책 {r['best_n']}권")
    if r.get("hn") is not None:
        d = round((r["hn_growth"] - 1) * 100)
        out.append(f"Hacker News 최근 90일 화제 글 {r['hn']}건 (직전 90일 {r['hn_prev']}건, {'+' if d >= 0 else ''}{d}%)")
    if r.get("paper_growth"):
        d = round((r["paper_growth"] - 1) * 100)
        out.append(f"{r['paper_year']}년 관련 논문 비중이 전년보다 {abs(d)}% {'늘었어요' if d >= 0 else '줄었어요'}")
    if r.get("fo_recent") is not None:
        out.append(f"해외 판매 상위 50권 중 최근 18개월 신간 {r['fo_recent']}권")
    return out
