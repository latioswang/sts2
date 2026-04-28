"""Prompt Builder — constructs the LLM prompt from KB articles + run state."""

from typing import List


def build_prompt(articles: List[str], state: dict, session_text: str) -> str:
    """Build the consultation prompt following AGENTS.md style."""

    char = state.get("character", "Unknown")
    screen = state.get("screen", "Map")
    floor = state.get("floor", "?")
    act = state.get("act", "1")
    hp = state.get("hp", "?")
    gold = state.get("gold", "?")
    potions = state.get("potions") or "—"
    relics = state.get("relics") or "—"
    deck = state.get("deck") or "—"
    card_count = state.get("cardCount", "?")
    upgrades = state.get("upgrades") or "—"
    enchantments = state.get("enchantments") or "—"
    question = state.get("question") or "What should I do?"
    enemies = state.get("enemies") or "—"
    turn = state.get("turn") or "—"
    energy = state.get("energy") or "—"
    hand = state.get("hand") or "—"
    block = state.get("block") or "—"
    buffs = state.get("buffs") or "—"
    char_resources = state.get("charResources", {})

    char_res_lines = "\n".join(
        f"- {k.replace('res-', '').replace('-', ' ').title()}: {v}"
        for k, v in char_resources.items() if v
    ) or "—"

    # Truncate articles if too long (target ~6k tokens for articles)
    kb_context = "\n".join(articles)
    if len(kb_context) > 24000:
        kb_context = kb_context[:24000] + "\n... [KB truncated for length] ..."

    prompt = f"""You are the STS2 Interactive KB consultant. Your job is to guide the player through a live Slay the Spire 2 run using the prebuilt markdown KB.

## Instructions

1. Read the current session state below.
2. Consult the provided KB articles (compiled playbooks, mechanics, and systems).
3. Recommend **one specific action** first. For combat, give the full play order. For rewards, name the exact pick and reason.
4. Be decisive. Surface uncertainty explicitly, but still pick the safest line.
5. After your recommendation, output an **updated session.md** snapshot that reflects the new state.

---

## KB Articles (Pre-synthesized Knowledge)

{kb_context}

---

## Current Session State

**Character:** {char}
**Screen:** {screen}
**Floor:** {floor} | **Act:** {act}
**HP:** {hp} | **Gold:** {gold}
**Potions:** {potions}
**Relics:** {relics}

**Character Resources:**
{char_res_lines}

**Deck ({card_count} cards):**
```
{deck}
```
**Upgrades:** {upgrades}
**Enchantments:** {enchantments}

**Combat (if applicable):**
- Enemies: {enemies}
- Turn: {turn} | Energy: {energy}
- Hand: {hand}
- Block: {block}
- Buffs/Debuffs: {buffs}

**Question:** {question}

---

## Required Output Format

1. **Brief State Echo** (1–2 sentences confirming what you see)
2. **Recommendation** (one specific action, with reasoning)
3. **Updated session.md** (overwrite format, keep the same structure as the Current Session State above)

Do not append history. Just the current snapshot.
"""
    return prompt
