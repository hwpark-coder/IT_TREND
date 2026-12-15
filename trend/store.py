"""일자별 스냅샷 저장/불러오기. data/snapshots/YYYY-MM-DD.json"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SNAP_DIR = DATA / "snapshots"
LLM_DIR = DATA / "llm"


def save_snapshot(snap: dict) -> Path:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    path = SNAP_DIR / f"{snap['date']}.json"
    path.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def load_snapshot(date: str) -> dict | None:
    path = SNAP_DIR / f"{date}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def load_history(until: str | None = None, days: int = 400) -> list[dict]:
    """until 이하 날짜의 스냅샷을 오래된 순으로."""
    if not SNAP_DIR.exists():
        return []
    files = sorted(SNAP_DIR.glob("*.json"))
    if until:
        files = [f for f in files if f.stem <= until]
    return [json.loads(f.read_text(encoding="utf-8")) for f in files[-days:]]


def save_llm(date: str, data: dict) -> None:
    LLM_DIR.mkdir(parents=True, exist_ok=True)
    (LLM_DIR / f"{date}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def load_llm(date: str) -> dict | None:
    path = LLM_DIR / f"{date}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
