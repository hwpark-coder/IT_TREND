"""주제별 신호 수집 → 점수 계산 → 저자 후보 정리.

점수(0~100, 주제끼리 비교한 백분위)
  화제성   논문 비중 증가율(OpenAlex) + HN 언급량·증가율 + GitHub 신규 저장소(개발·AI)
  해외 출간 알라딘 외국도서 판매량 상위 50권 중 최근 18개월 신간 수
  국내 공백 100 − 알라딘 국내도서 판매량 상위 50권 중 최근 18개월 신간 수의 백분위
  기회 점수 = 화제성 45% + 해외 출간 25% + 국내 공백 30%
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import date

from .sources import OA_KEY, Src
from .topics import FIELDS, TOPICS, openalex_query

EXAM = re.compile(r"공무원|기사|자격증|모의고사|기출|수험|문제집|자습서|평가문제|검정|교과서|\d{4}년용|컴활|ITQ")
W = {"heat": 0.45, "overseas": 0.25, "gap": 0.30}
RESEARCHER_TOPICS_NO_KEY = 15  # 키 없이 돌릴 때 연구자 검색은 기회 점수 상위 몇 개만


def _months(today: date, ym: str | None) -> int | None:
    if not ym:
        return None
    y, m = map(int, ym.split("-"))
    return (today.year - y) * 12 + today.month - m


def _books(res: dict, today: date) -> tuple[list[dict], int]:
    """시험·수험서를 뺀 목록과, 그중 최근 18개월(예약판매 3개월 포함) 신간 수."""
    out, seen = [], set()
    for b in res["books"]:
        if EXAM.search(b["title"]):
            continue
        base = re.sub(r"\[[^\]]*\]|\((큰글자|큰글씨|개정|특별|리커버)[^)]*\)|\s+", "", b["title"])[:30]
        if base in seen:  # 큰글자도서·리커버판 등 같은 책 중복 제거
            continue
        seen.add(base)
        age = _months(today, b["pub"])
        b = b | {"age": age, "translated": any(p["role"] == "옮긴이" for p in b["people"]),
                 "recent": age is not None and -3 <= age <= 18}
        out.append(b)
    return out, sum(b["recent"] for b in out)


def _pct(vals: dict[str, float | None]) -> dict[str, float | None]:
    xs = sorted(v for v in vals.values() if v is not None)
    if not xs:
        return {k: None for k in vals}
    out = {}
    for k, v in vals.items():
        if v is None:
            out[k] = None
        else:
            lo = sum(x < v for x in xs)
            eq = sum(x == v for x in xs)
            out[k] = round(100 * (lo + 0.5 * eq) / len(xs), 1)
    return out


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def collect(today: date, log=print) -> dict:
    src = Src(today)
    y = today.year if today.month >= 7 else today.year - 1
    ctrl = src.oa_years(None)
    rows = []
    for i, t in enumerate(TOPICS, 1):
        log(f"  [{i}/{len(TOPICS)}] {FIELDS[t['field']]} · {t['name']}")
        r = {k: t[k] for k in ("id", "field", "name", "ko", "foreign", "en")}
        oa = src.oa_years(openalex_query(t))
        if oa.get(y) and oa.get(y - 1) and ctrl.get(y) and ctrl.get(y - 1):
            r["papers"] = oa[y]
            r["papers_prev"] = oa[y - 1]
            r["paper_growth"] = round((oa[y] / ctrl[y]) / (oa[y - 1] / ctrl[y - 1]), 3)
        r["paper_year"] = y
        r["hn"] = src.hn_count(t["hn"], 90, 0)
        r["hn_prev"] = src.hn_count(t["hn"], 180, 90)
        if r["hn"] is not None and r["hn_prev"] is not None:
            r["hn_growth"] = round((r["hn"] + 3) / (r["hn_prev"] + 3), 3)
        if t["gh"]:
            r["gh_repos"] = src.gh_topic_count(t["gh"])
        dom = src.aladin(t["ko"])
        fo = src.aladin(t["foreign"], foreign=True)
        r["kr_books"], r["kr_recent"] = _books(dom, today)
        r["kr_total"], r["kr_url"] = dom["total"], dom["url"].replace("ViewRowCount=50", "ViewRowCount=25")
        fbooks, r["fo_recent"] = _books(fo, today)
        r["fo_books"] = [b for b in fbooks if b["recent"]][:6]
        r["fo_total"], r["fo_url"] = fo["total"], fo["url"].replace("ViewRowCount=50", "ViewRowCount=25")
        if dom["total"] is None:
            r["kr_recent"] = None
        if fo["total"] is None:
            r["fo_recent"] = None
        r["devs"] = src.gh_kr_devs(t["bio"]) if t["bio"] else []
        rows.append(r)

    _score(rows)
    rows.sort(key=lambda r: -(r["score"] or 0))

    # 한국 연구자: OpenAlex 하루 한도 때문에 키가 없으면 상위 주제만
    for n, r in enumerate(rows):
        if OA_KEY or n < RESEARCHER_TOPICS_NO_KEY:
            t = next(x for x in TOPICS if x["id"] == r["id"])
            r["researchers"] = src.oa_kr_authors(openalex_query(t))
        else:
            r["researchers"] = None
        _authors(r)
        r["why"] = _why(r)

    signals = {"repos": src.gh_new_repos(), "hn": src.hn_top()}
    for s in signals["repos"]:
        s["match"] = _match(s["name"] + " " + s["desc"] + " " + " ".join(s["topics"]))
    for s in signals["hn"]:
        s["match"] = _match(s["title"])

    return {"date": today.isoformat(), "fields": FIELDS, "weights": W, "topics": rows, "signals": signals,
            "errors": src.errors[:30], "has_oa_key": bool(OA_KEY)}


def _score(rows: list[dict]) -> None:
    def col(k, f=lambda v: v):
        return {r["id"]: (f(r[k]) if r.get(k) is not None else None) for r in rows}
    p_growth = _pct(col("paper_growth"))
    p_hn = _pct(col("hn", lambda v: math.log1p(v)))
    p_hng = _pct(col("hn_growth"))
    p_gh = _pct(col("gh_repos", lambda v: math.log1p(v)))
    p_fo = _pct(col("fo_recent"))
    p_kr = _pct(col("kr_recent"))
    for r in rows:
        k = r["id"]
        r["heat"] = _mean([p_growth[k], p_hn[k], p_hng[k], p_gh[k]])
        r["overseas"] = p_fo[k]
        r["gap"] = None if p_kr[k] is None else round(100 - p_kr[k], 1)
        parts = [(W["heat"], r["heat"]), (W["overseas"], r["overseas"]), (W["gap"], r["gap"])]
        tw = sum(w for w, v in parts if v is not None)
        r["score"] = round(sum(w * v for w, v in parts if v is not None) / tw, 1) if tw else None
        h, g = r["heat"] or 0, r["gap"] or 0
        r["zone"] = "기회" if h >= 50 and g >= 50 else "경쟁" if h >= 50 else "잠재" if g >= 50 else "정체"


def _authors(r: dict) -> None:
    """국내 저자(번역서가 아닌 책의 지은이)와 역자를 모은다. 한빛 계열 출판사 책이면 표시."""
    authors, translators = defaultdict(list), defaultdict(list)
    for b in r["kr_books"]:
        for p in b["people"]:
            role = p["role"]
            if role == "옮긴이":
                translators[p["name"]].append(b)
            elif not b["translated"] and role in ("지은이", "글", "엮은이"):
                authors[p["name"]].append(b)
    solo = lambda bs: min(sum(p["role"] != "옮긴이" for p in b["people"]) for b in bs)

    def pack(d):
        out = []
        for name, bs in d.items():
            if len(name) > 12 or re.search(r"연구소|편집부|위원회|협회|팀|재단|센터|조사실|연구원|출판|콘텐츠|컨텐츠|기획실|그룹", name):
                continue  # 단체명 제외
            latest = min(bs, key=lambda b: b["age"] if b["age"] is not None else 999)
            out.append({"name": name, "books": len(bs), "latest": latest["title"], "pub": latest["pub"],
                        "publisher": latest["publisher"], "url": latest["url"],
                        "hanbit": any("한빛" in b["publisher"] for b in bs), "_co": solo(bs)})
        # 관련 저서가 많을수록, 공저자가 적을수록, 최근일수록 앞
        out.sort(key=lambda a: (-a["books"], a["_co"], -(int((a["pub"] or "0-0").replace("-", "")))))
        for a in out:
            a.pop("_co")
        return out[:8]

    r["kr_authors"] = pack(authors)
    r["translators"] = pack(translators)
    # 화면용 국내 경쟁서: 최근 신간 위주로 8권
    r["kr_books"] = sorted(r["kr_books"], key=lambda b: (not b["recent"], b["age"] if b["age"] is not None else 999))[:8]
    for b in r["kr_books"]:
        b["people"] = ", ".join(f"{p['name']}({p['role']})" for p in b["people"][:4])
    for b in r["fo_books"]:
        b["people"] = ", ".join(p["name"] for p in b["people"][:3])


def _why(r: dict) -> list[str]:
    out = []
    g = r.get("paper_growth")
    if g:
        d = round((g - 1) * 100)
        out.append(f"{r['paper_year']}년 관련 논문 {r['papers']:,}편, 전체 논문 대비 비중이 전년보다 {abs(d)}% {'늘었어요' if d >= 0 else '줄었어요'}")
    if r.get("hn") is not None:
        d = round((r["hn_growth"] - 1) * 100)
        out.append(f"Hacker News 최근 90일 화제 글 {r['hn']}건 (직전 90일 {r['hn_prev']}건, {'+' if d >= 0 else ''}{d}%)")
    if r.get("gh_repos") is not None:
        out.append(f"최근 90일 새로 생긴 GitHub 저장소(별 20개 이상) {r['gh_repos']:,}개")
    if r.get("fo_recent") is not None:
        out.append(f"해외 판매 상위 50권 중 최근 18개월 신간 {r['fo_recent']}권")
    if r.get("kr_recent") is not None:
        out.append(f"국내 판매 상위 50권 중 최근 18개월 신간 {r['kr_recent']}권")
    return out


def _match(text: str) -> list[str]:
    t = text.lower()
    hits = []
    for x in TOPICS:
        keys = [x["hn"].lower()] + ([x["gh"].replace("-", " ")] if x["gh"] else [])
        if any(re.search(r"\b" + re.escape(k) + r"\b", t) for k in keys if len(k) >= 3):
            hits.append(x["id"])
    return hits[:3]
