#!/usr/bin/env python3
"""
Build the entire KB from spire-codex ground truth JSON.

Usage:
    python build_from_ground_truth.py /path/to/spire-codex/data/eng

This rebuilds all data-driven articles (cards, relics, potions, monsters,
encounters, events, characters) while preserving manually-written strategy
articles (archetypes, guides, mechanics, boss playbooks).
"""
import json, os, sys, re, shutil
from pathlib import Path

DATA_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/spire-codex-main/data/eng")
KB_ROOT = Path(__file__).parent
WIKI_ROOT = KB_ROOT / "wiki"

# What to preserve (manually-written strategy content)
PRESERVE_DIRS = {
    "characters",      # keep strategy guides; we'll add _reference sheets
    "archetypes",
    "guides",
    "mechanics",
    "systems",
    "acts",
    "bosses",
    "elites",
}

# Rarity / type ordering
CARD_RARITY_ORDER = {"Basic": 0, "Common": 1, "Uncommon": 2, "Rare": 3, "Ancient": 4, "Event": 5, "Curse": 6, "Status": 7, "Token": 8, "Quest": 9}
CARD_TYPE_ORDER = {"Attack": 0, "Skill": 1, "Power": 2, "Curse": 3, "Status": 4, "Quest": 5}
RELIC_RARITY_ORDER = {"Starter": 0, "Common": 1, "Uncommon": 2, "Rare": 3, "Ancient": 4, "Shop": 5, "Event": 6, "None": 7}
POTION_RARITY_ORDER = {"Common": 0, "Uncommon": 1, "Rare": 2, "Event": 3, "Token": 4}

COLOR_TO_NAME = {
    "ironclad": "Ironclad",
    "silent": "Silent",
    "defect": "Defect",
    "necrobinder": "Necrobinder",
    "regent": "Regent",
    "colorless": "Colorless",
    "curse": "Curse",
    "status": "Status",
    "event": "Event",
    "quest": "Quest",
    "token": "Token",
}


def clean_bbcode(text):
    if not text:
        return ""
    text = re.sub(r'\[(gold|red|blue|green|purple|aqua|pink|orange|b|i|sine|jitter|font_size=\d+)\](.*?)\[/\1\]', r'\2', text)
    text = re.sub(r'\[/?(gold|red|blue|green|purple|aqua|pink|orange|b|i|sine|jitter|thinky_dots)\]', '', text)
    text = re.sub(r'\[font_size=\d+\]', '', text)
    text = text.replace("\n", " ")
    return text.strip()


def load_json(name):
    with open(DATA_DIR / f"{name}.json") as f:
        return json.load(f)


def ensure_dir(path):
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        f.write(content)


# ---------------------------------------------------------------------------
# CARDS
# ---------------------------------------------------------------------------
def build_cards(cards):
    d = ensure_dir(WIKI_ROOT / "cards")
    # Group by color
    by_color = {}
    for c in cards:
        color = c.get("color") or "unknown"
        by_color.setdefault(color, []).append(c)

    for color, pool in by_color.items():
        name = COLOR_TO_NAME.get(color, color.title())
        sorted_cards = sorted(pool, key=lambda c: (
            CARD_RARITY_ORDER.get(c.get("rarity", ""), 99),
            CARD_TYPE_ORDER.get(c.get("type", ""), 99),
            c["name"],
        ))
        lines = [f"# {name} Card Pool", "", f"> {len(sorted_cards)} cards", ""]
        cur_rarity = None
        for c in sorted_cards:
            rarity = c.get("rarity", "")
            if rarity != cur_rarity:
                cur_rarity = rarity
                lines.append(f"## {rarity}")
                lines.append("")
            cost = c.get("cost")
            cost_str = str(cost) if cost is not None else "—"
            ctype = c.get("type", "")
            target = c.get("target") or "—"
            desc = clean_bbcode(c.get("description", ""))
            upg = clean_bbcode(c.get("upgrade_description", ""))
            kws = ", ".join(c.get("keywords") or [])
            dmg = c.get("damage")
            blk = c.get("block")
            stats = []
            if dmg is not None:
                stats.append(f"DMG {dmg}")
            if blk is not None:
                stats.append(f"BLK {blk}")
            stats_str = f" ({', '.join(stats)})" if stats else ""
            lines.append(f"- **{c['name']}** — {cost_str}⚡, {rarity} {ctype}{stats_str}")
            lines.append(f"  - Target: {target}")
            if desc:
                lines.append(f"  - {desc}")
            if upg and upg != desc:
                lines.append(f"  - Upgrade: {upg}")
            if kws:
                lines.append(f"  - Keywords: {kws}")
            lines.append("")
        write_file(d / f"{name.lower().replace(' ', '_')}_cards.md", "\n".join(lines))

    # Index
    idx = ["# Card Database", "", f"> {len(cards)} total cards", "", "## By Character/Pool", ""]
    for color in ["ironclad", "silent", "defect", "necrobinder", "regent", "colorless", "curse", "status", "event", "quest", "token"]:
        if color in by_color:
            name = COLOR_TO_NAME.get(color, color.title())
            idx.append(f"- [{name}](cards/{name.lower().replace(' ', '_')}_cards.md) — {len(by_color[color])} cards")
    write_file(d / "index.md", "\n".join(idx))
    print(f"[cards] {len(cards)} cards → {len(by_color)} articles")


# ---------------------------------------------------------------------------
# RELICS
# ---------------------------------------------------------------------------
def build_relics(relics):
    d = ensure_dir(WIKI_ROOT / "relics")
    by_pool = {}
    for r in relics:
        pool = r.get("pool") or "shared"
        by_pool.setdefault(pool, []).append(r)

    for pool, pool_relics in by_pool.items():
        name = COLOR_TO_NAME.get(pool, pool.title())
        sorted_relics = sorted(pool_relics, key=lambda r: (
            RELIC_RARITY_ORDER.get(r.get("rarity_key", ""), 99),
            r["name"],
        ))
        lines = [f"# {name} Relics", "", f"> {len(sorted_relics)} relics", ""]
        cur_rarity = None
        for r in sorted_relics:
            rarity = r.get("rarity_key", "")
            if rarity != cur_rarity:
                cur_rarity = rarity
                lines.append(f"## {rarity}")
                lines.append("")
            desc = clean_bbcode(r.get("description", ""))
            price = r.get("merchant_price")
            price_str = ""
            if price:
                price_str = f" (Shop: {price['base']}g)"
            lines.append(f"- **{r['name']}** — {rarity}{price_str}")
            if desc:
                lines.append(f"  - {desc}")
            lines.append("")
        write_file(d / f"{name.lower()}_relics.md", "\n".join(lines))

    idx = ["# Relic Database", "", f"> {len(relics)} total relics", "", "## By Pool", ""]
    for pool in ["ironclad", "silent", "defect", "necrobinder", "regent", "shared"]:
        if pool in by_pool:
            name = COLOR_TO_NAME.get(pool, pool.title())
            idx.append(f"- [{name}](relics/{name.lower()}_relics.md) — {len(by_pool[pool])} relics")
    write_file(d / "index.md", "\n".join(idx))
    print(f"[relics] {len(relics)} relics → {len(by_pool)} articles")


# ---------------------------------------------------------------------------
# POTIONS
# ---------------------------------------------------------------------------
def build_potions(potions):
    d = ensure_dir(WIKI_ROOT / "potions")
    by_pool = {}
    for p in potions:
        pool = p.get("pool") or "shared"
        by_pool.setdefault(pool, []).append(p)

    for pool, pool_potions in by_pool.items():
        name = COLOR_TO_NAME.get(pool, pool.title())
        sorted_potions = sorted(pool_potions, key=lambda p: (
            POTION_RARITY_ORDER.get(p.get("rarity", ""), 99),
            p["name"],
        ))
        lines = [f"# {name} Potions", "", f"> {len(sorted_potions)} potions", ""]
        cur_rarity = None
        for p in sorted_potions:
            rarity = p.get("rarity", "")
            if rarity != cur_rarity:
                cur_rarity = rarity
                lines.append(f"## {rarity}")
                lines.append("")
            desc = clean_bbcode(p.get("description", ""))
            lines.append(f"- **{p['name']}** — {rarity}")
            if desc:
                lines.append(f"  - {desc}")
            lines.append("")
        write_file(d / f"{name.lower()}_potions.md", "\n".join(lines))

    idx = ["# Potion Database", "", f"> {len(potions)} total potions", "", "## By Pool", ""]
    for pool in ["ironclad", "silent", "defect", "necrobinder", "regent", "shared", "event"]:
        if pool in by_pool:
            name = COLOR_TO_NAME.get(pool, pool.title())
            idx.append(f"- [{name}](potions/{name.lower()}_potions.md) — {len(by_pool[pool])} potions")
    write_file(d / "index.md", "\n".join(idx))
    print(f"[potions] {len(potions)} potions → {len(by_pool)} articles")


# ---------------------------------------------------------------------------
# MONSTERS (with attack patterns!)
# ---------------------------------------------------------------------------
def describe_pattern(pattern):
    """Human-readable attack pattern summary."""
    if not pattern:
        return "Unknown pattern"
    ptype = pattern.get("type", "unknown")
    desc = pattern.get("description", "")
    if desc:
        return desc
    if ptype == "cycle":
        states = pattern.get("states", [])
        moves = [s.get("move_id", "?") for s in states]
        return f"Cycle: {' → '.join(moves)}"
    if ptype == "random":
        return "Random move selection"
    if ptype == "conditional":
        return "Conditional move selection"
    return f"{ptype} pattern"


def build_monsters(monsters):
    d = ensure_dir(WIKI_ROOT / "monsters")
    # Group by act inferred from encounters
    by_act = {}
    other = []
    for m in monsters:
        acts = set()
        for enc in m.get("encounters") or []:
            act = enc.get("act")
            if act:
                acts.add(act)
        if not acts:
            other.append(m)
        else:
            for act in acts:
                by_act.setdefault(act, []).append(m)

    for act, pool in by_act.items():
        safe_act = re.sub(r"[^\w\s-]", "", act).replace(" ", "_").lower()
        lines = [f"# Monsters: {act}", "", f"> {len(pool)} monsters", ""]
        for m in sorted(pool, key=lambda x: x["name"]):
            hp = m.get("min_hp")
            hp_max = m.get("max_hp")
            hp_str = f"HP {hp}" if hp == hp_max else f"HP {hp}-{hp_max}"
            mtype = m.get("type", "Normal")
            lines.append(f"## {m['name']}")
            lines.append(f"- {hp_str}, Type: {mtype}")
            pattern = describe_pattern(m.get("attack_pattern"))
            lines.append(f"- Pattern: {pattern}")
            # Moves
            moves = m.get("moves") or []
            if moves:
                lines.append("- Moves:")
                for mv in moves:
                    intent = mv.get("intent", "?")
                    mv_name = mv.get("name", mv.get("id", "?"))
                    lines.append(f"  - {mv_name} ({intent})")
            # Innate powers
            innate = m.get("innate_powers")
            if innate:
                lines.append(f"- Innate: {innate}")
            lines.append("")
        write_file(d / f"{safe_act}.md", "\n".join(lines))

    if other:
        lines = ["# Monsters: Other / Event", "", f"> {len(other)} monsters", ""]
        for m in sorted(other, key=lambda x: x["name"]):
            lines.append(f"## {m['name']}")
            lines.append(f"- Type: {m.get('type', 'Normal')}")
            lines.append("")
        write_file(d / "other.md", "\n".join(lines))

    idx = ["# Monster Database", "", f"> {len(monsters)} total monsters", "", "## By Act", ""]
    for act in sorted(by_act.keys()):
        safe = re.sub(r"[^\w\s-]", "", act).replace(" ", "_").lower()
        idx.append(f"- [{act}](monsters/{safe}.md) — {len(by_act[act])} monsters")
    if other:
        idx.append("- [Other / Event](monsters/other.md) — {0} monsters".format(len(other)))
    write_file(d / "index.md", "\n".join(idx))
    print(f"[monsters] {len(monsters)} monsters → {len(by_act) + (1 if other else 0)} articles")


# ---------------------------------------------------------------------------
# ENCOUNTERS
# ---------------------------------------------------------------------------
def build_encounters(encounters):
    d = ensure_dir(WIKI_ROOT / "encounters")
    by_act = {}
    for e in encounters:
        act = e.get("act") or "Other"
        by_act.setdefault(act, []).append(e)

    for act, pool in by_act.items():
        safe = re.sub(r"[^\w\s-]", "", act).replace(" ", "_").lower()
        lines = [f"# Encounters: {act}", "", f"> {len(pool)} encounters", ""]
        for e in sorted(pool, key=lambda x: x["name"]):
            room = e.get("room_type", "?")
            weak = " (Weak)" if e.get("is_weak") else ""
            mons = ", ".join(m["name"] for m in (e.get("monsters") or []))
            lines.append(f"## {e['name']}{weak}")
            lines.append(f"- Type: {room}")
            if mons:
                lines.append(f"- Monsters: {mons}")
            lines.append("")
        write_file(d / f"{safe}.md", "\n".join(lines))

    idx = ["# Encounter Database", "", f"> {len(encounters)} total encounters", "", "## By Act", ""]
    for act in sorted(by_act.keys()):
        safe = re.sub(r"[^\w\s-]", "", act).replace(" ", "_").lower()
        idx.append(f"- [{act}](encounters/{safe}.md) — {len(by_act[act])} encounters")
    write_file(d / "index.md", "\n".join(idx))
    print(f"[encounters] {len(encounters)} encounters → {len(by_act)} articles")


# ---------------------------------------------------------------------------
# EVENTS
# ---------------------------------------------------------------------------
def build_events(events):
    d = ensure_dir(WIKI_ROOT / "events")
    by_act = {}
    for e in events:
        act = e.get("act") or "Other"
        by_act.setdefault(act, []).append(e)

    for act, pool in by_act.items():
        safe = re.sub(r"[^\w\s-]", "", act).replace(" ", "_").lower()
        lines = [f"# Events: {act}", "", f"> {len(pool)} events", ""]
        for e in sorted(pool, key=lambda x: x["name"]):
            etype = e.get("type", "Event")
            lines.append(f"## {e['name']}")
            lines.append(f"- Type: {etype}")
            desc = clean_bbcode(e.get("description", ""))
            if desc:
                lines.append(f"- {desc}")
            # Options from initial page
            pages = e.get("pages") or []
            initial = next((p for p in pages if p.get("id") == "INITIAL"), None)
            if not initial and pages:
                initial = pages[0]
            opts = initial.get("options") if initial else None
            if opts:
                lines.append("- Choices:")
                for opt in opts:
                    opt_desc = clean_bbcode(opt.get("description", ""))
                    lines.append(f"  - **{opt.get('title', '?')}**: {opt_desc}")
            lines.append("")
        write_file(d / f"{safe}.md", "\n".join(lines))

    idx = ["# Event Database", "", f"> {len(events)} total events", "", "## By Act/Region", ""]
    for act in sorted(by_act.keys()):
        safe = re.sub(r"[^\w\s-]", "", act).replace(" ", "_").lower()
        idx.append(f"- [{act}](events/{safe}.md) — {len(by_act[act])} events")
    write_file(d / "index.md", "\n".join(idx))
    print(f"[events] {len(events)} events → {len(by_act)} articles")


# ---------------------------------------------------------------------------
# CHARACTER REFERENCE SHEETS
# ---------------------------------------------------------------------------
def build_characters(characters):
    d = ensure_dir(WIKI_ROOT / "characters")
    for c in characters:
        name = c["name"].replace("The ", "")
        lines = [
            f"# {c['name']} — Reference Sheet",
            "",
            f"> {clean_bbcode(c.get('description', ''))}",
            "",
            "## Starting Stats",
            f"- HP: {c.get('starting_hp', '?')}",
            f"- Gold: {c.get('starting_gold', '?')}",
            f"- Energy: {c.get('max_energy', '?')}/turn",
            f"- Orb Slots: {c.get('orb_slots', 'N/A')}",
            f"- Unlocks After: {c.get('unlocks_after', 'Starter')}",
            "",
            "## Starting Deck",
        ]
        for card in c.get("starting_deck") or []:
            lines.append(f"- {card}")
        lines.append("")
        lines.append("## Starting Relic")
        for relic in c.get("starting_relics") or []:
            lines.append(f"- {relic}")
        lines.append("")
        write_file(d / f"{name.lower()}_reference.md", "\n".join(lines))

    idx_lines = []
    for c in characters:
        name = c["name"].replace("The ", "")
        idx_lines.append(f"- [{c['name']} Reference](characters/{name.lower()}_reference.md)")
    # Keep existing character strategy guides in index
    write_file(d / "index.md", "\n".join(idx_lines))
    print(f"[characters] {len(characters)} reference sheets")


# ---------------------------------------------------------------------------
# CLEANUP: remove old data-driven articles before rebuilding
# ---------------------------------------------------------------------------
def clean_data_dirs():
    """Remove previously-generated data directories so we start fresh."""
    for subdir in ["cards", "relics", "potions", "monsters", "encounters", "events"]:
        path = WIKI_ROOT / subdir
        if path.exists():
            shutil.rmtree(path)
            print(f"[clean] removed {path}")


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------
def main():
    if not DATA_DIR.exists():
        print(f"ERROR: Data directory not found: {DATA_DIR}")
        print("Clone spire-codex and point to its data/eng directory.")
        sys.exit(1)

    clean_data_dirs()

    cards = load_json("cards")
    build_cards(cards)

    relics = load_json("relics")
    build_relics(relics)

    potions = load_json("potions")
    build_potions(potions)

    monsters = load_json("monsters")
    build_monsters(monsters)

    encounters = load_json("encounters")
    build_encounters(encounters)

    events = load_json("events")
    build_events(events)

    characters = load_json("characters")
    build_characters(characters)

    print("\n✅ Ground-truth KB rebuilt.")


if __name__ == "__main__":
    main()
