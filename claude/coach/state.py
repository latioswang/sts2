"""RunState: immutable snapshot of the current STS2 run.

The state is the only thing the coach needs to know besides the user's question.
We keep it tiny and round-trippable to JSON so it persists between launches and
can be passed straight into LLM prompts.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace, asdict
from pathlib import Path
from typing import Any


STATE_PATH = Path(".run_state.json")


@dataclass(frozen=True)
class RunState:
    character: str | None = None
    act: int | None = None
    floor: int | None = None
    hp: tuple[int, int] | None = None       # (current, max)
    gold: int | None = None
    relics: tuple[str, ...] = ()
    deck: tuple[str, ...] = ()              # '+' suffix = upgraded
    potions: tuple[str, ...] = ()
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        # tuple -> list for JSON
        for k, v in list(d.items()):
            if isinstance(v, tuple):
                d[k] = list(v)
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RunState:
        hp = d.get("hp")
        return cls(
            character=d.get("character"),
            act=d.get("act"),
            floor=d.get("floor"),
            hp=tuple(hp) if hp else None,  # type: ignore[arg-type]
            gold=d.get("gold"),
            relics=tuple(d.get("relics") or ()),
            deck=tuple(d.get("deck") or ()),
            potions=tuple(d.get("potions") or ()),
            notes=d.get("notes", "") or "",
        )


def load(path: Path = STATE_PATH) -> RunState:
    if not path.exists():
        return RunState()
    return RunState.from_dict(json.loads(path.read_text()))


def save(state: RunState, path: Path = STATE_PATH) -> None:
    path.write_text(json.dumps(state.to_dict(), indent=2))


# --- delta merge ---------------------------------------------------------

# A delta is a dict that may contain any subset of:
#   set: dict of fields to overwrite (character, act, floor, hp, gold, notes)
#   add: dict of list-fields to extend (relics, deck, potions)
#   remove: dict of list-fields to subtract by name
# The extractor LLM produces exactly this shape via the `update_run_state` tool.

_LIST_FIELDS = {"relics", "deck", "potions"}
_SCALAR_FIELDS = {"character", "act", "floor", "hp", "gold", "notes"}


def merge_delta(state: RunState, delta: dict[str, Any]) -> RunState:
    """Pure merge — returns a new RunState. Never mutates input."""
    sets = delta.get("set") or {}
    adds = delta.get("add") or {}
    removes = delta.get("remove") or {}

    updates: dict[str, Any] = {}
    for k, v in sets.items():
        if k not in _SCALAR_FIELDS:
            continue
        if k == "hp" and v is not None:
            updates[k] = tuple(v)
        else:
            updates[k] = v

    for k in _LIST_FIELDS:
        current = list(getattr(state, k))
        if k in adds:
            for item in adds[k] or []:
                current.append(item)
        if k in removes:
            for item in removes[k] or []:
                # remove first match; case-insensitive
                target = item.lower()
                for i, existing in enumerate(current):
                    if existing.lower() == target:
                        current.pop(i)
                        break
        if k in adds or k in removes:
            updates[k] = tuple(current)

    return replace(state, **updates)


def describe_delta(delta: dict[str, Any]) -> list[str]:
    """Render a delta as human-readable bullet lines for the [Δ ...] echo."""
    lines: list[str] = []
    for k, v in (delta.get("set") or {}).items():
        if k == "hp" and v:
            lines.append(f"hp -> {v[0]}/{v[1]}")
        else:
            lines.append(f"{k} -> {v}")
    for k, items in (delta.get("add") or {}).items():
        for item in items or []:
            lines.append(f"+{k[:-1] if k.endswith('s') else k} {item}")
    for k, items in (delta.get("remove") or {}).items():
        for item in items or []:
            lines.append(f"-{k[:-1] if k.endswith('s') else k} {item}")
    return lines
