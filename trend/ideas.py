"""편집자 추천 주제(세부 주제 단위, 규칙 기반).

topics.SUBTOPICS 의 세부 주제마다 순위권 현황(권수, 점수 비중, 최고 순위, 신간 비율, 출간 경과,
가격, 출판사 집중도, 독자층, 서점 편중)을 계산하고, 기회 신호를 찾아
근거 수치·경쟁서·타깃 독자·형태·차별화 포인트·가제 예시를 갖춘 추천 카드로 만든다.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from datetime import date as Date

from .topics import SUBTOPICS, audiences_of, subtopics_of, title_tokens

STORES = ["kyobo", "yes24", "aladin"]
STORE_NAMES = {"kyobo": "교보문고", "yes24": "예스24", "aladin": "알라딘"}
CERT = "자격증·수험"
SHORT = {  # 가제에 쓸 짧은 이름
    "AI 코딩 도구(커서·코덱스 등)": "AI 코딩 도구", "챗GPT·여러 AI 함께 쓰기": "AI 3대장",
    "데이터 자격증(ADsP·빅분기·SQLD)": "데이터 자격증", "AI 자격증(AI-POT·AICE)": "AI 자격증",
    "C·자바 등 언어 입문": "프로그래밍 언어", "RAG·온톨로지·AI 엔지니어링": "AI 엔지니어링",
    "하네스·스펙 주도 개발": "하네스 엔지니어링", "AI 에이전트·MCP": "AI 에이전트",
    "제미나이·노트북LM": "제미나이", "교사용 AI·에듀테크": "에듀테크", "AI 사회·미래 전망": "AI 시대",
    "직장인 AI 업무 활용": "AI 업무 활용", "AI 윤리·리터러시": "AI 리터러시", "컴퓨터 구조·CS 기초": "컴퓨터 구조",
}
TYPE_W = {"수요 상승": 1.3, "경쟁 공백": 1.25, "독자층 확장": 1.1, "심화 공백": 1.0, "입문 공백": 1.0,
          "개정 타이밍": 0.95, "리뉴얼 기회": 0.9, "과열 주의": 0.85, "새 키워드": 0.7, "시즌": 0.5}


def _eul(word: str) -> str:
    """word + 을/를"""
    ch = word[-1:]
    if "가" <= ch <= "힣":
        return word + ("을" if (ord(ch) - 0xAC00) % 28 else "를")
    return word + "를"


def _ga(word: str) -> str:
    """word + 이/가"""
    ch = word[-1:]
    if "가" <= ch <= "힣":
        return word + ("이" if (ord(ch) - 0xAC00) % 28 else "가")
    return word + "가"


READER_GROUPS = ("교사", "직장인", "개발자", "비전공자·입문자", "마케터·크리에이터", "공무원", "어린이·학부모")
AUDIENCE_SUBS = {"교사용 AI·에듀테크", "유아·어린이 AI", "직장인 AI 업무 활용", "공무원·공공 AI"}  # 독자층이 이름에 들어 있는 세부 주제
KW_NOISE = {"내가", "도전기", "만능", "개정", "쓴다", "만든", "쓰려고", "어휘", "ai", "대장", "잘하는", "바로바로", "시대의", "코드", "코딩", "권으로", "기본서", "2급", "1급", "with", "요즘", "된다"}


def _kw(w: str) -> str:
    """키워드 후보 정리: '직장인의' → '직장인', 동사·형용사형은 버림"""
    if re.fullmatch(r"[가-힣]+", w):
        for j in ("까지", "의", "이", "가"):
            if w.endswith(j) and len(w) > len(j):
                w = w[: -len(j)]
                break
        if len(w) < 2:
            return ""
        if re.search(r"(다|고|든|는|운|한|된|갈|할)$", w):
            return ""
    return w


def _won(v) -> str:
    return f"{int(v):,}원" if v else "-"


def _snapshot_near(history: list[dict], today: str, days_ago: int) -> dict | None:
    target = Date.fromordinal(Date.fromisoformat(today).toordinal() - days_ago)
    best = None
    for s in history:
        if Date.fromisoformat(s["date"]) <= target:
            best = s
    return best


def _sub_share(books: dict[str, dict]) -> dict[str, float]:
    tot = sum(b["score"] for b in books.values()) or 1
    acc: Counter = Counter()
    for b in books.values():
        for s in subtopics_of(b["title"], b.get("subtitle", ""), b.get("tags")):
            acc[s] += b["score"]
    return {k: round(v / tot * 100, 1) for k, v in acc.items()}


def _year_of(title: str) -> int | None:
    m = re.match(r"\s*(20\d\d)\b", title)
    return int(m.group(1)) if m else None


def _comp(b: dict) -> dict:
    return {"key": b["key"], "title": b["title"], "publisher": b["publisher"], "rank": b["overall_rank"],
            "pub_month": b["pub_month"], "price": b.get("sale_price"), "stores": b["store_count"], "reviews": b["reviews"]}


# ───────────────────────── 세부 주제 현황 ─────────────────────────

def subtopic_rows(books: dict[str, dict], history: list[dict], today: str, merge) -> list[dict]:
    blist = sorted(books.values(), key=lambda r: r["overall_rank"])
    for b in blist:
        b["subtopics"] = subtopics_of(b["title"], b["subtitle"], b["tags"])
        b["audiences"] = audiences_of(b["title"] + " " + b["subtitle"])
    total = sum(b["score"] for b in blist) or 1
    aud_all = Counter(a for b in blist for a in b["audiences"])
    prev = {}
    for label, days in (("7d", 7), ("30d", 30)):
        s = _snapshot_near(history, today, days)
        if s and s["date"] != today:
            prev[label] = _sub_share(merge(s))
    rows = []
    for name, parent, _kws, _opt in SUBTOPICS:
        mem = [b for b in blist if name in b["subtopics"]]
        if not mem:
            continue
        ages = [b["age_months"] for b in mem if b["age_months"] is not None]
        prices = [b["sale_price"] for b in mem if b.get("sale_price")]
        pubs = Counter(b["publisher"] for b in mem)
        st_score: Counter = Counter()
        for b in mem:
            for st, rk in b["ranks"].items():
                st_score[st] += 51 - rk
        moves = lambda b: [m or {} for m in (b.get("move") or {}).values()]
        toks = Counter(t for b in mem for t in dict.fromkeys(_kw(x) for x in title_tokens(b["title"])) if t)
        flat = name.replace(" ", "").lower()
        row = {
            "name": name, "parent": parent, "count": len(mem),
            "share": round(sum(b["score"] for b in mem) / total * 100, 1),
            "best_rank": mem[0]["overall_rank"], "avg_rank": round(statistics.mean(b["overall_rank"] for b in mem), 1),
            "fresh": sum(1 for a in ages if a <= 3), "avg_age": round(statistics.mean(ages), 1) if ages else None,
            "price_median": int(statistics.median(prices)) if prices else None,
            "price_range": [min(prices), max(prices)] if prices else None,
            "publishers": pubs.most_common(4), "top_pub_share": round(pubs.most_common(1)[0][1] / len(mem), 2),
            "audiences": Counter(a for b in mem for a in b["audiences"]).most_common(),
            "levels": dict(Counter(lv for b in mem for lv in b["levels"])),
            "store_score": {st: st_score.get(st, 0) for st in STORES},
            "three_store": sum(1 for b in mem if b["store_count"] == 3),
            "rising": sum(1 for b in mem if any(m.get("new") or (m.get("delta") or 0) > 0 for m in moves(b))),
            "falling": sum(1 for b in mem if any((m.get("delta") or 0) < 0 for m in moves(b))),
            "reviews": sum(b["reviews"] or 0 for b in mem),
            "keywords": [w for w, _ in toks.most_common(16) if w.lower() not in flat and w.lower() not in KW_NOISE and not w.isdigit()][:6],
            "competitors": [_comp(b) for b in mem[:4]],
            "years": sorted({y for y in (_year_of(b["title"]) for b in mem) if y}),
            "keys": [b["key"] for b in mem],
        }
        for label, sh in prev.items():
            row[f"delta_{label}"] = round(row["share"] - sh.get(name, 0.0), 1)
        rows.append(row)
    rows.sort(key=lambda r: -r["share"])
    for r in rows:  # 전체 순위권에서 3권 이상 팔리는(검증된) 독자층 중 이 주제에 없는 것
        have = {a for a, _ in r["audiences"]}
        r["missing_audiences"] = [a for a, n in aud_all.most_common() if n >= 3 and a not in have and a in READER_GROUPS]
    return rows


# ───────────────────────── 추천 카드 ─────────────────────────

def _metrics(r: dict) -> list[list[str]]:
    m = [["순위권", f"{r['count']}권"], ["점수 비중", f"{r['share']}%"], ["최고 순위", f"{r['best_rank']}위"],
         ["3개월 내 신간", f"{r['fresh']}권"]]
    if r.get("avg_age") is not None:
        m.append(["평균 출간 경과", f"{r['avg_age']:.0f}개월"])
    if r.get("price_median"):
        m.append(["판매가 중앙값", _won(r["price_median"])])
    m.append(["3사 공통", f"{r['three_store']}권"])
    for label, ko in (("7d", "7일"), ("30d", "30일")):
        if r.get(f"delta_{label}") is not None:
            m.append([f"{ko} 변화", f"{r[f'delta_{label}']:+}%p"])
            break
    return m


def _differentiation(r: dict, aud: str | None) -> list[str]:
    out = []
    lv = r["levels"]
    if aud:
        out.append(f"'{aud}' 독자를 정면으로 겨냥한 책이 이 주제에는 없습니다. 이 독자의 실제 업무·상황을 예제로 쓰면 바로 구분됩니다.")
    cert = r["parent"] == CERT
    if r["count"] >= 3 and not lv.get("심화·전문") and not cert:
        out.append(f"순위권 {r['count']}권에 심화서가 없습니다. 실제 사례·운영 노하우·문제 해결 중심의 '다음 단계' 구성이 비어 있습니다.")
    if r["count"] >= 3 and not lv.get("입문·초보") and r["parent"] != CERT:
        out.append("입문용 첫 책이 순위권에 없습니다. 비전공자 눈높이의 쉬운 첫 권으로 들어갈 자리가 있습니다.")
    pub, n = r["publishers"][0]
    if r["count"] >= 3 and r["top_pub_share"] >= 0.5:
        out.append(f"{_ga(pub)} {r['count']}권 중 {n}권을 차지합니다. 같은 구성으로는 시리즈 브랜드를 넘기 어려우니 저자 전문성이나 포맷(워크북, 사례집 등)으로 차별화하세요.")
    if r.get("avg_age") is not None and r["avg_age"] >= 18:
        out.append(f"순위권 책이 평균 {r['avg_age']:.0f}개월 전에 나왔습니다. 최신 버전과 AI 도구 활용을 반영하면 대체 수요를 가져올 수 있습니다.")
    elif r["count"] >= 3 and r["fresh"] / r["count"] >= 0.5 and not cert:
        out.append("신간 회전이 빠른 주제입니다. 도구 업데이트를 따라가는 온라인 부록·예제 저장소를 약속하면 책 수명이 길어집니다.")
    tot = sum(r["store_score"].values())
    if tot and r["count"] >= 2:
        top_st, v = max(r["store_score"].items(), key=lambda x: x[1])
        if v / tot >= 0.6:
            out.append(f"점수의 {round(v / tot * 100)}%가 {STORE_NAMES[top_st]}에서 나옵니다. 다른 서점 독자에게는 아직 덜 알려진 주제라 채널을 넓힐 여지가 있습니다.")
    if r["keywords"]:
        out.append("함께 다뤄지는 키워드는 " + ", ".join(r["keywords"][:5]) + "입니다. 이 조합을 한 권의 흐름으로 묶으면 지금 독자 관심사와 맞습니다.")
    return out[:4]


def _titles(r: dict, typ: str, aud: str | None, year: int) -> list[str]:
    sub = SHORT.get(r["name"], r["name"])
    a = (aud or (r["audiences"][0][0] if r["audiences"] else "")).split("·")[0]
    if typ == "개정 타이밍":
        return [f"{year} {sub} 한 권으로 합격", f"{year} {sub} 핵심 요약 + 최신 기출"]
    if typ == "심화 공백":
        return [f"현업에서 통하는 {sub}: 사례로 배우는 실전편", f"{sub} 운영 가이드: 설계부터 문제 해결까지"]
    if typ == "입문 공백":
        return [f"처음 만나는 {sub}", f"비전공자를 위한 {sub} 첫걸음"]
    if typ in ("독자층 확장", "과열 주의") and a:
        kw = r["keywords"][0] if r["keywords"] else "실전"
        return [f"{_eul(a)} 위한 {sub}", f"{a}의 {sub}: {kw}부터 실전까지"]
    if typ == "리뉴얼 기회":
        return [f"AI와 함께 배우는 {sub}", f"{sub} 최신판: 지금 쓰는 방식으로 다시 배우기"]
    if typ == "경쟁 공백":
        return [f"{sub} 실전 가이드", f"한 권으로 끝내는 {sub}"]
    return [f"{sub}, 일주일 만에 실무까지", f"요즘 {sub} 실전 가이드"]


def _reader(r: dict, typ: str, aud: str | None) -> str:
    now = ", ".join(f"{a} {n}권" for a, n in r["audiences"][:3]) or "뚜렷한 독자 표기 없음"
    if aud:
        return f"{aud}. 지금 순위권 책의 독자 표기는 {now}입니다."
    if typ == "심화 공백":
        return f"입문서를 읽고 실무에 적용하려는 독자. 지금 순위권 책의 독자 표기는 {now}입니다."
    if typ == "입문 공백":
        return f"이 주제를 처음 접하는 비전공자. 지금 순위권 책의 독자 표기는 {now}입니다."
    return f"지금 순위권 책의 독자 표기는 {now}입니다. 이 중 가장 큰 독자층을 겨냥하되 상황을 좁혀 잡으세요."


SHAPE = {"심화 공백": "300쪽 이상 심화서", "입문 공백": "200쪽 안팎 컬러 입문서",
         "과열 주의": "특정 독자·상황으로 좁힌 150~220쪽 실용서", "새 키워드": "개념 하나를 깊게 판 150~250쪽 단행본",
         "개정 타이밍": "연도판 수험서(최신 기출 반영)", "경쟁 공백": "선두서와 같은 분량대의 정면 경쟁서",
         "리뉴얼 기회": "최신 버전을 반영한 대체서", "독자층 확장": "독자 상황별 예제 중심 실용서"}


def _format(r: dict, typ: str) -> str:
    p = r.get("price_median")
    band = f"판매가 {_won(p)} 안팎(순위권 {_won(r['price_range'][0])}~{_won(r['price_range'][1])})" if p else "가격 정보 없음"
    return f"{SHAPE.get(typ, '3~4개월 안에 낼 수 있는 실습형 단행본')} · {band}"


def _card(r: dict, typ: str, title: str, why: str, conf: float, aud: str | None = None, year: int = 0) -> dict:
    diff = _differentiation(r, aud)
    return {
        "type": typ, "subtopic": r["name"], "parent": r["parent"], "title": title, "why": why,
        "metrics": _metrics(r), "competitors": r["competitors"][:3], "reader": _reader(r, typ, aud),
        "format": _format(r, typ), "differentiation": diff, "working_titles": _titles(r, typ, aud, year),
        "keywords": r["keywords"], "examples": [c["title"] for c in r["competitors"][:3]],
        "angle": diff[0] if diff else "", "confidence": conf,
        "priority": round(TYPE_W.get(typ, 1) * (r["share"] + 2), 2), "source": "규칙 기반",
    }


def recommendations(rows: list[dict], trend: dict, books: dict[str, dict], today: str, season_ideas: dict) -> list[dict]:
    m = int(today[5:7])
    year = int(today[:4]) + (1 if m >= 9 else 0)
    cards: list[dict] = []
    for r in rows:
        n, fr = r["count"], r["fresh"] / r["count"]
        d = r.get("delta_7d", r.get("delta_30d"))
        if d is not None and d >= 1.0:
            cards.append(_card(r, "수요 상승", f"{r['name']}: 점유율 {d:+}%p 상승",
                               f"{'7일' if 'delta_7d' in r else '30일'} 전보다 순위권 점수 비중이 {d:+}%p 올라 지금 {r['share']}%입니다. 순위권 {n}권 중 {r['rising']}권이 순위를 올렸습니다.", 0.8))
        elif d is None and n >= 3 and fr >= 0.5 and r["rising"] >= r["falling"]:
            cards.append(_card(r, "수요 상승", f"{r['name']}: 신간이 순위를 채우는 중",
                               f"순위권 {n}권 중 {r['fresh']}권이 3개월 안에 나온 신간이고, 오른 책({r['rising']}권)이 내린 책({r['falling']}권)보다 많습니다. 새 책이 곧바로 순위에 들어갈 만큼 수요가 열려 있습니다.", 0.7))
        if n <= 2 and r["best_rank"] <= 25 and r["parent"] != CERT:
            cards.append(_card(r, "경쟁 공백", f"{r['name']}: {n}권뿐인데 최고 {r['best_rank']}위",
                               f"이 세부 주제는 순위권에 {n}권뿐인데 통합 {r['best_rank']}위까지 올라 있습니다. 대체할 책이 적어 후발 도서도 자리를 잡을 여지가 큽니다.", 0.65))
        aud_sub = r["name"] in AUDIENCE_SUBS
        if n >= 7 and fr >= 0.4 and r["parent"] != CERT:
            cards.append(_card(r, "과열 주의", f"{r['name']}: 이미 {n}권, 같은 콘셉트는 레드오션",
                               f"순위권에 {n}권이 몰려 있고 그중 {r['fresh']}권이 3개월 안에 나왔습니다. 수요는 크지만 일반적인 입문·활용 콘셉트로는 묻히기 쉬워 독자와 상황을 좁혀야 합니다.", 0.6,
                               aud=None if aud_sub else (r["missing_audiences"] or [None])[0]))
        if r["share"] >= 2 and n >= 3 and r["missing_audiences"] and r["parent"] != CERT and not aud_sub:
            a = r["missing_audiences"][0]
            cards.append(_card(r, "독자층 확장", f"{r['name']} × {a}: 아직 없는 조합",
                               f"'{a}' 대상 책은 전체 순위권에 여러 권 들어 있지만 이 세부 주제에는 한 권도 없습니다. 검증된 주제와 검증된 독자층을 잇는 기획입니다.", 0.6, aud=a))
        if n >= 3 and not r["levels"].get("심화·전문") and r["parent"] not in (CERT, "AI 교양·트렌드", "교육·학습"):
            cards.append(_card(r, "심화 공백", f"{r['name']}: 입문·활용서뿐, 심화서 없음",
                               f"순위권 {n}권이 모두 입문·활용 수준입니다. 이 책들을 읽은 독자가 다음에 살 책이 비어 있습니다.", 0.55))
        if n >= 3 and not r["levels"].get("입문·초보") and r["parent"] not in (CERT, "AI 교양·트렌드"):
            cards.append(_card(r, "입문 공백", f"{r['name']}: 첫 책으로 권할 입문서가 없음",
                               f"순위권 {n}권 중 입문·초보 표기가 있는 책이 없습니다. 수요는 확인됐는데 처음 시작하는 독자가 집어 들 책이 없습니다.", 0.5))
        if r.get("avg_age") is not None and r["avg_age"] >= 18 and n >= 2:
            cards.append(_card(r, "리뉴얼 기회", f"{r['name']}: 오래된 책이 수요를 받치는 중",
                               f"순위권 {n}권의 평균 출간 경과가 {r['avg_age']:.0f}개월입니다. 오래된 책이 아직 팔린다는 것은 대체할 최신 도서가 없다는 뜻입니다.", 0.6))
        if r["parent"] == CERT and r["years"] and (m >= 9 or m <= 2):
            new_n = sum(1 for c in r["competitors"] if _year_of(c["title"]) == year)
            old_n = sum(1 for c in r["competitors"] if (_year_of(c["title"]) or year) < year)
            if old_n or new_n < len(r["competitors"]):
                cards.append(_card(r, "개정 타이밍", f"{r['name']}: {year}년판 교체기",
                                   f"상위 {len(r['competitors'])}권 중 {year}년판은 {new_n}권, 이전 연도판은 {old_n}권입니다. 연도판이 바뀌는 시기라 늦게 나오면 자리를 잡기 어렵습니다.", 0.55, year=year))

    # 새 키워드
    kws = (trend.get("emerging_keywords") or [])[:6]
    mem = [b for b in sorted(books.values(), key=lambda x: x["overall_rank"])
           if any(k.lower() in (b["title"] + b["subtitle"]).lower() for k in kws[:5])]
    if kws and mem:
        tot = sum(b["score"] for b in books.values()) or 1
        fake = {"name": kws[0], "parent": "새 키워드", "count": len(mem), "share": round(sum(b["score"] for b in mem) / tot * 100, 1),
                "best_rank": mem[0]["overall_rank"], "fresh": sum(1 for b in mem if (b["age_months"] or 99) <= 3),
                "avg_age": None, "price_median": None, "price_range": None, "three_store": sum(1 for b in mem if b["store_count"] == 3),
                "publishers": Counter(b["publisher"] for b in mem).most_common(3), "top_pub_share": 0,
                "audiences": Counter(a for b in mem for a in b.get("audiences", [])).most_common(), "levels": {"심화·전문": 1, "입문·초보": 1},
                "store_score": {s: 0 for s in STORES}, "keywords": [], "competitors": [_comp(b) for b in mem[:3]]}
        c = _card(fake, "새 키워드", "신간 제목에 새로 등장한 개념: " + ", ".join(kws),
                  "최근 4개월 신간 제목에서만 보이는 키워드입니다. 이 개념 하나만 깊게 다룬 단독 도서는 아직 드뭅니다.", 0.5)
        c["working_titles"] = [f"{kws[0]} 실전 입문", f"한 권으로 이해하는 {kws[0]}"]
        c["differentiation"] = ["개념이 막 퍼지는 단계라 정의와 실습을 한 권에 담은 첫 책이 기준서가 될 수 있습니다.",
                                "지금은 큰 주제(클로드, 바이브 코딩 등) 책의 한 장(章)으로만 다뤄진다면, 그 장을 확장한 단행본으로 기획하세요."]
        c["angle"] = c["differentiation"][0]
        cards.append(c)

    # 시즌
    for mm in (m, m % 12 + 1):
        if mm not in season_ideas:
            continue
        t, why = season_ideas[mm]
        rel = [r for r in rows if r["parent"] == CERT][:4] if mm in (10, 11, 12, 1, 2, 3) else rows[:3]
        if rel:
            c = _card(rel[0], "시즌", f"{mm}월 시즌: {t}", why, 0.45, year=year)
            c.update({"subtopic": "시즌", "parent": "시즌",
                      "metrics": [[x["name"], f"{x['count']}권 · 최고 {x['best_rank']}위"] for x in rel],
                      "competitors": [x["competitors"][0] for x in rel],
                      "reader": "시즌 수요에 맞춰 움직이는 수험생·신학기·신년 결심 독자.",
                      "format": "출간 일정을 역산하세요. 원고 마감부터 출간까지 보통 2~3개월이 걸립니다.",
                      "differentiation": [f"{x['name']}: 순위권 {x['count']}권, 판매가 중앙값 {_won(x['price_median'])}" for x in rel],
                      "working_titles": []})
            c["angle"] = c["format"]
            cards.append(c)
        break

    # 우선순위 + 다양성(세부 주제당 1개, 유형당 3개)
    cards.sort(key=lambda c: -c["priority"])
    out, per_sub, per_type = [], Counter(), Counter()
    for c in cards:
        if per_sub[c["subtopic"]] >= 1 or per_type[c["type"]] >= 3:
            continue
        per_sub[c["subtopic"]] += 1
        per_type[c["type"]] += 1
        out.append(c)
    return out[:16]
