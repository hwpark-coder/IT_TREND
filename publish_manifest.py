"""아티팩트 재게시용 파일 목록을 만든다.

python publish_manifest.py          지난 게시 이후 바뀐 파일만(JSON 배열: [{"as":..., "path":...}])
python publish_manifest.py --all    docs/ 전체
python publish_manifest.py --mark   현재 상태를 '게시 완료'로 기록 (게시 성공 뒤 실행)

index.html, data/index.js 는 매번 포함한다.
표지(covers/)는 날짜별 통합 순위 10위 안 책의 것만 게시한다.
--new-covers  지난 게시 이후 새로 게시될 표지 파일 경로만 출력(게시 전 확인용)
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
STATE = ROOT / "data" / "published.json"
ALWAYS = {"index.html", "data/index.js"}


TOP_N = 10


def top_covers() -> set[str]:
    """날짜별 데이터 파일에서 통합 TOP_N 도서의 표지 경로를 모은다."""
    keep: set[str] = set()
    for f in (DOCS / "data").glob("20*.js"):
        t = f.read_text(encoding="utf-8")
        d = json.loads(t[t.index("=", t.index("]")) + 1:].rstrip().rstrip(";"))
        keep |= {b["cover_local"] for b in d["books"] if b.get("cover_local") and b["overall_rank"] <= TOP_N}
    return keep


def current() -> dict[str, str]:
    covers = top_covers()
    out = {}
    for p in sorted(DOCS.rglob("*")):
        rel = p.relative_to(DOCS).as_posix()
        if p.is_file() and (not rel.startswith("covers/") or rel in covers):
            out[rel] = hashlib.md5(p.read_bytes()).hexdigest()
    return out


def main() -> None:
    cur = current()
    if "--mark" in sys.argv:
        STATE.write_text(json.dumps(cur, indent=0), encoding="utf-8")
        print(f"기록 완료: {len(cur)}개 파일")
        return
    old = {} if "--all" in sys.argv or not STATE.exists() else json.loads(STATE.read_text(encoding="utf-8"))
    changed = [k for k, h in cur.items() if k in ALWAYS or old.get(k) != h]
    if "--new-covers" in sys.argv:
        print("\n".join(str(DOCS / k) for k in changed if k.startswith("covers/")))
        return
    print(json.dumps([{"as": k, "path": str(DOCS / k)} for k in changed], ensure_ascii=False))


if __name__ == "__main__":
    main()
