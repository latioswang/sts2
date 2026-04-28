"""Append-only action log at data/history.jsonl.

One line per turn. Lets the web UI (and future audits) reconstruct the
chronology of what was asked, how state changed, and what the coach said.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


HISTORY_PATH = Path("data/history.jsonl")


@dataclass(frozen=True)
class Turn:
    ts: str
    user_message: str
    delta: dict[str, Any] = field(default_factory=dict)
    question: str = ""
    answer: str = ""
    chunk_ids: list[str] = field(default_factory=list)
    image: bool = False


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def append(turn: Turn) -> None:
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with HISTORY_PATH.open("a") as f:
        f.write(json.dumps(asdict(turn), ensure_ascii=False) + "\n")


def read_all() -> list[Turn]:
    if not HISTORY_PATH.exists():
        return []
    out: list[Turn] = []
    for line in HISTORY_PATH.read_text().splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        out.append(Turn(**d))
    return out


def clear() -> None:
    if HISTORY_PATH.exists():
        HISTORY_PATH.unlink()
