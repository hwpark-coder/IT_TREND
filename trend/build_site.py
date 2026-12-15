"""분석 결과를 정적 사이트(docs/)로 내보낸다.

docs/index.html          대시보드(템플릿 복사)
docs/data/YYYY-MM-DD.js  날짜별 분석 결과 (window.__TREND__ 에 등록)
docs/data/index.js       보관된 날짜 목록
docs/covers/*.jpg        표지 이미지(게시된 사이트는 외부 이미지를 못 불러오므로 함께 저장)
file:// 로 열어도 동작하도록 fetch 대신 <script> 로드 방식을 쓴다.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from .collectors.common import fetch

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
TEMPLATE = Path(__file__).resolve().parent / "site_template.html"


def _save_covers(result: dict) -> None:
    cdir = DOCS / "covers"
    cdir.mkdir(parents=True, exist_ok=True)
    for b in result["books"]:
        url = b.get("cover")
        if not url:
            continue
        name = hashlib.md5(url.encode()).hexdigest()[:16] + ".jpg"
        path = cdir / name
        if not path.exists():
            try:
                data = fetch(url, retries=1, timeout=10)
                if data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG":
                    path.write_bytes(data)
            except Exception:
                continue
        if path.exists():
            b["cover_local"] = f"covers/{name}"


def build(result: dict) -> Path:
    data_dir = DOCS / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    _save_covers(result)
    payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    (data_dir / f"{result['date']}.js").write_text(
        f"(window.__TREND__=window.__TREND__||{{}})[{json.dumps(result['date'])}]={payload};\n", encoding="utf-8")
    dates = sorted((p.stem for p in data_dir.glob("20*.js")), reverse=True)
    (data_dir / "index.js").write_text(f"window.__TREND_DATES__={json.dumps(dates)};\n", encoding="utf-8")
    shutil.copyfile(TEMPLATE, DOCS / "index.html")
    return DOCS / "index.html"
