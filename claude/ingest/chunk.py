"""data/raw/<lang>/*.json + data/manual/*.md  -->  data/chunks.jsonl

The codex JSON files are arrays of structured records; this module renders
each record into a compact, searchable text chunk. One JSON entry → one
chunk. Chunk IDs are derived from the codex `id` field (lowercased) so they
remain stable across re-fetches.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Iterable


RAW = Path("data/raw")
MANUAL = Path("data/manual")
OUT = Path("data/chunks.jsonl")

CHARACTERS = ("ironclad", "silent", "necrobinder", "regent", "defect")

# strip BBCode-ish markup like [gold]…[/gold], [blue], [/red]
_BBCODE_RE = re.compile(r"\[/?[a-zA-Z][a-zA-Z0-9_]*\]")


def clean(text: str | None) -> str:
    if not text:
        return ""
    return _BBCODE_RE.sub("", text).strip()


def _norm_char(value: str | None) -> str | None:
    if not value:
        return None
    v = value.lower()
    if v in ("shared", "neutral", "colorless", "any"):
        return None
    if v in CHARACTERS:
        return v
    return None


# --- per-kind renderers ----------------------------------------------------
# Each returns (title, text, character_or_none). Text should be plain
# Markdown-light: short lines, no markup tags.


def render_card(c: dict) -> tuple[str, str, str | None]:
    name = c.get("name", c["id"])
    cost = c.get("cost")
    cost_str = "X" if c.get("is_x_cost") else ("X*" if c.get("is_x_star_cost") else cost)
    parts = [
        f"{name} ({c.get('color') or 'neutral'} · {c.get('type','?')} · {c.get('rarity','?')} · cost {cost_str})",
        f"Effect: {clean(c.get('description'))}",
    ]
    if c.get("damage") is not None:
        parts.append(f"Damage: {c['damage']}" + (f" × {c['hit_count']}" if c.get("hit_count") else ""))
    if c.get("block") is not None:
        parts.append(f"Block: {c['block']}")
    pa = c.get("powers_applied") or []
    if pa:
        parts.append(
            "Powers applied: "
            + ", ".join(f"{p.get('power')} {p.get('amount')}" for p in pa if p.get("power"))
        )
    if c.get("cards_draw"):
        parts.append(f"Draw: {c['cards_draw']}")
    if c.get("energy_gain"):
        parts.append(f"Energy gain: {c['energy_gain']}")
    if c.get("hp_loss"):
        parts.append(f"HP loss: {c['hp_loss']}")
    if c.get("keywords"):
        parts.append(f"Keywords: {', '.join(c['keywords'])}")
    if c.get("tags"):
        parts.append(f"Tags: {', '.join(c['tags'])}")
    if c.get("upgrade_description"):
        parts.append(f"Upgrade: {clean(c['upgrade_description'])}")
    return name, "\n".join(parts), _norm_char(c.get("color"))


def render_relic(r: dict) -> tuple[str, str, str | None]:
    name = r.get("name", r["id"])
    rarity = r.get("rarity") or r.get("rarity_key") or "?"
    pool = r.get("pool") or "shared"
    parts = [
        f"{name} (Relic · {rarity} · pool: {pool})",
        f"Effect: {clean(r.get('description'))}",
    ]
    flavor = clean(r.get("flavor"))
    if flavor and "future" not in flavor.lower():
        parts.append(f"Flavor: {flavor}")
    mp = r.get("merchant_price") or {}
    if mp.get("base"):
        parts.append(f"Shop price: ~{mp['base']}g (range {mp.get('min','?')}-{mp.get('max','?')})")
    if r.get("notes"):
        parts.append(f"Notes: {clean(r['notes'])}")
    return name, "\n".join(parts), _norm_char(pool)


def render_potion(p: dict) -> tuple[str, str, str | None]:
    name = p.get("name", p["id"])
    pool = p.get("pool") or "shared"
    return (
        name,
        f"{name} (Potion · {p.get('rarity','?')} · pool: {pool})\nEffect: {clean(p.get('description'))}",
        _norm_char(pool),
    )


def render_monster(m: dict) -> tuple[str, str, str | None]:
    name = m.get("name", m["id"])
    parts = [f"{name} (Monster · {m.get('type','?')})"]
    if m.get("min_hp") or m.get("max_hp"):
        parts.append(f"HP: {m.get('min_hp')}–{m.get('max_hp')}")
    if m.get("min_hp_ascension") or m.get("max_hp_ascension"):
        parts.append(f"HP (ascension): {m.get('min_hp_ascension')}–{m.get('max_hp_ascension')}")
    moves = m.get("moves") or []
    if moves:
        rendered = []
        for mv in moves[:24]:
            mv_name = mv.get("name") or mv.get("id", "?")
            intent = mv.get("intent") or "?"
            rendered.append(f"{mv_name} ({intent})")
        parts.append("Moves: " + "; ".join(rendered))
    dv = m.get("damage_values")
    if dv:
        parts.append(f"Damage values: {dv}")
    bv = m.get("block_values")
    if bv:
        parts.append(f"Block values: {bv}")
    ip = m.get("innate_powers") or []
    if ip:
        rendered = [f"{p.get('power','?')} {p.get('amount','')}".strip() for p in ip]
        parts.append("Innate powers: " + ", ".join(rendered))
    ap = m.get("attack_pattern")
    if ap:
        desc = ap.get("description") or ap.get("type")
        if desc:
            parts.append(f"Attack pattern: {desc}")
    enc = m.get("encounters") or []
    if enc:
        rendered = []
        for e in enc[:8]:
            tag = f"{e.get('encounter_name','?')} ({e.get('room_type','?')}"
            if e.get("act"):
                tag += f", {e['act']}"
            tag += ")"
            rendered.append(tag)
        parts.append("Appears in: " + "; ".join(rendered))
    return name, "\n".join(parts), None


def render_encounter(e: dict) -> tuple[str, str, str | None]:
    name = e.get("name", e["id"])
    parts = [f"{name} (Encounter · {e.get('room_type','?')}" + (f", {e['act']}" if e.get("act") else "") + ")"]
    monsters = e.get("monsters") or []
    if monsters:
        parts.append("Monsters: " + ", ".join(m.get("name", m.get("id", "?")) for m in monsters))
    if e.get("tags"):
        parts.append(f"Tags: {', '.join(e['tags'])}")
    if e.get("loss_text"):
        parts.append(f"Loss text: {clean(e['loss_text'])}")
    return name, "\n".join(parts), None


def render_event(ev: dict) -> tuple[str, str, str | None]:
    name = ev.get("name", ev["id"])
    parts = [f"{name} (Event" + (f" · {ev['act']}" if ev.get("act") else "") + ")"]
    desc = clean(ev.get("description"))
    if desc:
        parts.append(f"Setup: {desc}")
    pre = ev.get("preconditions")
    if pre:
        parts.append(f"Preconditions: {pre}")
    opts = ev.get("options") or []
    if opts:
        rendered = []
        for o in opts:
            t = o.get("title") or o.get("id", "?")
            d = clean(o.get("description"))
            rendered.append(f"- {t}: {d}" if d else f"- {t}")
        parts.append("Options:\n" + "\n".join(rendered))
    return name, "\n".join(parts), None


def render_power(p: dict) -> tuple[str, str, str | None]:
    name = p.get("name", p["id"])
    return (
        name,
        f"{name} (Power · {p.get('type','?')} · stack: {p.get('stack_type','?')})\nEffect: {clean(p.get('description'))}",
        None,
    )


def render_character(c: dict) -> tuple[str, str, str | None]:
    name = c.get("name", c["id"])
    parts = [
        f"{name} (Character)",
        clean(c.get("description")),
        f"Starting HP: {c.get('starting_hp','?')}",
        f"Starting gold: {c.get('starting_gold','?')}",
        f"Max energy: {c.get('max_energy','?')}",
    ]
    if c.get("orb_slots"):
        parts.append(f"Orb slots: {c['orb_slots']}")
    deck = c.get("starting_deck") or []
    if deck:
        from collections import Counter

        counts = Counter(deck)
        parts.append("Starting deck: " + ", ".join(f"{n}× {nm}" for nm, n in counts.most_common()))
    relics = c.get("starting_relics") or []
    if relics:
        parts.append("Starting relics: " + ", ".join(relics))
    if c.get("unlocks_after"):
        parts.append(f"Unlocks after: {c['unlocks_after']}")
    return name, "\n".join(p for p in parts if p), c["id"].lower() if c.get("id") else None


def render_generic(d: dict) -> tuple[str, str, str | None]:
    """Fallback for kinds without a dedicated renderer (intents/keywords/etc.)."""
    name = d.get("name") or d.get("id", "?")
    desc = clean(d.get("description"))
    parts = [name]
    if desc:
        parts.append(desc)
    for k, v in d.items():
        if k in ("id", "name", "description", "description_raw", "image_url", "beta_image_url"):
            continue
        if isinstance(v, (str, int, float)) and v not in ("", None):
            parts.append(f"{k}: {clean(str(v))}")
    return name, "\n".join(parts), None


RENDERERS: dict[str, Callable[[dict], tuple[str, str, str | None]]] = {
    "cards": render_card,
    "relics": render_relic,
    "potions": render_potion,
    "monsters": render_monster,
    "encounters": render_encounter,
    "events": render_event,
    "powers": render_power,
    "characters": render_character,
}


# --- chunk emitters --------------------------------------------------------


def _entity_chunks() -> Iterable[dict]:
    if not RAW.exists():
        return
    # Walk one language tree (the only one fetched). We accept either
    # data/raw/eng/cards.json or data/raw/cards.json (legacy flat layout).
    for json_file in sorted(RAW.rglob("*.json")):
        kind = json_file.stem
        renderer = RENDERERS.get(kind, render_generic)
        try:
            data = json.loads(json_file.read_text())
        except json.JSONDecodeError:
            continue
        if not isinstance(data, list):
            data = list(data.values()) if isinstance(data, dict) else []
        for entry in data:
            if not isinstance(entry, dict):
                continue
            entry_id = entry.get("id") or entry.get("name")
            if not entry_id:
                continue
            try:
                title, text, character = renderer(entry)
            except Exception:
                continue
            if not text.strip():
                continue
            yield {
                "id": f"{kind}:{str(entry_id).lower()}",
                "kind": kind,
                "character": character,
                "patch": None,
                "title": title,
                "text": text,
                "url": "",
            }


def _split_h2(md: str) -> list[tuple[str, str]]:
    parts = re.split(r"\n##\s+", "\n" + md)
    out: list[tuple[str, str]] = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        first, _, rest = p.partition("\n")
        out.append((first.strip(), rest.strip()))
    return out


def _detect_manual_character(text: str, hint: str = "") -> str | None:
    h = hint.lower()
    for c in CHARACTERS:
        if c in h:
            return c
    t = text.lower()
    counts = {c: t.count(c) for c in CHARACTERS}
    counts = {c: n for c, n in counts.items() if n > 0}
    return max(counts.items(), key=lambda kv: kv[1])[0] if counts else None


def _manual_chunks() -> Iterable[dict]:
    if not MANUAL.exists():
        return
    for f in sorted(MANUAL.glob("*.md")):
        md = f.read_text().strip()
        if not md:
            continue
        sections = _split_h2(md)
        if len(sections) <= 1:
            yield {
                "id": f"manual:{f.stem}",
                "kind": "manual",
                "character": _detect_manual_character(md, f.stem),
                "patch": None,
                "title": f.stem,
                "text": md,
                "url": "",
            }
        else:
            for i, (head, body) in enumerate(sections):
                if not body:
                    continue
                yield {
                    "id": f"manual:{f.stem}#{i:02d}",
                    "kind": "manual",
                    "character": _detect_manual_character(body, head),
                    "patch": None,
                    "title": head,
                    "text": f"{head}\n\n{body}",
                    "url": "",
                }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with OUT.open("w") as out:
        for chunk in _entity_chunks():
            out.write(json.dumps(chunk, ensure_ascii=False) + "\n")
            n += 1
        for chunk in _manual_chunks():
            out.write(json.dumps(chunk, ensure_ascii=False) + "\n")
            n += 1
    print(f"wrote {n} chunks -> {OUT}")


if __name__ == "__main__":
    main()
