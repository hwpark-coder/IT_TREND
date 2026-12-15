"""IT 기획 레이더: 트렌드 신호 수집 → 기회 점수 → 저자 후보 → 사이트(radar_docs/) 생성.

사용법
  python run_radar.py               오늘 데이터 수집 + 사이트 생성 (처음 실행은 15분 안팎)
  python run_radar.py --rebuild     저장된 오늘 결과로 사이트만 다시 생성
  python run_radar.py --date 2026-12-15 --rebuild

선택 환경변수
  OPENALEX_API_KEY   논문 검색 한도가 늘어 모든 주제에서 한국 연구자를 찾는다(무료 발급)
  YOUTUBE_API_KEY    유튜버도 잠재 저자 후보로 찾는다(구글 클라우드에서 무료 발급, 하루 약 5,300 할당량 사용)
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from radar import analyze

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent
STORE = ROOT / "data" / "radar"
DOCS = ROOT / "radar_docs"
TEMPLATE = ROOT / "radar" / "site_template.html"


def build(result: dict) -> Path:
    d = DOCS / "data"
    d.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    (d / f"{result['date']}.js").write_text(
        f"(window.__RADAR__=window.__RADAR__||{{}})[{json.dumps(result['date'])}]={payload};\n", encoding="utf-8")
    dates = sorted((p.stem for p in d.glob("20*.js")), reverse=True)
    (d / "index.js").write_text(f"window.__RADAR_DATES__={json.dumps(dates)};\n", encoding="utf-8")
    shutil.copyfile(TEMPLATE, DOCS / "index.html")
    return DOCS / "index.html"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now(KST).strftime("%Y-%m-%d"))
    ap.add_argument("--rebuild", action="store_true")
    a = ap.parse_args()
    STORE.mkdir(parents=True, exist_ok=True)
    f = STORE / f"{a.date}.json"
    if a.rebuild:
        if not f.exists():
            sys.exit(f"{a.date} 결과가 없습니다. --rebuild 없이 실행하세요.")
        result = json.loads(f.read_text(encoding="utf-8"))
    else:
        print("[수집] 주제별 신호를 모읍니다…")
        result = analyze.collect(date.fromisoformat(a.date))
        f.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
        print("[저장]", f)
        if result["errors"]:
            print(f"[경고] 실패한 요청 {len(result['errors'])}건 (사이트 하단에 표시)")
    print("[사이트]", build(result))


if __name__ == "__main__":
    main()
