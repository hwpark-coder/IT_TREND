"""주제별 신호 수집 → 점수 계산 → 저자 후보 정리. 대상은 바이브코더·직장인 등 일반 독자.

점수(0~100, 주제끼리 비교한 백분위)
  국내 수요  알라딘에서 그 주제 책들이 얼마나 팔리는지(관련 책 세일즈포인트 합)
  상승세    최근 12개월 신간이 판매를 차지하는 비중 + IT 베스트셀러 진입 권수(트렌드 트래커 데이터)
            + Hacker News 화제 증가율 + 논문 비중 증가율(인문·과학·경영)
  진입 여지  최근 18개월 신간 1권당 수요. 수요에 비해 새 책이 적을수록 높다
  해외 출간  알라딘 외국도서 최근 18개월 신간 수
  기회 점수 = 수요 35% + 상승세 35% + 진입 여지 20% + 해외 출간 10%

잠재 저자(아직 이 분야 책이 없는 사람)
  브런치 작가·인프런 강사·유튜버(키가 있을 때) 중 최근 2년 안에 이 주제로 글·강의·영상을 낸 사람을 모은 뒤
  알라딘에서 그 이름으로 AI·IT 책이 나왔는지 확인해, 책이 있으면 뺀다.
  잠재력 = 도달력 40%(구독자·수강생) + 주제 집중 25%(관련 글·강의 수) + 최근성 20% + 긴 호흡 경험 15%(연재·강의 여러 개)
"""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from .sources import OA_KEY, YT_KEY, Src
from .topics import FIELDS, TOPICS, openalex_query

ROOT = Path(__file__).resolve().parent.parent
EXAM = re.compile(r"공무원\s?(시험|합격)|기사\s?(필기|실기)|자격증|모의고사|기출|수험|문제집|자습서|평가문제|검정|교과서|\d{4}년용|컴활|ITQ|컴퓨터활용능력|시나공|이기적|산업기사|정보처리|정보보안기사|필기|실기")
AI_RE = re.compile(r"AI|인공지능|GPT|LLM|에이전트|클로드|제미나이|코딩|자동화|노코드|프롬프트|파이썬|생성형", re.I)
W = {"demand": 0.35, "momentum": 0.35, "room": 0.20, "overseas": 0.10}
MOM_W = {"recent_share": 0.4, "best": 0.3, "hn": 0.15, "paper": 0.15}
RESEARCHER_TOPICS_NO_KEY = 15
PUB_HINT = re.compile(r"저서|출간|저자|지은이|펴냄|공저|『|《|베스트셀러\s?작가")
ORG = re.compile(r"주식회사|㈜|\(주\)|캠퍼스|campus|스튜디오|studio|연구소|아카데미|academy|코멘토|교육|컴퍼니|company|"
                 r"\blab\b|팀$|team|스쿨|school|미디어|media|service|그룹|센터|협회|&|\binc\b|corp|공식|official|한빛", re.I)
HONORIFIC = {"교수", "박사", "대표", "작가", "강사", "소장", "원장", "님", "쌤", "선생님", "코치", "변호사", "기자"}
ORG_DESC = re.compile(r"공식\s?(브런치|계정|채널)|회사인|기업 공식|에서 운영하는|주식회사|콘텐츠 플랫폼|플랫폼입니다|미디어입니다|매거진입니다|뉴스레터 서비스")
POT_PROFILES, POT_CHECKS, POT_KEEP = 10, 10, 8
IT_RE = re.compile(r"(?-i:AI|IT|SQL)|인공지능|GPT|LLM|에이전트|클로드|제미나이|코딩|자동화|노코드|프롬프트|파이썬|생성형|"
                   r"프로그래밍|개발자|웹\s?개발|앱\s?개발|데이터|엑셀|자바스크립트|리액트|깃허브|컴퓨터|노션|챗GPT", re.I)
SURNAME = "김이박최정강조윤장임한오서신권황안송류전홍고문양손배백허유남심노하곽성차주우구민진나지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용예봉경"
EXPERT = re.compile(AI_RE.pattern + r"|개발|기획|PM|PO|마케터|마케팅|디자이너|강사|교사|교수|연구|컨설턴트|데이터|엔지니어|창업|대표|"
                    r"변호사|의사|기자|작가|코치|트레이너|직장인|팀장|공무원|IT", re.I)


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

    n_res, book_cache = 0, {}
    for i, r in enumerate(rows, 1):
        t = next(x for x in TOPICS if x["id"] == r["id"])
        q = openalex_query(t)
        if q and (OA_KEY or n_res < RESEARCHER_TOPICS_NO_KEY):
            r["researchers"] = src.oa_kr_authors(q)
            n_res += 1
        else:
            r["researchers"] = [] if not q else None
        _authors(r)
        log(f"  잠재 저자 [{i}/{len(rows)}] {r['name']}")
        r["potential"] = _potential(r, t, src, today, book_cache)
        r["why"] = _why(r, best_date)

    outside = [b for b in best if not EXAM.search(b["title"] + " " + b["sub"])
               and not any(_best_match(t, b) for t in TOPICS)][:15]
    signals = {"hn": src.hn_top(), "outside": outside, "best_date": best_date, "potential": _potential_all(rows)}
    for s in signals["hn"]:
        s["match"] = [x["id"] for x in TOPICS if re.search(r"\b" + re.escape(x["hn"].lower()) + r"\b", s["title"].lower())][:3]

    return {"date": today.isoformat(), "fields": FIELDS, "weights": W, "topics": rows, "signals": signals,
            "errors": src.errors[:30], "has_oa_key": bool(OA_KEY),
            "has_yt_key": bool(YT_KEY), "audience": "general"}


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


def _age(today: date, d: str) -> int | None:
    return _months(today, d[:7]) if d and len(d) >= 7 else None


def _potential(r: dict, t: dict, src: Src, today: date, book_cache: dict) -> list[dict]:
    """이 주제로 꾸준히 쓰거나 가르치지만 아직 AI·IT 책이 없는 사람."""
    pat = re.compile(t["match"], re.I)
    published = {a["name"] for a in r["kr_authors"] + r["translators"]}

    def ok(x):
        text = x["title"] + " " + x["summary"]
        a = _age(today, x["date"])
        return pat.search(text) and AI_RE.search(text) and a is not None and a <= 24

    cands: dict[str, dict] = {}
    for a in filter(ok, src.brunch_articles(t["ko"])):
        c = cands.setdefault("b:" + a["pid"], {"platform": "브런치", "name": a["name"], "url": f"https://brunch.co.kr/@{a['pid']}",
                                               "pid": a["pid"], "works": []})
        c["works"].append({"title": a["title"], "date": a["date"], "url": f"https://brunch.co.kr/@{a['pid']}/{a['no']}"})
    for a in filter(ok, src.inflearn(t["ko"])):
        if ORG.search(a["name"]) or not a["name"]:
            continue  # 회사·기관 계정
        c = cands.setdefault("i:" + str(a["iid"]), {"platform": "인프런", "name": a["name"], "students": 0,
                                                    "url": f"https://www.inflearn.com/users/{a['iid']}", "works": []})
        c["students"] += a["students"]
        c["works"].append({"title": a["title"], "date": a["date"], "url": f"https://www.inflearn.com/course/{a['slug']}",
                           "students": a["students"]})
    for a in filter(ok, src.youtube(t["ko"])):
        c = cands.setdefault("y:" + a["cid"], {"platform": "유튜브", "name": a["name"], "subs": a["subs"], "desc": a["desc"],
                                               "url": f"https://www.youtube.com/channel/{a['cid']}", "works": []})
        c["works"].append({"title": a["title"], "date": a["date"], "url": f"https://www.youtube.com/watch?v={a['vid']}"})

    for k, c in cands.items():
        c["key"] = k
        c["works"].sort(key=lambda w: w["date"], reverse=True)
        c["latest"] = c["works"][0]["date"]
    # 브런치는 글 수·최근순으로 상위 몇 명만 프로필(구독자·연재 수)을 확인
    br = sorted((c for c in cands.values() if c["platform"] == "브런치"), key=lambda c: (len(c["works"]), c["latest"]), reverse=True)
    for c in br[:POT_PROFILES]:
        p = src.brunch_profile(c["pid"])
        if p:
            c.update(name=p["name"], followers=p["followers"], articles=p["articles"], magazines=p["magazines"],
                     desc=p["desc"], detail=p["detail"])
    for c in [c for c in cands.values() if c["platform"] == "브런치" and "followers" in c]:
        if ORG.search(c["name"]) or ORG_DESC.search(c.get("desc", "")):
            c.pop("followers")  # 회사·기관 공식 계정은 뺀다
    # 한 편 쓰고 만 사람·수강생이 거의 없는 강의는 뺀다
    pool = [c for c in cands.values()
            if (c["platform"] == "브런치" and "followers" in c and (c["followers"] >= 100 or len(c["works"]) >= 2))
            or (c["platform"] == "인프런" and c["students"] >= 50)
            or (c["platform"] == "유튜브" and c["subs"] >= 1000)]
    pool = [c for c in pool if c["name"] not in published]
    for c in pool:
        _pot_score(c, today)
    pool.sort(key=lambda c: -c["score"])

    out = []
    for c in pool[:POT_CHECKS]:
        bk = book_cache.get(c["name"])
        if bk is None:
            bk = book_cache[c["name"]] = _books_by(src, c["name"])
        if bk["it"]:
            continue  # 이미 AI·IT 책이 있는 사람은 잠재 저자가 아니다
        hint = bool(PUB_HINT.search(c.get("desc", "") + " " + c.get("detail", "")))
        if hint:
            c["score"] = round(c["score"] * 0.7)
        c["status"] = "출간 언급" if hint else "다른 분야 책" if bk["all"] else "책 없음"
        c["other_books"] = bk["all"]
        c["reasons"] = _pot_reasons(c, bk, hint)
        c["desc"] = c.get("desc", "")[:90]
        c["topic"] = r["id"]
        for k in ("pid", "detail"):
            c.pop(k, None)
        c["works"] = c["works"][:3]
        out.append(c)
    out.sort(key=lambda c: -c["score"])
    return out[:POT_KEEP]


def _pot_score(c: dict, today: date) -> None:
    lg = lambda v, top: min(1.0, math.log10(v + 1) / math.log10(top))  # noqa: E731
    if c["platform"] == "브런치":
        reach, longform = lg(c["followers"], 30000), 1.0 if c["magazines"] or c["articles"] >= 50 else 0.3
    elif c["platform"] == "인프런":
        reach, longform = lg(c["students"], 10000), 1.0 if len(c["works"]) >= 2 or c["students"] >= 1000 else 0.3
    else:
        reach, longform = lg(c["subs"], 300000), 1.0 if len(c["works"]) >= 2 else 0.3
    a = _age(today, c["latest"]) or 0
    recency = 1.0 if a <= 6 else 0.7 if a <= 12 else 0.4
    focus = min(len(c["works"]), 4) / 4
    # 프로필에 직업·전문 분야가 드러나는지(강사는 가르치는 사람이니 1)
    expert = 1.0 if c["platform"] == "인프런" or EXPERT.search(c.get("desc", "")) else 0.3
    c["expert"] = expert == 1.0
    c["score"] = round(100 * (0.35 * reach + 0.25 * focus + 0.15 * expert + 0.15 * recency + 0.10 * longform))


def _name_keys(name: str) -> tuple[str, set[str]]:
    """'이정환 Winterlood' '권현욱(엑셀러)'처럼 실명과 필명이 섞인 이름을 나눈다. (검색어, 비교할 이름들)"""
    parts = [x for x in re.split(r"[\s()\[\]/|·]+", name) if x]
    outside = [x for x in re.split(r"\s+", re.sub(r"\([^)]*\)", " ", name)) if x]
    hangul = [x for x in outside if re.fullmatch(r"[가-힣]+", x)
              and x not in HONORIFIC]
    # 실명처럼 보이는 것: 괄호 밖 한글 덩어리가 하나뿐이고 성씨로 시작하는 2~3자
    real = hangul[0] if len(parts) > 1 and len(hangul) == 1 and re.fullmatch(f"[{SURNAME}][가-힣]{{1,2}}", hangul[0]) else None
    keys = {re.sub(r"\s+", "", name)} | set(parts)
    return (real or name), {k for k in keys if len(k) >= 2 and k not in HONORIFIC}


def _books_by(src: Src, name: str) -> dict:
    """알라딘에서 이 이름(또는 실명·필명)이 지은이·옮긴이로 올라 있거나 책 제목에 필명이 들어간 책.
    동명이인이 섞일 수 있어서, AI·IT 책이 있으면 보수적으로 '이미 출간'으로 본다."""
    q, keys = _name_keys(name)
    mine = []
    for b in src.aladin(q)["books"]:
        names = {re.sub(r"\s+", "", p["name"]) for p in b["people"]}
        title = re.sub(r"\s+", "", b["title"] + b["sub"])
        # 필명이 제목에 '얄코의 …'처럼 들어간 경우도 본인 책으로 본다
        if names & keys or any(re.search(re.escape(k) + "(의|와|과|랑|쌤|님)", title) for k in keys if len(k) >= 2):
            mine.append(b)
    it = [b for b in mine if IT_RE.search(b["title"] + " " + b["sub"]) and not EXAM.search(b["title"])]
    return {"all": len(mine), "it": len(it), "it_title": it[0]["title"] if it else ""}


def _pot_reasons(c: dict, bk: dict, hint: bool) -> list[str]:
    out = []
    if c["platform"] == "브런치":
        out.append(f"브런치 구독자 {c['followers']:,}명 · 전체 글 {c['articles']:,}편")
        if c["magazines"]:
            out.append(f"브런치북·매거진 {c['magazines']}개 운영(긴 연재 경험)")
        out.append(f"이 주제 글 {len(c['works'])}편, 가장 최근 {c['latest']}")
    elif c["platform"] == "인프런":
        out.append(f"인프런 관련 강의 {len(c['works'])}개 · 수강생 {c['students']:,}명")
        out.append(f"가장 최근 강의 {c['latest']}")
    else:
        out.append(f"유튜브 구독자 {c['subs']:,}명 · 최근 1년 관련 영상 {len(c['works'])}개")
    if hint:
        out.append("프로필에 출간·저서 언급이 있어요. 이미 책을 냈는지 확인이 필요해요")
    elif bk["all"]:
        out.append(f"알라딘에 같은 이름의 다른 분야 책 {bk['all']}권(동명이인일 수 있음)")
    else:
        out.append("알라딘에서 이 이름으로 나온 책을 찾지 못했어요")
    return out


def _potential_all(rows: list[dict], n: int = 40) -> list[dict]:
    """주제를 가로질러 겹치는 사람은 합쳐서, 잠재력이 높은 순."""
    best: dict[str, dict] = {}
    for r in rows:
        for c in r.get("potential") or []:
            if c["key"] not in best:
                best[c["key"]] = c | {"topics": [r["id"]]}
            else:
                b = best[c["key"]]
                b["topics"].append(r["id"])
                if c["score"] > b["score"]:
                    best[c["key"]] = c | {"topics": b["topics"]}
    out = list(best.values())
    for c in out:
        c["rank_score"] = c["score"] + min(12, 4 * (len(c["topics"]) - 1))  # 여러 주제를 다루면 조금 가산
    return sorted(out, key=lambda c: -c["rank_score"])[:n]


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
