"""순위 통합, 순위 변동·급상승 탐지, 원인 신호, 트렌드 분석, 편집자 추천 주제(규칙 기반).

Claude API 분석(llm.py)이 켜져 있으면 그 결과가 이 규칙 기반 결과 위에 덧붙는다.
"""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date as Date

from .topics import TOPICS, classify, level_of, norm, title_tokens

STORES = ["kyobo", "yes24", "aladin"]
STORE_NAMES = {"kyobo": "교보문고", "yes24": "예스24", "aladin": "알라딘"}
N = 50  # 서점별 추적 순위


# ───────────────────────── 통합 ─────────────────────────

def book_key(title: str) -> str:
    return norm(title)


def merge_snapshot(snap: dict) -> dict[str, dict]:
    """서점별 목록을 책 단위로 합친다. key -> 통합 레코드"""
    merged: dict[str, dict] = {}
    for store in STORES:
        for b in (snap.get("stores") or {}).get(store) or []:
            k = _find_key(merged, b)
            r = merged.setdefault(k, {
                "key": k, "title": b["title"], "subtitle": "", "authors": "", "publisher": "",
                "pub_month": None, "cover": "", "urls": {}, "ranks": {}, "sales_point": {},
                "sale_price": None, "price": None, "ratings": [], "reviews": 0, "tags": [],
                "description": "", "isbn": "", "kyobo_prev": None,
            })
            r["ranks"][store] = b["rank"]
            r["urls"][store] = b.get("url", "")
            if b.get("sales_point"):
                r["sales_point"][store] = b["sales_point"]
            for f in ("subtitle", "authors", "publisher", "cover", "description", "isbn"):
                if len(b.get(f) or "") > len(r[f] or ""):
                    r[f] = b[f]
            r["pub_month"] = r["pub_month"] or b.get("pub_month")
            r["sale_price"] = r["sale_price"] or b.get("sale_price")
            r["price"] = r["price"] or b.get("price")
            if b.get("rating"):
                r["ratings"].append(float(b["rating"]))
            r["reviews"] += int(b.get("reviews") or 0)
            r["tags"] = list(dict.fromkeys(r["tags"] + (b.get("tags") or [])))
            if store == "kyobo":
                r["kyobo_prev"] = b.get("prev_rank")
    for r in merged.values():
        r["score"] = sum(N + 1 - rk for rk in r["ranks"].values())
        r["store_count"] = len(r["ranks"])
        r["rating"] = round(sum(r["ratings"]) / len(r["ratings"]), 2) if r["ratings"] else None
        del r["ratings"]
        text = " ".join([r["title"], r["subtitle"], " ".join(r["tags"])])
        r["topics"] = classify(text)
        r["levels"] = level_of(r["title"] + " " + r["subtitle"])
        r["age_months"] = _age_months(r["pub_month"], snap["date"])
    ordered = sorted(merged.values(), key=lambda x: (-x["score"], min(x["ranks"].values())))
    for i, r in enumerate(ordered, 1):
        r["overall_rank"] = i
    return {r["key"]: r for r in ordered}


def _find_key(merged: dict, b: dict) -> str:
    k = book_key(b["title"])
    if k in merged:
        return k
    pub = norm(b.get("publisher", ""))
    for mk, r in merged.items():
        short, long_ = sorted([mk, k], key=len)
        if len(short) >= 8 and long_.startswith(short) and (not pub or norm(r["publisher"]) == pub):
            return mk
    return k


def _age_months(pub_month: str | None, today: str) -> int | None:
    if not pub_month:
        return None
    y, m = map(int, pub_month.split("-"))
    ty, tm = int(today[:4]), int(today[5:7])
    return max(0, (ty - y) * 12 + (tm - m))


# ───────────────────────── 변동·급상승 ─────────────────────────

def _prev_snapshot(history: list[dict], today: str, store: str, min_gap: int = 1) -> dict | None:
    t = Date.fromisoformat(today)
    for s in reversed(history):
        if s["date"] >= today:
            continue
        if (t - Date.fromisoformat(s["date"])).days >= min_gap and (s.get("stores") or {}).get(store):
            return s
    return None


def compute_movement(today_snap: dict, books: dict[str, dict], history: list[dict]) -> None:
    """각 책에 store별 변동(move)과 판매지수 증감을 붙인다."""
    prev_maps: dict[str, dict[str, dict]] = {}
    prev_dates: dict[str, str | None] = {}
    for st in STORES:
        ps = _prev_snapshot(history, today_snap["date"], st)
        prev_dates[st] = ps["date"] if ps else None
        prev_maps[st] = {}
        if ps:
            for b in ps["stores"][st]:
                prev_maps[st][book_key(b["title"])] = b
    for r in books.values():
        r["move"] = {}
        for st, rank in r["ranks"].items():
            pb = prev_maps[st].get(r["key"]) or _fuzzy_prev(prev_maps[st], r["key"])
            if pb:
                mv = {"prev": pb["rank"], "delta": pb["rank"] - rank, "new": False}
                if pb.get("sales_point") and r["sales_point"].get(st):
                    mv["sp_growth"] = round((r["sales_point"][st] / pb["sales_point"] - 1) * 100, 1)
            elif prev_dates[st]:
                mv = {"prev": None, "delta": None, "new": True}
            elif st == "kyobo" and r.get("kyobo_prev"):
                p = r["kyobo_prev"]
                mv = {"prev": p, "delta": p - rank, "new": p > N, "source": "교보 제공 전일 순위"}
            else:
                mv = {"prev": None, "delta": None, "new": False, "unknown": True}
            r["move"][st] = mv
    today_snap["_prev_dates"] = prev_dates


def _fuzzy_prev(pmap: dict, key: str) -> dict | None:
    for k, b in pmap.items():
        short, long_ = sorted([k, key], key=len)
        if len(short) >= 8 and long_.startswith(short):
            return b
    return None


def surge_score(r: dict) -> float:
    s = 0.0
    rising_stores = 0
    for st, mv in r["move"].items():
        rank = r["ranks"][st]
        pos_w = 1 + (N - rank) / N  # 상위권일수록 가중
        if mv.get("new"):
            gain = (N + 1 - rank) * 0.8
        elif mv.get("delta"):
            gain = max(mv["delta"], 0)
        else:
            gain = 0
        if gain >= 3:
            rising_stores += 1
        s += gain * pos_w
        if mv.get("sp_growth") and mv["sp_growth"] > 15:
            s += min(mv["sp_growth"], 100) * 0.2
    if rising_stores >= 2:
        s *= 1.3
    r["rising_stores"] = rising_stores
    return round(s, 1)


def find_surges(books: dict[str, dict], top: int = 10) -> list[dict]:
    for r in books.values():
        r["surge"] = surge_score(r)
    cands = [r for r in books.values() if r["surge"] >= 8]
    cands.sort(key=lambda r: -r["surge"])
    return cands[:top]


def find_fallers(books: dict[str, dict], top: int = 5) -> list[dict]:
    out = []
    for r in books.values():
        drop = sum(-mv["delta"] for mv in r["move"].values() if mv.get("delta") and mv["delta"] < 0)
        if drop >= 8:
            out.append((drop, r))
    out.sort(key=lambda x: -x[0])
    return [dict(r, drop=d) for d, r in out[:top]]


# ───────────────────────── 원인 신호(규칙 기반) ─────────────────────────

CERT_SEASON = {  # 월 -> 수요가 몰리는 시험(대략적 시즌)
    1: "정보처리기사 1회 필기·컴활 상시 대비", 2: "정보처리기사·ADsP·SQLD 상반기 시험", 3: "정보처리기사 필기·SQLD",
    4: "컴활·정보처리기사 실기", 5: "ADsP·SQLD·정보처리기사 2회", 6: "정보처리기사 실기",
    7: "정보처리기사 3회 필기", 8: "ADsP·SQLD 하반기", 9: "정보처리기사 실기·빅데이터분석기사",
    10: "다음 해 개정판 출간 시즌", 11: "ADsP·SQLD 연말 시험·개정판 교체", 12: "신년 개정판 교체·방학 자격증 준비",
}


def cause_signals(r: dict, books: dict[str, dict], today: str) -> list[dict]:
    sig: list[dict] = []
    moves = r["move"]
    rising = [st for st, mv in moves.items() if mv.get("new") or (mv.get("delta") or 0) >= 3]
    if r.get("age_months") is not None and r["age_months"] <= 2:
        sig.append({"type": "신간 효과", "detail": f"{r['pub_month']} 출간된 신간으로, 출간 직후 예약판매·출간 이벤트·신간 매대 노출로 순위가 오르는 시기입니다."})
    if len(rising) >= 2:
        names = "·".join(STORE_NAMES[s] for s in rising)
        sig.append({"type": "다채널 동시 상승", "detail": f"{names}에서 함께 올랐습니다. 특정 서점 이벤트보다는 입소문, 미디어·유튜브 노출, 강의·커뮤니티 추천처럼 서점 밖 수요일 가능성이 큽니다."})
    elif len(rising) == 1 and r["store_count"] == 1:
        sig.append({"type": "단일 서점 상승", "detail": f"{STORE_NAMES[rising[0]]}에서만 순위권입니다. 해당 서점의 MD 추천·기획전·사은품 이벤트 영향일 가능성을 확인해 보세요."})
    sp = [f"{STORE_NAMES[st]} +{mv['sp_growth']}%" for st, mv in moves.items() if (mv.get("sp_growth") or 0) >= 20]
    if sp:
        sig.append({"type": "판매지수 급증", "detail": f"판매지수가 직전 대비 늘었습니다({', '.join(sp)}). 다른 책이 떨어져서가 아니라 판매량 자체가 늘었다는 뜻입니다."})
    same_topic = [b for b in books.values() if b["key"] != r["key"] and set(b["topics"]) & set(r["topics"]) and b.get("surge", 0) >= 8]
    if len(same_topic) >= 2:
        sig.append({"type": "주제 동반 상승", "detail": f"같은 주제({', '.join(r['topics'])}) 도서 {len(same_topic)}권도 함께 올랐습니다. 개별 책보다 주제 자체의 수요가 커지는 신호입니다.",
                    "related": [b["title"] for b in same_topic[:4]]})
    same_pub = [b for b in books.values() if b["key"] != r["key"] and norm(b["publisher"]) == norm(r["publisher"]) and b.get("surge", 0) >= 8]
    if same_pub:
        sig.append({"type": "출판사 동반 상승", "detail": f"{r['publisher']}의 다른 책({', '.join(b['title'] for b in same_pub[:3])})도 올라 출판사 차원의 프로모션 가능성이 있습니다."})
    if r.get("authors"):
        first = norm(r["authors"].split(",")[0])
        same_auth = [b for b in books.values() if b["key"] != r["key"] and first and first in norm(b["authors"])]
        if same_auth:
            sig.append({"type": "저자 팬덤", "detail": f"같은 저자의 책({', '.join(b['title'] for b in same_auth[:2])})도 순위권에 있어 저자 인지도가 작용하고 있습니다."})
    if "자격증·수험" in r["topics"]:
        m = int(today[5:7])
        sig.append({"type": "시험 시즌", "detail": f"수험서입니다. 이 시기 수요 요인: {CERT_SEASON[m]}."})
    if (r.get("reviews") or 0) < 15 and min(r["ranks"].values()) <= 20:
        sig.append({"type": "초기 화제성", "detail": f"리뷰가 {r.get('reviews') or 0}건으로 적은데 상위권입니다. 리뷰가 쌓이기 전에 외부 노출(광고·SNS·저자 채널)로 판매가 먼저 일어나는 패턴입니다."})
    if r.get("age_months") is not None and r["age_months"] >= 18 and rising:
        sig.append({"type": "역주행", "detail": f"출간 {r['age_months']}개월 된 책이 다시 오르고 있습니다. 관련 기술의 재부상, 강의 교재 채택, 할인 이벤트 등을 확인해 보세요."})
    m = int(today[5:7])
    if m in (11, 12, 1) and any(w in norm(r["title"]) for w in ["2026", "2027", "2028", "트렌드"]):
        sig.append({"type": "연말·신년 시즌", "detail": "연도가 들어간 트렌드서·개정판은 11~1월에 수요가 몰립니다."})
    return sig


# ───────────────────────── 트렌드 분석 ─────────────────────────

def topic_share(books: dict[str, dict]) -> dict[str, float]:
    tot = sum(r["score"] for r in books.values()) or 1
    acc: dict[str, float] = defaultdict(float)
    for r in books.values():
        for t in r["topics"]:
            acc[t] += r["score"] / len(r["topics"])
    return {t: round(v / tot * 100, 1) for t, v in sorted(acc.items(), key=lambda x: -x[1])}


def _snapshot_near(history: list[dict], today: str, days_ago: int) -> dict | None:
    target = Date.fromordinal(Date.fromisoformat(today).toordinal() - days_ago)
    best = None
    for s in history:
        d = Date.fromisoformat(s["date"])
        if d <= target:
            best = s
    return best


def trend_analysis(books: dict[str, dict], history: list[dict], today: str) -> dict:
    blist = list(books.values())
    share = topic_share(books)
    comps = {}
    for label, days in (("7d", 7), ("30d", 30)):
        s = _snapshot_near(history, today, days)
        if s:
            comps[label] = {"date": s["date"], "share": topic_share(merge_snapshot(s))}
    topic_rows = []
    for t, v in share.items():
        mem = [r for r in blist if t in r["topics"]]
        ages = [r["age_months"] for r in mem if r["age_months"] is not None]
        row = {
            "topic": t, "share": v, "count": len(mem),
            "best_rank": min(r["overall_rank"] for r in mem),
            "avg_age": round(statistics.mean(ages), 1) if ages else None,
            "fresh_count": sum(1 for a in ages if a <= 3),
            "examples": [r["title"] for r in sorted(mem, key=lambda x: x["overall_rank"])[:3]],
        }
        for label, c in comps.items():
            row[f"delta_{label}"] = round(v - c["share"].get(t, 0), 1)
        topic_rows.append(row)

    # 시계열(최근 60개 스냅샷)
    series_dates, series = [], defaultdict(list)
    for s in history[-60:]:
        sh = topic_share(merge_snapshot(s))
        series_dates.append(s["date"])
        for t, _ in TOPICS + [("기타 IT", [])]:
            series[t].append(sh.get(t, 0))
    top_topics = [r["topic"] for r in topic_rows[:6]]

    # 출판사
    pub = defaultdict(lambda: {"score": 0, "count": 0, "titles": []})
    for r in blist:
        p = r["publisher"] or "(미상)"
        pub[p]["score"] += r["score"]
        pub[p]["count"] += 1
        pub[p]["titles"].append(r["title"])
    tot = sum(r["score"] for r in blist) or 1
    publishers = sorted(
        ({"publisher": p, "share": round(v["score"] / tot * 100, 1), "count": v["count"], "titles": v["titles"][:4]} for p, v in pub.items()),
        key=lambda x: -x["share"])[:12]

    # 출간 시기
    ages = [r["age_months"] for r in blist if r["age_months"] is not None]
    fresh = {
        "≤3개월": sum(1 for a in ages if a <= 3), "4~12개월": sum(1 for a in ages if 4 <= a <= 12),
        "13~24개월": sum(1 for a in ages if 13 <= a <= 24), "25개월 이상": sum(1 for a in ages if a >= 25),
    }
    top10 = [r for r in blist if r["overall_rank"] <= 10]
    rest = [r for r in blist if r["overall_rank"] > 10]

    def prof(lst):
        ag = [r["age_months"] for r in lst if r["age_months"] is not None]
        pr = [r["sale_price"] for r in lst if r["sale_price"]]
        rv = [r["reviews"] for r in lst]
        return {
            "n": len(lst),
            "median_age": statistics.median(ag) if ag else None,
            "median_price": int(statistics.median(pr)) if pr else None,
            "median_reviews": statistics.median(rv) if rv else None,
            "multi_store": round(sum(1 for r in lst if r["store_count"] >= 2) / max(len(lst), 1) * 100),
            "ai_ratio": round(sum(1 for r in lst if any("AI" in t or "LLM" in t for t in r["topics"])) / max(len(lst), 1) * 100),
        }

    # 가격대
    bands = [(0, 20000, "2만원 미만"), (20000, 25000, "2만~2.5만"), (25000, 30000, "2.5만~3만"), (30000, 35000, "3만~3.5만"), (35000, 10**9, "3.5만 이상")]
    price_bands = []
    for lo, hi, name in bands:
        mem = [r for r in blist if r["sale_price"] and lo <= r["sale_price"] < hi]
        price_bands.append({"band": name, "count": len(mem), "avg_score": round(statistics.mean([r["score"] for r in mem]), 1) if mem else 0})

    # 수준
    lv = Counter(l for r in blist for l in (r["levels"] or ["미표기"]))

    # 제목 키워드
    kw = Counter()
    kw_fresh, kw_old = Counter(), Counter()
    for r in blist:
        toks = set(title_tokens(r["title"] + " " + r["subtitle"]))
        for w in toks:
            kw[w] += r["score"]
            (kw_fresh if (r["age_months"] or 99) <= 4 else kw_old)[w] += 1
    keywords = [{"word": w, "weight": s} for w, s in kw.most_common(40)]
    emerging = [w for w, c in kw_fresh.most_common(60) if c >= 2 and kw_old[w] == 0][:15]

    # 서점별 차이
    store_mix = {}
    for st in STORES:
        mem = [r for r in blist if st in r["ranks"]]
        c = Counter(t for r in mem for t in r["topics"])
        store_mix[st] = {"total": len(mem), "only_here": [r["title"] for r in mem if r["store_count"] == 1][:8],
                         "topics": dict(c.most_common(6))}
    longsellers = [r["title"] for r in sorted(blist, key=lambda x: x["overall_rank"]) if (r["age_months"] or 0) >= 24][:8]

    return {
        "topic_rows": topic_rows, "comparisons": {k: v["date"] for k, v in comps.items()},
        "series": {"dates": series_dates, "topics": {t: series[t] for t in top_topics}},
        "publishers": publishers, "freshness": fresh, "profile_top10": prof(top10), "profile_rest": prof(rest),
        "price_bands": price_bands, "levels": dict(lv.most_common()), "keywords": keywords, "emerging_keywords": emerging,
        "store_mix": store_mix, "longsellers": longsellers,
    }


def headline_insights(books: dict[str, dict], trend: dict, surges: list[dict]) -> list[str]:
    out = []
    rows = trend["topic_rows"]
    if rows:
        top = rows[0]
        out.append(f"통합 순위 점유율 1위 주제는 '{top['topic']}'({top['share']}%, {top['count']}권)입니다.")
    ai = sum(r["share"] for r in rows if "AI" in r["topic"] or "LLM" in r["topic"])
    out.append(f"AI 관련 주제 합계 점유율은 {round(ai, 1)}%입니다.")
    p10, pr = trend["profile_top10"], trend["profile_rest"]
    if p10["median_age"] is not None and pr["median_age"] is not None:
        gap = p10["median_age"] - pr["median_age"]
        verdict = ("짧습니다 — 신간이 상위를 차지하는 시장입니다" if gap <= -3 else
                   "깁니다 — 검증된 스테디셀러가 상위를 지키고 있습니다" if gap >= 3 else "비슷합니다")
        out.append(f"상위 10권의 출간 후 경과(중앙값)는 {p10['median_age']}개월로, 11위 이하({pr['median_age']}개월)와 {verdict}.")
    out.append(f"상위 10권 중 {p10['multi_store']}%가 2개 이상 서점 순위에 동시에 올라 있습니다.")
    if trend["emerging_keywords"]:
        out.append("최근 4개월 신간 제목에만 등장한 새 키워드: " + ", ".join(trend["emerging_keywords"][:8]))
    rising = [r for r in rows if (r.get("delta_7d") or 0) >= 2]
    if rising:
        out.append("지난주 대비 점유율이 오른 주제: " + ", ".join(f"{r['topic']}(+{r['delta_7d']}%p)" for r in rising[:4]))
    if surges:
        out.append(f"오늘 급상승 도서 {len(surges)}권 — 1위는 『{surges[0]['title']}』입니다.")
    return out


# ───────────────────────── 편집자 추천 주제(규칙 기반) ─────────────────────────

SEASON_IDEAS = {
    12: ("신년 트렌드·자격증 개정판", "연말~1월은 'OOOO 트렌드', 연도형 개정판, 겨울방학 자격증 수요가 겹칩니다. 다음 해 연도를 단 실무 트렌드서나 시험 개정 반영판을 검토하세요."),
    1: ("신년 결심형 입문서", "새해 '올해는 코딩/AI 배운다' 수요. 4주·30일 완성형 입문서, 직장인 업무 자동화 입문이 반응이 좋습니다."),
    2: ("신학기·신입사원 입문서", "3월 신학기·신입 교육 수요. 대학 교재 채택형 입문서, 신입 개발자 온보딩 실무서를 노려보세요."),
    3: ("신학기·자격증 상반기", "정보처리기사·SQLD 상반기 시험과 신학기 수요가 겹칩니다."),
    6: ("여름방학 코딩·AI 캠프", "방학 단기 집중형(1~2주 완성) 실습서, 청소년·대학생 AI 프로젝트 도서."),
    7: ("여름방학 코딩·AI 캠프", "방학 단기 집중형(1~2주 완성) 실습서, 청소년·대학생 AI 프로젝트 도서."),
    9: ("하반기 이직·코딩테스트", "하반기 공채 시즌. 코딩테스트·기술면접·포트폴리오 도서 수요가 커집니다."),
    10: ("다음 해 개정판 기획", "자격증·트렌드서의 다음 해 판 출간 준비 시기입니다."),
    11: ("연말 결산·내년 전망", "AI 연간 전망서, 연도형 개정판 수요가 시작됩니다."),
}


def editor_recommendations(books: dict[str, dict], trend: dict, today: str) -> list[dict]:
    recs: list[dict] = []
    blist = sorted(books.values(), key=lambda r: r["overall_rank"])
    rows = trend["topic_rows"]

    # 1) 수요 상승 주제 (이력 있으면 점유율 변화, 없으면 신간 모멘텀)
    for r in rows:
        d = r.get("delta_7d") if r.get("delta_7d") is not None else r.get("delta_30d")
        if d is not None and d >= 2:
            recs.append(_rec("수요 상승", f"{r['topic']} — 점유율 상승 중", f"지난 비교 시점 대비 점유율이 {d:+}%p 변했습니다(현재 {r['share']}%).",
                             r["examples"], f"이미 오른 책들과 독자층·난이도를 달리한 후속 기획(예: 실무 심화, 특정 직군 대상)을 검토하세요.", 0.8))
    if not any(x["type"] == "수요 상승" for x in recs):
        for r in [x for x in rows if x["topic"] != "기타 IT"][:8]:
            if sum(1 for x in recs if x["type"] == "수요 상승") >= 3:
                break
            if r["count"] >= 3 and r["fresh_count"] / r["count"] >= 0.5:
                recs.append(_rec("수요 상승", f"{r['topic']} — 신간이 순위를 채우는 주제",
                                 f"순위권 {r['count']}권 중 {r['fresh_count']}권이 3개월 내 신간입니다. 신간이 바로 순위에 진입할 만큼 수요가 열려 있습니다.",
                                 r["examples"], "출간 속도가 중요합니다. 3~4개월 안에 낼 수 있는 얇은 실습서·핸드북 형태를 고려하세요.", 0.7))

    # 2) 고수요·저경쟁(권당 점수 높고 권수 적음)
    for r in rows:
        if r["topic"] == "기타 IT" or r["count"] == 0:
            continue
        per = r["share"] / r["count"]
        if r["count"] <= 3 and r["best_rank"] <= 15 and per >= 2.5:
            recs.append(_rec("경쟁 공백", f"{r['topic']} — 적은 책이 높은 순위를 차지",
                             f"순위권에 {r['count']}권뿐인데 최고 {r['best_rank']}위입니다. 대체재가 적어 후발 도서도 진입 여지가 있습니다.",
                             r["examples"], "선두 도서의 리뷰 불만(난이도·최신성·예제)을 보완하는 차별화 포인트를 잡으세요.", 0.65))

    # 3) 개정·리뉴얼 기회(점유율 있는데 책이 오래됨)
    for r in rows:
        if r["avg_age"] and r["avg_age"] >= 18 and r["share"] >= 1.5 and r["count"] >= 3 and r["topic"] != "기타 IT":
            recs.append(_rec("리뉴얼 기회", f"{r['topic']} — 오래된 책이 수요를 받치는 중",
                             f"이 주제 순위권 도서의 평균 출간 경과가 {r['avg_age']}개월입니다. 최신 버전·AI 활용을 반영한 새 책이 대체할 여지가 큽니다.",
                             r["examples"], "'AI와 함께 배우는 OO', '최신 버전 반영' 같은 리뉴얼 콘셉트가 유효합니다.", 0.6))

    # 4) 새 키워드
    if trend["emerging_keywords"]:
        ex = [b["title"] for b in blist if any(k.lower() in (b["title"] + b["subtitle"]).lower() for k in trend["emerging_keywords"][:5])][:4]
        recs.append(_rec("새 키워드", "신간 제목에 새로 등장한 개념: " + ", ".join(trend["emerging_keywords"][:6]),
                         "최근 4개월 신간에서만 보이는 키워드입니다. 아직 이 개념만 다룬 단독 도서는 드뭅니다.",
                         ex, "개념 하나를 깊게 판 얇은 단행본(150~250쪽)으로 선점하는 전략을 검토하세요.", 0.55))

    # 5) 수준 공백: 상위 주제에서 심화 책이 없으면
    for r in [x for x in rows if x["topic"] != "기타 IT"][:5]:
        mem = [b for b in blist if r["topic"] in b["topics"]]
        if len(mem) >= 4 and not any("심화·전문" in b["levels"] for b in mem):
            recs.append(_rec("독자층 공백", f"{r['topic']} — 입문·활용서뿐, 심화서 부재",
                             f"이 주제 순위권 {len(mem)}권 중 '심화·전문'으로 분류되는 책이 없습니다. 입문서를 읽은 독자의 다음 단계 수요가 비어 있습니다.",
                             [b["title"] for b in mem[:3]], "실무 사례·아키텍처·운영 노하우 중심의 심화서를 검토하세요.", 0.55))

    # 6) 시즌
    m = int(today[5:7])
    nxt = m % 12 + 1
    for mm in (m, nxt):
        if mm in SEASON_IDEAS:
            t, why = SEASON_IDEAS[mm]
            recs.append(_rec("시즌", f"{mm}월 시즌: {t}", why, [], "출간 일정 역산: 원고 마감 → 출간까지 보통 2~3개월이 필요합니다.", 0.5))
            break
    # 중복 제거
    seen, out = set(), []
    for r in recs:
        if r["title"] not in seen:
            seen.add(r["title"])
            out.append(r)
    return out[:12]


def _rec(typ: str, title: str, why: str, examples: list[str], angle: str, conf: float) -> dict:
    return {"type": typ, "title": title, "why": why, "examples": examples, "angle": angle, "confidence": conf, "source": "규칙 기반"}


# ───────────────────────── 이력 ─────────────────────────

def rank_history(keys: set[str], history: list[dict], days: int = 60) -> dict[str, dict]:
    out: dict[str, dict] = {k: {"dates": [], "ranks": {st: [] for st in STORES}} for k in keys}
    for s in history[-days:]:
        maps = {st: {book_key(b["title"]): b["rank"] for b in (s.get("stores") or {}).get(st) or []} for st in STORES}
        for k in keys:
            out[k]["dates"].append(s["date"])
            for st in STORES:
                rk = maps[st].get(k)
                if rk is None:
                    rk = next((v for kk, v in maps[st].items() if len(min(kk, k, key=len)) >= 8 and max(kk, k, key=len).startswith(min(kk, k, key=len))), None)
                out[k]["ranks"][st].append(rk)
    return out


# ───────────────────────── 전체 실행 ─────────────────────────

def analyze(today_snap: dict, history: list[dict]) -> dict:
    today = today_snap["date"]
    hist = [s for s in history if s["date"] <= today]
    if not hist or hist[-1]["date"] != today:
        hist.append(today_snap)
    books = merge_snapshot(today_snap)
    compute_movement(today_snap, books, hist)
    surges = find_surges(books)
    for r in surges:
        r["signals"] = cause_signals(r, books, today)
    fallers = find_fallers(books)
    trend = trend_analysis(books, hist, today)
    from . import ideas
    sub_rows = ideas.subtopic_rows(books, hist, today, merge_snapshot)
    trend["subtopics"] = [{k: v for k, v in r.items() if k != "keys"} for r in sub_rows]
    recs = ideas.recommendations(sub_rows, trend, books, today, SEASON_IDEAS)
    return {
        "date": today,
        "prev_dates": today_snap.get("_prev_dates", {}),
        "errors": today_snap.get("errors", {}),
        "days_tracked": len(hist),
        "books": sorted(books.values(), key=lambda r: r["overall_rank"]),
        "surges": [r["key"] for r in surges],
        "fallers": [{"key": r["key"], "drop": r["drop"]} for r in fallers],
        "trend": trend,
        "insights": headline_insights(books, trend, surges),
        "recommendations": recs,
        "history": rank_history(set(books), hist),
    }
