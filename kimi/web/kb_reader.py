"""KB Article Selector — picks relevant wiki articles based on run state."""

import os
import re
from pathlib import Path
from typing import List, Dict

KB_ROOT = Path(__file__).parent.parent  # sts2/kimi/
WIKI_ROOT = KB_ROOT / "wiki"
INDEX_PATH = KB_ROOT / "index.md"
AGENTS_PATH = KB_ROOT / ".kimi" / "AGENTS.md"


def normalize_name(name: str) -> str:
    """Normalize article name for matching."""
    name = name.replace("-", " ").replace("_", " ")
    name = re.sub(r"\s+", " ", name).strip()
    return name.lower()


def list_articles() -> Dict[str, Path]:
    """Return mapping of article name -> file path.
    
    For files in subdirectories, includes the parent dir name so e.g.
    monsters/act_1_-_overgrowth.md  ->  'act 1 overgrowth monsters'
    """
    articles = {}
    if WIKI_ROOT.exists():
        for path in WIKI_ROOT.rglob("*.md"):
            stem = normalize_name(path.stem)
            # Include parent directory name for disambiguation
            rel = path.relative_to(WIKI_ROOT)
            if len(rel.parts) > 1:
                parent = normalize_name(rel.parts[0])
                # Register both short and long names
                articles[stem] = path
                articles[f"{stem} {parent}"] = path
            else:
                articles[stem] = path
    return articles


def read_article(path: Path) -> str:
    """Read article content with a header."""
    try:
        content = path.read_text(encoding="utf-8")
        return f"--- START {path.stem} ---\n{content}\n--- END {path.stem} ---\n"
    except Exception:
        return ""


def select_articles(state: dict) -> List[str]:
    """Pick relevant article texts based on run state."""
    articles = list_articles()
    selected: List[str] = []
    selected_names: set = set()

    def pick(name: str):
        key = normalize_name(name)
        if key in selected_names:
            return
        path = articles.get(key)
        if path:
            selected.append(read_article(path))
            selected_names.add(key)

    character = (state.get("character") or "Ironclad").lower()
    act = str(state.get("act", "1"))
    screen = (state.get("screen") or "").lower()
    enemies = (state.get("enemies") or "").lower()
    deck = (state.get("deck") or "").lower()
    question = (state.get("question") or "").lower()

    # 1. Always include character article + card pool
    pick(character)
    # Include card pool for card reward / shop / early deck decisions
    if screen in ("card reward", "shop", "combat", "reward") or \
       any(kw in question for kw in ("pick", "reward", "card", "deck", "draft", "shop")):
        pick(f"{character} cards")
        pick("colorless cards")
        pick("curse cards")

    # Include relics when at relic reward or asking about relics
    if screen in ("relic reward", "boss", "shop") or \
       any(kw in question for kw in ("relic", "relics", "boss reward", "chest")):
        pick(f"{character} relics")
        pick("shared relics")

    # Include potions when asking about potions or at shop
    if screen in ("shop", "combat") or \
       any(kw in question for kw in ("potion", "potions", "drink", "throw")):
        pick(f"{character} potions")
        pick("shared potions")

    # Include monsters & encounters when in combat
    if screen in ("combat", "map") or any(kw in question for kw in ("enemy", "enemies", "fight", "combat")):
        if act == "1":
            pick("act 1 overgrowth monsters")
            pick("act 1 underdocks monsters")
            pick("act 1 overgrowth encounters")
            pick("act 1 underdocks encounters")
        elif act == "2":
            pick("act 2 hive monsters")
            pick("act 2 hive encounters")
        elif act == "3":
            pick("act 3 glory monsters")
            pick("act 3 glory encounters")

    # Include events when at an event
    if screen == "event" or any(kw in question for kw in ("event", "events", "should i")):
        if act == "1":
            pick("act 1 overgrowth underdocks events")
            pick("act 1 overgrowth events")
            pick("underdocks events")
        elif act == "2":
            pick("act 2 hive events")
        elif act == "3":
            pick("act 3 glory events")

    # 2. Act overview
    pick(f"act {act} overview")
    if screen in ("combat", "reward", "map"):
        pick(f"act {act} route priority")

    # 3. Boss / Elite articles
    boss_names = {
        "guardian": "the guardian",
        "hexaghost": "hexaghost",
        "slime": "slime boss",
        "automaton": "bronze automaton",
        "champ": "the champ",
        "collector": "the collector",
        "awakened": "awakened one",
        "donu": "donu and deca",
        "deca": "donu and deca",
        "time eater": "time eater",
        "heart": "act 4",
    }
    for keyword, article in boss_names.items():
        if keyword in enemies or keyword in question:
            pick(article)
            # Also include act boss overview
            pick(f"act {act} bosses")

    elite_names = {
        "book of stabbing": "book of stabbing",
        "gremlin leader": "gremlin leader",
        "taskmaster": "taskmaster",
        "giant head": "giant head",
        "nemesis": "nemesis",
        "reptomancer": "reptomancer",
    }
    for keyword, article in elite_names.items():
        if keyword in enemies or keyword in question:
            pick(article)
            pick(f"act {act} elites and hallways")

    # 4. Character mechanics
    mechanic_map = {
        "ironclad": ["exhaust mechanic", "damage mitigation"],
        "silent": ["sly", "damage mitigation"],
        "necrobinder": ["doom", "osty", "souls", "damage mitigation"],
        "regent": ["stars", "forge", "minions", "damage mitigation"],
        "defect": ["orb control", "focus scaling", "damage mitigation"],
    }
    for mech in mechanic_map.get(character, []):
        pick(mech)

    # 5. Archetype detection from deck + question
    archetype_signals = {
        "strength scaling": ["strength", "limit break", "heavy blade", "inflame", "aggression"],
        "exhaust engine": ["exhaust", "corruption", "feel no pain", "dark embrace", "dead branch"],
        "barricade tank": ["barricade", "entrench", "body slam"],
        "sly discard": ["sly", "master planner", "calculated gamble", "reflex"],
        "poison stack": ["poison", "catalyst", "noxious fumes", "deadly poison"],
        "shiv spam": ["shiv", "blade dance", "accuracy", "kunai"],
        "doom control": ["doom", "blight strike", "doom cascade"],
        "osty tank": ["osty", "bodyguard", "empower", "pull aggro"],
        "soul engine": ["soul", "carve ghost", "severance", "grave warden"],
        "stars accumulation": ["stars", "hidden cache", "starlight", "falling stars"],
        "forge artifacts": ["forge", "sovereign blade", "reforge"],
        "minion swarm": ["minion", "celestial army", "summon minion"],
        "orb control": ["orb", "lightning", "frost", "dark", "channel"],
        "focus scaling": ["focus", "biased cognition", "defragment"],
    }
    for archetype, signals in archetype_signals.items():
        if any(s in deck or s in question for s in signals):
            pick(archetype)

    # 6. System articles based on screen
    if screen == "shop":
        pick("shop valuation")
    if screen == "campfire":
        pick("smith priority")
        pick("campfire tactics")
    if "potion" in question:
        pick("potion timing")
    if "event" in question or screen == "event":
        pick("event risk table")
    if "remove" in question or "removal" in question:
        pick("card removal math")
    if "ancient" in question or "blessing" in question:
        pick("ancient blessing choice")
    if "energy" in question:
        pick("energy economy")
    if "upgrade" in question or "smith" in question:
        pick("smith priority")

    # 7. Guides for beginners
    if "beginner" in question or "new" in question:
        pick("first run primer")
        pick("beginner mistakes")

    # 8. Always include AGENTS.md instructions
    if AGENTS_PATH.exists():
        selected.insert(0, read_article(AGENTS_PATH))

    return selected
