"""매일 실행: 3대 서점 수집 → 저장 → 분석 → (선택) Claude 심층 분석 → 사이트 생성.

사용법
  python run_daily.py              수집 + 분석 + 사이트 생성
  python run_daily.py --llm        Claude API 심층 분석까지(인증 필요, 하루 1회 캐시)
  python run_daily.py --no-collect 이미 저장된 오늘 데이터로 분석·사이트만 다시 생성
  python run_daily.py --date 2026-12-08 --no-collect   특정 날짜 기준으로 재생성
"""
from __future__ import annotations

import argparse
import sys
import traceback
from datetime import datetime, timedelta, timezone

from trend import analyze, build_site, llm, store
from trend.collectors import aladin, kyobo, yes24

KST = timezone(timedelta(hours=9))
COLLECTORS = {"kyobo": kyobo.collect, "yes24": yes24.collect, "aladin": aladin.collect}


def collect(date: str) -> dict:
    snap = {"date": date, "collected_at": datetime.now(KST).isoformat(timespec="seconds"), "stores": {}, "errors": {}}
    for name, fn in COLLECTORS.items():
        try:
            books = fn(analyze.N)
            snap["stores"][name] = [b.to_dict() for b in books]
            print(f"[수집] {analyze.STORE_NAMES[name]}: {len(books)}권")
        except Exception as e:  # 한 서점이 실패해도 나머지는 진행
            snap["errors"][name] = str(e)
            print(f"[수집 실패] {analyze.STORE_NAMES[name]}: {e}", file=sys.stderr)
            traceback.print_exc()
    # 실패한 서점은 이전 데이터로 채우지 않는다(변동 계산 왜곡 방지)
    return snap


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now(KST).strftime("%Y-%m-%d"))
    ap.add_argument("--no-collect", action="store_true")
    ap.add_argument("--llm", action="store_true", help="Claude API 심층 분석 실행")
    ap.add_argument("--llm-refresh", action="store_true", help="오늘 LLM 결과가 있어도 다시 실행")
    args = ap.parse_args()

    if args.no_collect:
        snap = store.load_snapshot(args.date)
        if not snap:
            sys.exit(f"{args.date} 스냅샷이 없습니다. --no-collect 없이 실행하세요.")
    else:
        snap = collect(args.date)
        if not snap["stores"]:
            sys.exit("모든 서점 수집에 실패했습니다.")
        print("[저장]", store.save_snapshot(snap))

    history = store.load_history(until=args.date)
    result = analyze.analyze(snap, history)

    ai = store.load_llm(args.date)
    if args.llm and (ai is None or args.llm_refresh):
        print("[LLM] Claude 심층 분석 실행 중… (웹 검색 포함, 수 분 걸릴 수 있음)")
        ai = llm.run(result)
        if ai:
            store.save_llm(args.date, ai)
            print("[LLM] 완료")
    result["ai"] = ai

    out = build_site.build(result)
    print("[사이트]", out)


if __name__ == "__main__":
    main()
