"""Claude API로 급상승 원인 심층 분석 + 트렌드 해설 + 편집자 추천 주제 생성(선택 기능).

인증: `ant auth login`(권장) 또는 환경변수 ANTHROPIC_API_KEY.
인증이 없거나 오류가 나면 None을 돌려주고 사이트는 규칙 기반 분석만 보여준다.
하루 한 번 호출하고 data/llm/날짜.json에 저장해 재생성 시 다시 부르지 않는다.
"""
from __future__ import annotations

import json
import re

MODEL = "claude-opus-5-5"

SYSTEM = """당신은 한국 IT 출판 시장 분석가이자 IT 도서 기획 편집자의 리서치 파트너입니다.
교보문고·예스24·알라딘의 IT 분야 베스트셀러 데이터와 규칙 기반 신호를 받아 다음을 수행합니다.
1) 급상승 도서마다 웹 검색으로 실제 원인을 확인합니다: 출간·예약판매 일정, 서점 이벤트·MD 추천, 유튜브·SNS·언론 노출,
   관련 기술 이슈(새 모델·도구 출시, 업데이트), 시험 일정, 강의·교재 채택 등. 확인된 사실과 추정을 구분해 적고,
   확인한 근거 URL을 남깁니다. 근거를 찾지 못하면 그렇다고 적습니다.
2) 베스트 순위권 도서의 공통 특징과 트렌드를 편집자 관점(주제, 독자층, 난이도, 형식, 가격, 제목 패턴)으로 해석합니다.
3) IT 도서 편집자가 지금 기획을 검토할 만한 주제를 제안합니다. 각 제안은 시장 근거(순위 데이터·검색으로 확인한 이슈)와
   타깃 독자, 차별화 포인트, 경쟁서를 포함해야 합니다. 이미 순위권에 비슷한 책이 많은 주제는 차별화 방안을 구체적으로 씁니다.
최종 답변은 설명 없이 아래 JSON 하나만 출력합니다(코드펜스 허용).
{
 "surges": [{"title": str, "summary": str, "causes": [{"cause": str, "confidence": "확인"|"추정", "evidence": str}], "sources": [str]}],
 "trend_commentary": [str],
 "top_book_traits": [str],
 "editor_topics": [{"title": str, "concept": str, "target_reader": str, "why_now": str, "differentiation": str, "competing_books": [str], "format": str, "priority": "높음"|"중간"|"낮음"}]
}"""


def _payload(result: dict) -> str:
    by_key = {b["key"]: b for b in result["books"]}
    surges = []
    for k in result["surges"][:8]:
        b = by_key[k]
        surges.append({
            "title": b["title"], "subtitle": b["subtitle"], "authors": b["authors"], "publisher": b["publisher"],
            "pub_month": b["pub_month"], "ranks": b["ranks"], "move": b["move"], "reviews": b["reviews"],
            "description": b["description"][:300], "rule_signals": [s["type"] for s in b.get("signals", [])],
        })
    top = [{"rank": b["overall_rank"], "title": b["title"], "subtitle": b["subtitle"][:80], "publisher": b["publisher"],
            "pub_month": b["pub_month"], "ranks": b["ranks"], "topics": b["topics"], "price": b["sale_price"]}
           for b in result["books"][:40]]
    t = result["trend"]
    data = {
        "date": result["date"], "days_tracked": result["days_tracked"], "surges": surges, "top40": top,
        "topic_share": [{k: r[k] for k in ("topic", "share", "count", "avg_age", "fresh_count") if k in r} | {"delta_7d": r.get("delta_7d")} for r in t["topic_rows"]],
        "publishers": t["publishers"][:8], "emerging_keywords": t["emerging_keywords"],
        "profile_top10": t["profile_top10"], "profile_rest": t["profile_rest"],
        "rule_based_recommendations": [r["title"] for r in result["recommendations"]],
    }
    return json.dumps(data, ensure_ascii=False)


def run(result: dict, max_rounds: int = 6) -> dict | None:
    try:
        import anthropic
    except ImportError:
        print("[LLM] anthropic 패키지가 없어 규칙 기반 분석만 사용합니다.")
        return None
    try:
        client = anthropic.Anthropic()
    except Exception as e:  # 인증 정보 없음 등
        print(f"[LLM] Claude 클라이언트를 만들 수 없어 건너뜁니다: {e}")
        return None

    messages = [{"role": "user", "content": "오늘의 IT 도서 베스트셀러 데이터입니다. 분석해 주세요.\n\n" + _payload(result)}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 15,
              "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"}}]
    try:
        for _ in range(max_rounds):
            with client.beta.messages.stream(
                model=MODEL,
                max_tokens=32000,
                system=SYSTEM,
                messages=messages,
                tools=tools,
                output_config={"effort": "high"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                resp = stream.get_final_message()
            if resp.stop_reason == "pause_turn":
                messages = [messages[0], {"role": "assistant", "content": resp.content}]
                continue
            break
    except anthropic.AuthenticationError:
        print("[LLM] 인증 정보가 없습니다. `ant auth login` 또는 ANTHROPIC_API_KEY 설정 후 다시 실행하세요.")
        return None
    except anthropic.RateLimitError as e:
        print(f"[LLM] 요청 한도 초과로 건너뜁니다: {e}")
        return None
    except anthropic.APIStatusError as e:
        print(f"[LLM] API 오류({e.status_code})로 건너뜁니다: {e.message}")
        return None
    except anthropic.APIConnectionError as e:
        print(f"[LLM] 연결 오류로 건너뜁니다: {e}")
        return None

    if resp.stop_reason == "refusal":
        print("[LLM] 요청이 거절되어 규칙 기반 분석만 사용합니다.")
        return None
    text = "".join(b.text for b in resp.content if b.type == "text")
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        print("[LLM] JSON 응답을 찾지 못했습니다.")
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        print(f"[LLM] JSON 파싱 실패: {e}")
        return None
    data["model"] = resp.model
    return data
