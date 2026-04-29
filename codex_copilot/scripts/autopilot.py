#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import itertools
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "vendor" / "cli-anything-sts2"))

import combat_simulator
from cli_anything.slay_the_spire_ii.core.state_adapter import normalize_state
from cli_anything.slay_the_spire_ii.utils.sts2_backend import ApiError, Sts2RawClient


Json = dict[str, Any]
BRIDGE_FAILURE_LIMIT = 3
SAME_ACTION_LIMIT = 3
TRANSITION_SETTLE_SECONDS = 2.5
ACTION_SETTLE_SECONDS = 0.8
ROOM_TRANSITION_ACTIONS = {
    "choose_map_node",
    "choose_event_option",
    "advance_dialogue",
    "choose_rest_option",
    "claim_reward",
    "select_card_reward",
    "confirm_selection",
    "cancel_selection",
    "skip_card_reward",
    "proceed",
    "claim_treasure_relic",
    "select_relic",
}
COMBAT_SUPPORT_ACTIONS = {"use_potion"}


def load_dotenv(path: Path = ROOT / ".env") -> None:
    if not path.exists():
        return
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


GOOD_CARDS = {
    "hellraiser": 90,
    "dark embrace": 80,
    "offering": 88,
    "feed": 84,
    "bludgeon": 76,
    "impervious": 76,
    "corruption": 72,
    "demon form": 70,
    "flame barrier": 68,
    "uppercut": 64,
    "shockwave": 72,
    "disarm": 75,
    "inflame": 62,
    "shrug it off": 60,
    "battle trance": 62,
    "pommel strike": 58,
    "true grit": 55,
    "iron wave": 52,
    "headbutt": 50,
    "bloodletting": 50,
    "seeing red": 54,
    "dismantle": 58,
    "dominate": 66,
    "evil eye": 62,
    "molten fist": 54,
    "setup strike": 56,
    "unrelenting": 74,
    "colossus": 66,
    "cruelty": 72,
    "pyre": 78,
    "reaper": 82,
    "immolate": 80,
    "fiend fire": 78,
    "feel no pain": 70,
    "power through": 64,
    "metallicize": 60,
    "acrobatics": 82,
    "calculated gamble": 82,
    "prepared": 74,
    "reflex": 74,
    "tactician": 74,
    "burst": 78,
    "footwork": 80,
    "well-laid plans": 82,
    "afterimage": 78,
    "noxious fumes": 78,
    "tools of the trade": 76,
    "wraith form": 86,
    "leg sweep": 74,
    "corrosive wave": 74,
    "deadly poison": 52,
    "piercing wail": 76,
    "haze": 58,
    "fan of knives": 68,
}

BAD_CARD_WORDS = ("injury", "wound", "burn", "dazed", "void", "slimed", "curse")
STARTER_CARD_NAMES = {"strike", "defend", "bash"}
KNOWN_DRAW_CARD_NAMES = {
    "acrobatics",
    "backflip",
    "prepared",
    "dagger throw",
    "quick slash",
    "battle trance",
    "pommel strike",
    "shrug it off",
    "offering",
}
KNOWN_AOE_CARD_NAMES = {
    "dagger spray",
    "die die die",
    "immolate",
    "whirlwind",
    "cleave",
    "haze",
    "grand finale",
}
KNOWN_POISON_CARD_NAMES = {
    "bane",
    "crippling poison",
    "corrosive wave",
    "deadly poison",
    "haze",
    "noxious fumes",
    "poisoned stab",
}
PREMIUM_SETUP_POWERS = {
    "noxious fumes",
    "footwork",
    "after image",
    "afterimage",
    "tools of the trade",
    "well-laid plans",
    "fan of knives",
}
NONSTACKING_SETUP_POWERS = {
    "well-laid plans",
    "tools of the trade",
    "fan of knives",
}
LONG_FIGHT_SCALING_SKILLS = {
    "corrosive wave",
}
SHIV_SUPPORT_CARD_NAMES = {
    "blade dance",
    "cloak and dagger",
    "infinite blades",
    "storm of steel",
    "knife trap",
    "leading strike",
}
BOSS_NAME_HINTS = {
    "boss",
    "matriarch",
    "guardian",
    "champ",
    "collector",
    "automaton",
    "time eater",
    "awakened",
    "donu",
    "deca",
    "heart",
}

KNOWN_CARD_DAMAGE = {
    "strike": 6,
    "bash": 8,
    "neutralize": 3,
    "slice": 6,
    "quick slash": 8,
    "dash": 10,
    "predator": 15,
    "glass knife": 24,
    "eviscerate": 21,
    "die die die": 13,
    "dagger spray": 8,
    "all-out attack": 10,
    "sucker punch": 7,
}

KNOWN_CARD_BLOCK = {
    "defend": 5,
    "survivor": 8,
    "backflip": 5,
    "leg sweep": 11,
    "cloak and dagger": 6,
    "dodge and roll": 4,
    "deflect": 4,
    "dash": 10,
    "blur": 5,
    "escape plan": 3,
    "shrug it off": 8,
    "flame barrier": 12,
    "impervious": 30,
    "iron wave": 5,
    "true grit": 7,
    "power through": 15,
}


def n(text: object) -> str:
    return str(text or "").strip().lower()


def first_number(text: object) -> int:
    match = re.search(r"-?\d+", str(text or ""))
    return int(match.group(0)) if match else 0


def all_numbers(text: object) -> list[int]:
    return [int(value) for value in re.findall(r"-?\d+", str(text or ""))]


def card_cost(card: Json) -> int:
    raw = str(card.get("cost") if card.get("cost") is not None else card.get("card_cost", ""))
    if raw.isdigit():
        return int(raw)
    return 0 if raw in {"0", "X", "x", ""} else 99


def is_x_cost(card: Json) -> bool:
    raw = str(card.get("cost") if card.get("cost") is not None else card.get("card_cost", "")).strip().lower()
    return raw == "x"


def replay_multiplier(card: Json) -> int:
    match = re.search(r"\breplay\s+(\d+)", card_text(card))
    return 1 + int(match.group(1)) if match else 1


def generated_shiv_damage(card: Json) -> int:
    text = card_text(card)
    match = re.search(r"add\s+(\d+)\s+shivs?", text)
    if not match:
        return 0
    return int(match.group(1)) * 4


def effective_card_cost(card: Json, energy: int) -> int:
    return energy if is_x_cost(card) else card_cost(card)


def energy_gain(card: Json) -> int:
    text = card_text(card)
    name = card_base_name(card)
    raw_name = card_name(card)
    icon_gain = len(re.findall(r"\[[^\]]*energy_icon[^\]]*\]", text))
    if icon_gain:
        return icon_gain
    if name == "tactician" and ("+" in raw_name or re.search(r"\b2\b", text)):
        return 2
    if name == "production":
        return 2
    if "energy" not in text:
        return 0
    if "gain" not in text and name not in {"adrenaline", "tactician", "concentrate", "outmaneuver"}:
        return 0
    match = re.search(r"gain\s+(\d+)\s+(?:\[[^\]]*energy_icon[^\]]*\]\s*)?energy", text)
    if match:
        return int(match.group(1))
    nums = all_numbers(text)
    if nums and "gain" in text:
        return max(1, nums[0])
    known = {
        "adrenaline": 1,
        "tactician": 2 if "+" in raw_name else 1,
        "concentrate": 2,
        "outmaneuver": 2,
    }
    return known.get(name, 1 if "gain" in text else 0)


def can_afford_card(card: Json, energy: int) -> bool:
    if not card.get("can_play"):
        return False
    if "unplayable" in card_text(card):
        return False
    if is_x_cost(card):
        return energy > 0
    return card_cost(card) <= energy


def sequence_fits_energy(sequence: tuple[Json, ...], energy: int) -> bool:
    remaining = energy
    for card in sequence:
        if is_x_cost(card):
            if remaining <= 0:
                return False
            remaining = 0
            continue
        cost = card_cost(card)
        if cost > remaining:
            return False
        remaining -= cost
        remaining += energy_gain(card)
    return True


def sequence_respects_skill_limit(sequence: tuple[Json, ...], state: Json) -> bool:
    if not is_skill_limited(state):
        return True
    return sum(1 for card in sequence if card_type(card) == "skill") <= 1


def damage(card: Json) -> int:
    name = card_base_name(card)
    text = card_text(card)
    if name in {"outbreak", "noxious fumes", "tools of the trade", "fan of knives", "footwork", "well-laid plans"}:
        return 0
    if card_type(card) == "power" and not re.search(r"\bwhen played\b", text):
        return 0
    match = re.search(r"(?:deal|deals)\s+(-?\d+)\s+damage", text)
    if match:
        base = int(match.group(1))
    elif "damage" in text:
        nums = all_numbers(text)
        base = nums[0] if nums else 0
    else:
        base = int(card.get("damage") or 0) if str(card.get("damage") or "").isdigit() else KNOWN_CARD_DAMAGE.get(name, 0)
    if "twice" in text:
        base *= 2
    if "3 times" in text:
        base *= 3
    if "4 times" in text:
        base *= 4
    base *= replay_multiplier(card)
    base += generated_shiv_damage(card)
    if "all enemies" in text:
        base = int(base * 1.35)
    return base


def block(card: Json) -> int:
    name = card_base_name(card)
    text = card_text(card)
    match = re.search(r"(?:gain|gains)\s+(-?\d+)\s+block", text)
    if match:
        return int(match.group(1)) * replay_multiplier(card)
    match = re.search(r"(-?\d+)\s+block", text)
    if match:
        return int(match.group(1)) * replay_multiplier(card)
    raw = card.get("block")
    if str(raw or "").isdigit():
        return int(raw) * replay_multiplier(card)
    return KNOWN_CARD_BLOCK.get(name, 0) * replay_multiplier(card)


def hp_loss(card: Json) -> int:
    text = card_text(card)
    if "lose" not in text or "hp" not in text:
        return 0
    nums = all_numbers(text)
    return nums[0] if nums else 0


def end_turn_hand_hp_loss(card: Json) -> int:
    raw = card.get("end_turn_hp_loss")
    try:
        parsed = int(raw or 0)
    except (TypeError, ValueError):
        parsed = 0
    if parsed > 0:
        return parsed
    text = card_text(card)
    if "at the end of your turn" not in text:
        return 0
    if "in your hand" not in text:
        return 0
    hp_match = re.search(r"(?:lose|take)\s+(\d+)\s+(?:hp|damage)", text)
    if hp_match:
        return int(hp_match.group(1))
    if "lose" in text and "hp" in text:
        return hp_loss(card)
    return 0


def enemy_hp(enemy: Json) -> int:
    return int(enemy.get("hp") or 0) + int(enemy.get("block") or 0)


def enemy_entity_id(enemy: Json) -> Any:
    return enemy.get("entity_id") or enemy.get("id") or enemy.get("entityId") or enemy.get("name")


def live_enemies(state: Json) -> list[Json]:
    return [e for e in state.get("enemies", []) if int(e.get("hp") or 0) > 0]


def card_name(card: Json) -> str:
    return n(card.get("name") or card.get("card_name") or card.get("potion_name") or card.get("relic_name"))


def card_base_name(card: Json) -> str:
    return card_name(card).rstrip("+").strip()


def card_base_name_text(name: Any) -> str:
    return n(name).rstrip("+").strip()


def card_text(card: Json) -> str:
    return n(
        card.get("text")
        or card.get("description")
        or card.get("card_description")
        or card.get("potion_description")
        or card.get("relic_description")
    )


def draw_card_count(card: Json) -> int:
    text = card_text(card)
    name = card_base_name(card)
    if name in KNOWN_DRAW_CARD_NAMES and "whenever you draw" not in text:
        return 1
    if "draw" not in text or "whenever you draw" in text:
        return 0
    match = re.search(r"\bdraw\s+(\d+)\s+cards?\b", text)
    if match:
        return int(match.group(1))
    if re.search(r"\bdraw\s+a\s+cards?\b", text) or "draw a card" in text:
        return 1
    return max(1, first_number(text))


def has_draw(card: Json) -> bool:
    return draw_card_count(card) > 0


def is_burst_card(card: Json) -> bool:
    name = card_base_name(card)
    text = card_text(card)
    return name == "burst" or ("next" in text and "skill" in text and ("twice" in text or "played 2 times" in text))


def burst_skill_charge_count(card: Json) -> int:
    if not is_burst_card(card):
        return 0
    text = card_text(card)
    if "+" in card_name(card) or re.search(r"\bnext\s+(?:2|two)\s+skills?\b", text):
        return 2
    return 1


def is_immediate_discard_enabler(card: Json) -> bool:
    text = card_text(card)
    if "discard" not in text or "discarded" in text or "discard pile" in text:
        return False
    return card_type(card) != "power"


def discard_payoff_energy(cards: list[Json], exclude_index: Any | None = None) -> int:
    best = 0
    for other in cards:
        if exclude_index is not None and other.get("index") == exclude_index:
            continue
        name = card_base_name(other)
        text = card_text(other)
        if name == "tactician" or ("if this card is discarded" in text and "energy" in text):
            best = max(best, energy_gain(other))
    return best


def discard_payoff_score(card: Json, state: Json) -> float:
    if not is_immediate_discard_enabler(card):
        return 0.0
    hand = state.get("hand", []) or []
    payoff_energy = discard_payoff_energy(hand, card.get("index"))
    payoff = payoff_energy * 34.0
    for other in hand:
        if other.get("index") == card.get("index"):
            continue
        name = card_base_name(other)
        text = card_text(other)
        if name == "reflex" or ("if this card is discarded" in text and "draw" in text):
            payoff += 42.0
        if end_turn_hand_hp_loss(other):
            payoff += 30.0
    if payoff <= 0:
        return 0.0
    incoming = incoming_damage(state)
    current_block = int(state.get("player", {}).get("block") or 0)
    if incoming > current_block:
        payoff += 16.0
    return payoff


def burst_skill_candidates(card: Json, state: Json) -> list[Json]:
    if not is_burst_card(card):
        return []
    energy = int(state.get("energy") or state.get("player", {}).get("energy") or 0)
    remaining_energy = max(0, energy - effective_card_cost(card, energy))
    candidates: list[Json] = []
    incoming = incoming_damage(state)
    current_block = int(state.get("player", {}).get("block") or 0)
    need_block = max(0, incoming - current_block)
    player = state.get("player", {})
    hp = int(player.get("hp") or 0)
    max_hp = max(1, int(player.get("max_hp") or 1))
    pressure = need_block > 0 or hp / max_hp < 0.50
    for other in state.get("hand", []):
        if (
            not other.get("can_play")
            or other.get("index") == card.get("index")
            or card_type(other) != "skill"
            or is_burst_card(other)
            or effective_card_cost(other, remaining_energy) > remaining_energy
        ):
            continue
        mitigation = block(other) + strength_loss_prevention(other, state)
        scaling = poison_utility_score(other, state)
        engine = draw_card_count(other) * 12 + discard_payoff_score(other, state)
        if pressure and mitigation <= 0 and scaling < 42 and engine < 42:
            continue
        if mitigation > 0 or engine > 0 or scaling > 0 or utility_score(other) >= 24:
            candidates.append(other)
    return candidates


def poison_amount(card: Json) -> int:
    text = card_text(card)
    name = card_base_name(card)
    if "poison" not in text and name not in KNOWN_POISON_CARD_NAMES:
        return 0
    if "apply" in text or name in KNOWN_POISON_CARD_NAMES:
        return max(1, first_number(text) or (4 if name == "haze" else 2))
    return 0


def enemy_status_amount(enemy: Json, status_name: str) -> int:
    wanted = n(status_name)
    for status in enemy.get("status", []) or []:
        name = n(status.get("name") or status.get("id"))
        if wanted in name:
            try:
                return int(status.get("amount") or 0)
            except (TypeError, ValueError):
                return 0
    return 0


def enemy_death_explosion_amount(enemy: Json) -> int:
    for key in ("death_explosion", "deathblow", "death_blow"):
        try:
            value = int(enemy.get(key) or 0)
        except (TypeError, ValueError):
            value = 0
        if value > 0:
            return value
    status_amount = max(
        enemy_status_amount(enemy, "steam eruption"),
        enemy_status_amount(enemy, "death blow"),
        enemy_status_amount(enemy, "deathblow"),
    )
    if status_amount > 0:
        return status_amount
    for intent in enemy.get("intents", []) or []:
        text = " ".join(str(intent.get(k) or "") for k in ("label", "title", "description", "type"))
        lower = text.lower()
        if "deathblow" in lower or "death blow" in lower:
            return max(all_numbers(text) or [0])
    return 0


def has_death_blow_intent(state: Json) -> bool:
    for enemy in live_enemies(state):
        for intent in enemy.get("intents", []) or []:
            text = " ".join(str(intent.get(k) or "") for k in ("label", "title", "description", "type"))
            lower = text.lower()
            if "deathblow" in lower or "death blow" in lower:
                return True
    return False


def enemy_poison_amount(enemy: Json) -> int:
    return enemy_status_amount(enemy, "poison")


def requires_poisoned_enemy(card: Json) -> bool:
    text = card_text(card)
    return (
        "if the enemy has poison" in text
        or "if enemy has poison" in text
        or "if the target has poison" in text
        or "if target has poison" in text
    )


def poison_condition_satisfied(card: Json, state: Json) -> bool:
    if not requires_poisoned_enemy(card):
        return True
    targets = live_enemies(state) if has_aoe(card) else [target_enemy_for_card(card, state)]
    return any(enemy is not None and enemy_poison_amount(enemy) > 0 for enemy in targets)


def target_enemy_for_card(card: Json, state: Json) -> Json | None:
    if requires_poisoned_enemy(card):
        poisoned = [enemy for enemy in live_enemies(state) if enemy_poison_amount(enemy) > 0]
        if poisoned:
            return min(poisoned, key=enemy_hp)
    return target_enemy(state)


def poison_utility_score(card: Json, state: Json) -> float:
    text = card_text(card)
    amount = poison_amount(card)
    if amount <= 0:
        return 0.0
    if requires_poisoned_enemy(card) and not poison_condition_satisfied(card, state):
        return 0.0
    targets = live_enemies(state) if has_aoe(card) else [target_enemy_for_card(card, state)]
    enemies = max(1, sum(1 for enemy in targets if enemy is not None))
    if "whenever you draw" in text:
        future_draws = sum(
            draw_card_count(other)
            for other in state.get("hand", [])
            if other.get("can_play") and other.get("index") != card.get("index")
        )
        return amount * enemies * max(1, future_draws) * 8.0
    return amount * enemies * 7.0


def card_type(card: Json) -> str:
    return n(card.get("type") or card.get("card_type") or card.get("category"))


FUTURE_CARD_COSTS = {
    "defend": 1,
    "survivor": 1,
    "backflip": 1,
    "leg sweep": 2,
    "untouchable": 2,
    "blur": 1,
    "deflect": 0,
    "dodge and roll": 1,
    "cloak and dagger": 1,
    "dash": 2,
    "well-laid plans": 1,
    "footwork": 1,
    "neutralize": 0,
}


def future_card_cost(card: Json) -> int:
    raw = str(card.get("cost") if card.get("cost") is not None else card.get("card_cost", "")).strip()
    if raw.isdigit():
        return int(raw)
    name = card_base_name(card)
    if name in FUTURE_CARD_COSTS:
        return FUTURE_CARD_COSTS[name]
    if block(card) > 0 or has_draw(card) or poison_amount(card) > 0:
        return 1
    return 0


def best_future_block(cards: list[Json], energy: int = 3) -> int:
    relevant = [
        card
        for card in cards
        if block(card) > 0 or has_draw(card) or "weak" in card_text(card) or "sly" in card_text(card)
    ][:8]
    if not relevant:
        return 0
    best = 0
    max_len = min(5, len(relevant))
    for length in range(1, max_len + 1):
        for sequence in itertools.permutations(relevant, length):
            remaining = energy
            total = 0
            played_indexes: set[int] = set()
            valid = True
            for card in sequence:
                cost = future_card_cost(card)
                if cost > remaining:
                    valid = False
                    break
                remaining -= cost
                total += block(card)
                if str(card.get("index", "")).lstrip("-").isdigit():
                    played_indexes.add(int(card.get("index")))
                if card_base_name(card) == "survivor":
                    sly_blocks = [
                        block(other)
                        for other in relevant
                        if "sly" in card_text(other)
                        and (
                            not str(other.get("index", "")).lstrip("-").isdigit()
                            or int(other.get("index")) not in played_indexes
                        )
                    ]
                    if sly_blocks:
                        total += max(sly_blocks)
            if valid:
                best = max(best, total)
    return best


def future_block_ceiling(state: Json) -> int:
    player = state.get("player", {})
    draw_pile = list(player.get("draw_pile", []) or state.get("draw_pile", []) or [])
    discard_pile = list(player.get("discard_pile", []) or state.get("discard_pile", []) or [])
    hand = list(state.get("hand", []) or player.get("hand", []) or [])
    next_cards = draw_pile[:7]
    if len(next_cards) < 5:
        next_cards.extend(discard_pile[: 7 - len(next_cards)])
    if player_status_amount(state, "well-laid plans") > 0 and hand:
        retain_candidates = [
            card for card in hand if block(card) > 0 or has_draw(card) or "weak" in card_text(card) or "sly" in card_text(card)
        ]
        if retain_candidates:
            retained = max(retain_candidates, key=lambda card: block(card) * 2 + draw_card_count(card) * 5 + ("weak" in card_text(card)) * 6)
            next_cards.insert(0, retained)
    return best_future_block(next_cards, 3)


def unsafe_death_explosion_kill(card: Json, state: Json) -> bool:
    if damage(card) <= 0 and poison_amount(card) <= 0:
        return False
    targets = live_enemies(state) if has_aoe(card) else [target_enemy_for_card(card, state)]
    hp = int(state.get("player", {}).get("hp") or 0)
    future_block: int | None = None
    for enemy in targets:
        if enemy is None:
            continue
        explosion = enemy_death_explosion_amount(enemy)
        if explosion <= 0:
            continue
        projected_direct = damage(card)
        projected_poison_tick = enemy_poison_amount(enemy) + poison_amount(card)
        if projected_direct >= enemy_hp(enemy) or projected_poison_tick >= enemy_hp(enemy):
            if future_block is None:
                future_block = future_block_ceiling(state)
            if max(0, explosion - future_block) >= hp:
                return True
    return False


def incoming_damage(state: Json) -> int:
    total = 0
    for enemy in live_enemies(state):
        total += intent_attack_damage(enemy)
    return total


def intent_attack_damage(enemy: Json) -> int:
    total = 0
    for intent in enemy.get("intents", []):
        text = " ".join(str(intent.get(k) or "") for k in ("label", "title", "description", "type"))
        lower = text.lower()
        if "attack" not in lower and not re.search(r"\b\d+\b", lower):
            continue
        label = str(intent.get("label") or "")
        multi = re.search(r"(\d+)\s*x\s*(\d+)", label.lower())
        if multi:
            total += int(multi.group(1)) * int(multi.group(2))
            continue
        nums = all_numbers(text)
        total += max(nums) if nums else 0
    return total


def intent_attack_hits(enemy: Json) -> int:
    hits = 0
    for intent in enemy.get("intents", []):
        text = " ".join(str(intent.get(k) or "") for k in ("label", "title", "description", "type"))
        lower = text.lower()
        if "attack" not in lower and not re.search(r"\b\d+\b", lower):
            continue
        label = str(intent.get("label") or "")
        multi = re.search(r"(\d+)\s*x\s*(\d+)", label.lower())
        if multi:
            hits += int(multi.group(2))
            continue
        if all_numbers(text):
            hits += 1
    return max(1, hits) if intent_attack_damage(enemy) > 0 else 0


def strength_loss_amount(card: Json, energy: int = 0) -> int:
    text = card_text(card)
    if "lose" not in text or "strength" not in text or "this turn" not in text:
        return 0
    if is_x_cost(card):
        amount = max(0, energy)
        if "+" in card_name(card) or "x+1" in text.replace(" ", ""):
            amount += 1
        return amount
    return max(1, first_number(text))


def strength_loss_prevention(card: Json, state: Json) -> int:
    energy = int(state.get("energy") or state.get("player", {}).get("energy") or 0)
    amount = strength_loss_amount(card, energy)
    if amount <= 0:
        return 0
    targets = live_enemies(state) if has_aoe(card) else [target_enemy(state)]
    prevented = 0
    for enemy in targets:
        if not enemy:
            continue
        incoming = intent_attack_damage(enemy)
        if incoming <= 0:
            continue
        prevented += min(incoming, amount * max(1, intent_attack_hits(enemy)))
    return prevented


def weak_prevention(card: Json, state: Json) -> int:
    if "weak" not in card_text(card):
        return 0
    targets = live_enemies(state) if has_aoe(card) else [target_enemy(state)]
    prevented = 0
    for enemy in targets:
        if not enemy or enemy_status_amount(enemy, "weak") > 0:
            continue
        incoming = intent_attack_damage(enemy)
        if incoming <= 0:
            continue
        reduced = int(incoming * 0.75)
        prevented += max(0, incoming - reduced)
    return prevented


def mitigation_prevention(card: Json, state: Json) -> int:
    return strength_loss_prevention(card, state) + weak_prevention(card, state)


def enemy_scaling_threat(enemy: Json) -> float:
    text = n(
        {
            "name": enemy.get("name"),
            "status": enemy.get("status"),
            "intents": enemy.get("intents"),
        }
    )
    score = 0.0
    if "ritual" in text:
        score += 85
    if "strength" in text:
        score += 20
        for status in enemy.get("status", []) or []:
            if n(status.get("name")) == "strength":
                score += int(status.get("amount") or 0) * 3
    if "cultist" in card_name(enemy):
        score += 20
    if "gas bomb" in card_name(enemy):
        score += 70
    if "tough egg" in text:
        score += 95
    if "hatchling" in text:
        score += 85
    if "parafright" in text:
        score += 105
    return score


def urgent_minion_priority(enemy: Json) -> float:
    name = card_name(enemy)
    if "parafright" in name:
        return 105
    if "tough egg" in name:
        return 95
    if "hatchling" in name:
        return 85
    return 0


def target_enemy(state: Json) -> Json | None:
    enemies = live_enemies(state)
    if not enemies:
        return None
    lethal = [
        e
        for e in enemies
        if any(damage(c) >= enemy_hp(e) for c in state.get("hand", []) if c.get("can_play"))
    ]
    if lethal:
        return max(lethal, key=lambda enemy: enemy_scaling_threat(enemy) + intent_attack_damage(enemy) * 2 - enemy_hp(enemy) * 0.2)
    scaling = [enemy for enemy in enemies if enemy_scaling_threat(enemy) >= 80]
    if scaling:
        return max(scaling, key=lambda enemy: enemy_scaling_threat(enemy) + intent_attack_damage(enemy) - enemy_hp(enemy) * 0.25)
    urgent_minions = [enemy for enemy in enemies if urgent_minion_priority(enemy) > 0]
    if urgent_minions:
        return max(
            urgent_minions,
            key=lambda enemy: urgent_minion_priority(enemy) * 10 + intent_attack_damage(enemy) * 3 - enemy_hp(enemy) * 0.8,
        )
    attacking = [
        e
        for e in enemies
        if any("attack" in n(i.get("type")) or "attack" in n(i.get("title")) for i in e.get("intents", []))
    ]
    pool = attacking or enemies
    return min(pool, key=enemy_hp)


def inferred_room_type(state: Json) -> str:
    room_type = n(state.get("room_type"))
    if room_type:
        return room_type
    enemies = live_enemies(state)
    enemy_names = " ".join(card_name(enemy) for enemy in enemies)
    if any(hint in enemy_names for hint in BOSS_NAME_HINTS):
        return "boss"
    ctx = state.get("context", {}) or state.get("run", {})
    act = int(ctx.get("act") or 0)
    floor = int(ctx.get("floor") or 0)
    if act == 1 and floor >= 16 and enemies:
        return "boss"
    if len(enemies) == 1 and enemies and enemy_hp(enemies[0]) >= 150:
        return "boss"
    return "monster"


def player_status_amount(state: Json, status_name: str) -> int:
    wanted = n(status_name)
    for status in state.get("player", {}).get("status", []) or []:
        name = n(status.get("name") or status.get("id"))
        if wanted in name:
            return int(status.get("amount") or 0)
    return 0


def duplicate_nonstacking_power(card: Json, state: Json) -> bool:
    return card_type(card) == "power" and card_base_name(card) in NONSTACKING_SETUP_POWERS and player_status_amount(
        state, card_base_name(card)
    ) > 0


def is_ringing_limited(state: Json) -> bool:
    if player_status_amount(state, "ringing") > 0:
        return True
    playable = [card for card in state.get("hand", []) if card.get("can_play")]
    if not playable:
        return False
    return all("ringing" in card_text(card) or "can only play 1 card" in card_text(card) for card in playable)


def is_skill_limited(state: Json) -> bool:
    if player_status_amount(state, "smoggy") > 0:
        return True
    playable = [card for card in state.get("hand", []) if card.get("can_play")]
    return any("can only play 1 skill" in card_text(card) or "smog" in card_text(card) for card in playable)


def generates_shivs(card: Json) -> bool:
    name = card_base_name(card)
    if name in SHIV_SUPPORT_CARD_NAMES:
        return True
    text = card_text(card)
    if "shiv" not in text:
        return False
    return "add" in text or "create" in text or "start of your turn" in text or "whenever" in text


def has_shiv_support(state: Json) -> bool:
    player = state.get("player", {})
    cards: list[Json] = []
    for key in ("deck", "hand", "draw_pile", "discard_pile", "exhaust_pile"):
        cards.extend(player.get(key, []) or [])
    cards.extend(state.get("hand", []) or [])
    if any(generates_shivs(card) for card in cards):
        return True
    relic_text = n(player.get("relics"))
    potion_text = n(player.get("potions"))
    return "ninja scroll" in relic_text or "cunning potion" in potion_text or "shiv" in potion_text


def unsupported_accuracy(card: Json, state: Json) -> bool:
    return card_base_name(card) == "accuracy" and not has_shiv_support(state)


def unsafe_setup_power_under_pressure(card: Json, state: Json) -> bool:
    if card_type(card) != "power":
        return False
    if unsupported_accuracy(card, state):
        return True
    incoming = incoming_damage(state)
    player = state.get("player", {})
    current_block = int(player.get("block") or 0)
    if incoming <= current_block:
        return False
    hp = int(player.get("hp") or 0)
    max_hp = max(1, int(player.get("max_hp") or 1))
    hp_ratio = hp / max_hp
    room_type = inferred_room_type(state)
    serious = room_type in {"boss", "elite"} or hp_ratio < 0.55
    if not serious:
        return False
    energy = int(state.get("energy") or player.get("energy") or 0)
    remaining_energy = energy - card_cost(card)
    if remaining_energy < 0:
        return True
    affordable_block = current_block
    spent = 0
    other_cards = [
        other
        for other in state.get("hand", [])
        if other.get("index") != card.get("index")
        and other.get("can_play")
        and card_type(other) != "power"
    ]
    skill_limited = is_skill_limited(state)
    skills_taken = 0
    for block_amount, cost, other_type in sorted(
        ((block(other), card_cost(other), card_type(other)) for other in other_cards if block(other) > 0),
        reverse=True,
    ):
        if skill_limited and other_type == "skill" and skills_taken >= 1:
            continue
        if spent + cost <= remaining_energy:
            affordable_block += block_amount
            spent += cost
            if other_type == "skill":
                skills_taken += 1
    leak_after_power = max(0, incoming - affordable_block)
    if card_base_name(card) == "accuracy" and player_status_amount(state, "accuracy") > 0 and leak_after_power > 0:
        return True
    if hp_ratio < 0.45 and leak_after_power > 0:
        return True
    if hp_ratio < 0.55 and leak_after_power > max(2, int(hp * 0.08)):
        return True
    return leak_after_power >= max(6, int(incoming * 0.40))


def should_play(card: Json, state: Json) -> bool:
    if not card.get("can_play", False):
        return False
    name = card_base_name(card)
    text = card_text(card)
    ctype = card_type(card)
    energy = int(state.get("energy") or state.get("player", {}).get("energy") or 0)
    if any(word == name for word in BAD_CARD_WORDS):
        return False
    if "unplayable" in text:
        return False
    if is_x_cost(card) and energy <= 0:
        return False
    if risky_random_exhaust(card, state):
        return False
    incoming = incoming_damage(state)
    current_block = int(state.get("player", {}).get("block") or 0)
    hp = int(state.get("player", {}).get("hp") or 0)
    max_hp = max(1, int(state.get("player", {}).get("max_hp") or 1))
    leak_now = max(0, incoming - current_block)
    if has_death_blow_intent(state) and (damage(card) > 0 or poison_amount(card) > 0):
        return False
    if unsafe_death_explosion_kill(card, state):
        return False
    if name in {"prepared", "calculated gamble"} and leak_now > 0 and energy <= 0:
        return False
    if requires_poisoned_enemy(card) and not poison_condition_satisfied(card, state):
        return False
    if is_burst_card(card):
        return bool(burst_skill_candidates(card, state))
    if end_turn_hand_hp_loss(card):
        return True
    life_cost = hp_loss(card)
    if life_cost:
        if hp_ratio := hp / max_hp:
            if hp_ratio < 0.55 or hp <= life_cost + leak_now + 18:
                return False
            if leak_now > 0 and hp_ratio < 0.75:
                return False
    if ctype == "power":
        if duplicate_nonstacking_power(card, state):
            return False
        if unsupported_accuracy(card, state):
            return False
        if unsafe_setup_power_under_pressure(card, state):
            return False
        if is_premium_setup_power(card, state):
            return incoming < hp
        if leak_now >= max(10, int(max_hp * 0.18)) and "block" not in text and "weak" not in text:
            return False
        return incoming < hp or "block" in text
    if damage(card) > 0:
        return True
    strength_prevented = strength_loss_prevention(card, state)
    if strength_prevented > 0:
        return incoming > current_block
    if strength_loss_amount(card, energy) > 0:
        return False
    need_block = max(0, incoming - current_block)
    if block(card) > 0:
        if need_block > 0:
            return True
        if not has_draw(card) and "weak" not in text and poison_amount(card) <= 0:
            return False
    return any(word in text for word in ("strength", "weak", "vulnerable", "exhaust", "upgrade")) or has_draw(card) or poison_amount(card) > 0


def is_energy_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return (
        "energy" in text
        or "energy" in name
        or "radiant tincture" in name
        or "[ironclad_energy_icon" in text
    )


def is_draw_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return "draw" in text or "swift" in name or "snecko oil" in name or "stable serum" in name


def is_exhausting_draw_potion(potion: Json) -> bool:
    text = card_text(potion)
    return "exhaust your hand" in text


def is_power_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return "power" in name or "power card" in text


def is_upgrade_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return "upgrade all cards" in text or "forge" in name


def is_dexterity_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return "dexterity" in text or "speed potion" in name or "fysh oil" in name


def is_strength_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return "strength" in text or "flex potion" in name or "fysh oil" in name


def is_regen_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return "regen" in text or "regen" in name


def is_block_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return "block" in text or "block" in name or "fortifier" in name or "plating" in text or "plating" in name


def block_potion_projected_block(potion: Json, current_block: int) -> int:
    text = card_text(potion)
    if "triple" in text and "block" in text:
        return current_block * 3
    if "double" in text and "block" in text:
        return current_block * 2
    if "block" in text:
        return current_block + first_number(text)
    if "plating" in text:
        return current_block + first_number(text)
    return current_block


def is_card_generation_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return any(
        token in name or token in text
        for token in (
            "skill potion",
            "colorless potion",
            "attack potion",
            "cunning potion",
            "shiv",
            "add a random attack",
            "random attack, skill, and power",
            "add 1 of 3",
            "choose 1 of 3",
        )
    )


def is_recall_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return "liquid memories" in name or ("discard pile" in text and "hand" in text)


def is_delayed_damage_potion(potion: Json) -> bool:
    text = card_text(potion)
    name = card_name(potion)
    return (
        "powdered demise" in name
        or ("loses" in text and "hp" in text and "enemy" in text)
        or ("lose" in text and "hp" in text and "enemy" in text)
        or "poison" in text
        or "doom" in text
    )


def potion_needs_enemy_target(potion: Json) -> bool:
    target_type = n(potion.get("target_type"))
    text = card_text(potion)
    name = card_name(potion)
    return (
        target_type in {"anyenemy", "enemy"}
        or "powdered demise" in name
        or "enemy" in text
        or "vulnerable" in text
        or "weak" in text
        or "poison" in text
        or "doom" in text
    )


def card_names(cards: list[Json]) -> list[str]:
    return [card_base_name(card) for card in cards]


def compact_list(values: list[str], limit: int = 4) -> str:
    shown = [value for value in values if value][:limit]
    suffix = f"+{len(values) - limit}" if len(values) > limit else ""
    return ",".join(shown + ([suffix] if suffix else []))


def api_id(prefix: str, value: Any) -> str:
    text = re.sub(r"[^A-Za-z0-9]+", "_", str(value or "").strip()).strip("_").upper()
    return f"{prefix}.{text}" if text else prefix


def is_bad_card(card: Json) -> bool:
    name = card_base_name(card)
    ctype = card_type(card)
    return any(word == name for word in BAD_CARD_WORDS) or ctype in {"status", "curse"}


def is_starter(card: Json) -> bool:
    return card_base_name(card) in STARTER_CARD_NAMES


def has_aoe(card: Json) -> bool:
    text = card_text(card)
    name = card_base_name(card)
    return "all enemies" in text or n(card.get("target_type")) == "allenemies" or name in KNOWN_AOE_CARD_NAMES


def is_scaling(card: Json) -> bool:
    text = card_text(card)
    ctype = card_type(card)
    name = card_base_name(card)
    return (
        ctype == "power"
        or "strength" in text
        or "at the start of your turn" in text
        or "whenever you draw" in text and "poison" in text
        or name in {"demon form", "inflame", "pyre", "brimstone", "cruelty", "feel no pain", "dark embrace"}
    )


def is_premium_setup_power(card: Json, state: Json) -> bool:
    if card_type(card) != "power":
        return False
    if duplicate_nonstacking_power(card, state):
        return False
    name = card_base_name(card)
    if name in PREMIUM_SETUP_POWERS:
        return True
    has_shivs = has_shiv_support(state)
    if name == "accuracy" and has_shivs:
        return True
    if name == "envenom":
        return has_shivs or any(card_type(c) == "attack" for c in state.get("hand", []) if c.get("can_play"))
    return False


def is_frontload_attack(card: Json) -> bool:
    return card_type(card) == "attack" and damage(card) >= 9 and card_cost(card) <= 2


def is_random_exhaust(card: Json) -> bool:
    text = card_text(card)
    return "exhaust" in text and "random" in text


def is_premium_hand_card(card: Json) -> bool:
    name = card_base_name(card)
    return GOOD_CARDS.get(name, 0) >= 58 or damage(card) >= 16 or is_scaling(card)


def risky_random_exhaust(card: Json, state: Json) -> bool:
    if not is_random_exhaust(card):
        return False
    hand = [c for c in state.get("hand", []) if c.get("index") != card.get("index")]
    premium = sum(1 for c in hand if is_premium_hand_card(c))
    junk = sum(1 for c in hand if is_bad_card(c) or card_name(c).replace("+", "") in {"strike", "defend"})
    need_block = max(0, incoming_damage(state) - int(state.get("player", {}).get("block") or 0))
    return premium > 0 and junk < 3 and need_block <= block(card) + 4


def deck_cards_from_state(state: Json) -> list[Json]:
    player = state.get("player", {})
    exact_deck = player.get("deck") or []
    if exact_deck:
        return [card for card in exact_deck if not is_bad_card(card)]
    cards: list[Json] = []
    for key in ("hand", "draw_pile", "discard_pile", "exhaust_pile"):
        for card in player.get(key, []) or []:
            if not is_bad_card(card):
                cards.append(card)
    return cards


def deck_profile(cards: list[Json]) -> Json:
    names = card_names(cards)
    attacks = [card for card in cards if card_type(card) == "attack"]
    blocks = [card for card in cards if block(card) > 0]
    draw_cards = [card for card in cards if has_draw(card)]
    scaling = [card for card in cards if is_scaling(card)]
    aoe_cards = [card for card in cards if has_aoe(card)]
    frontload = [card for card in cards if is_frontload_attack(card)]
    return {
        "size": len(cards),
        "names": names,
        "attack_count": len(attacks),
        "block_count": len(blocks),
        "draw_count": len(draw_cards),
        "scaling_count": len(scaling),
        "aoe_count": len(aoe_cards),
        "frontload_count": len(frontload),
        "strike_count": sum(1 for name in names if name == "strike"),
        "defend_count": sum(1 for name in names if name == "defend"),
        "starter_count": sum(1 for card in cards if is_starter(card)),
        "avg_attack_damage": sum(damage(card) for card in attacks) / max(1, len(attacks)),
        "block_per_block_card": sum(block(card) for card in blocks) / max(1, len(blocks)),
    }


def reward_item_key(reward_key: tuple[Any, ...], item: Json, idx: int) -> tuple[Any, ...]:
    return (
        *reward_key,
        idx,
        n(item.get("type") or item.get("category")),
        item.get("card_id") or item.get("id"),
        item.get("potion_id"),
        item.get("relic_id"),
        item.get("gold_amount") or item.get("amount"),
        card_name(item.get("card", item)),
    )


def attack_intensity(state: Json) -> int:
    return sum(enemy_hp(enemy) for enemy in live_enemies(state))


def combat_card_score(card: Json, state: Json) -> float:
    name = card_base_name(card)
    text = card_text(card)
    ctype = card_type(card)
    score = GOOD_CARDS.get(name, 0)
    energy = int(state.get("energy") or state.get("player", {}).get("energy") or 0)
    incoming = incoming_damage(state)
    current_block = int(state.get("player", {}).get("block") or 0)
    need_block = max(0, incoming - current_block)
    player = state.get("player", {})
    hp = int(player.get("hp") or 0)
    max_hp = max(1, int(player.get("max_hp") or 1))
    hp_ratio = hp / max_hp
    dmg = damage(card)
    blk = block(card)
    target = target_enemy_for_card(card, state)
    if has_death_blow_intent(state) and (dmg > 0 or poison_amount(card) > 0):
        score -= 500
    if unsafe_death_explosion_kill(card, state):
        score -= 900
    if target and dmg >= enemy_hp(target):
        score += 100
    score += dmg * 4
    score += blk * (2.2 if incoming else 0.4)
    score += poison_utility_score(card, state)
    score += discard_payoff_score(card, state)
    prevented = strength_loss_prevention(card, state)
    if prevented:
        score += 18 + prevented * (5.2 if need_block > 0 else 1.0)
    elif strength_loss_amount(card, energy) > 0:
        score -= 90
    weak_saved = weak_prevention(card, state)
    if weak_saved:
        score += 14 + weak_saved * (6.0 if need_block > 0 else 1.5)
    hand_hp_loss = end_turn_hand_hp_loss(card)
    if hand_hp_loss:
        score += hand_hp_loss * (30 if hp_ratio < 0.35 else 22 if hp_ratio < 0.60 else 15)
        score += 55
    life_cost = 0 if hand_hp_loss else hp_loss(card)
    if life_cost:
        score -= life_cost * (18 if hp_ratio >= 0.70 else 34 if hp_ratio >= 0.50 else 80)
    if ctype == "power":
        if unsupported_accuracy(card, state):
            score -= 90
        score += 35
        if name in {"noxious fumes", "footwork", "accuracy", "after image", "afterimage", "tools of the trade", "envenom", "fan of knives"}:
            score += 45
        if name == "well-laid plans":
            score += 65
        if name == "noxious fumes" and (len(live_enemies(state)) >= 2 or attack_intensity(state) >= 35):
            score += 35
        if name == "envenom":
            deck_text = n(state.get("player", {}).get("deck"))
            hand_text = n(state.get("hand"))
            if any(token in deck_text or token in hand_text for token in ("shiv", "leading strike", "blade dance", "dagger")):
                score += 35
        if name == "accuracy":
            if has_shiv_support(state):
                score += 35
    if "vulnerable" in text:
        score += 24
    if "weak" in text:
        score += 26
    if "strength" in text:
        score += 24
    if is_burst_card(card):
        candidates = burst_skill_candidates(card, state)
        if candidates:
            charges = burst_skill_charge_count(card)
            ranked = sorted(
                candidates,
                key=lambda other: block(other) * (5 if incoming else 1)
                + damage(other) * 3
                + draw_card_count(other) * 10
                + mitigation_prevention(other, state) * 6
                + poison_utility_score(other, state)
                + discard_payoff_score(other, state),
                reverse=True,
            )[:charges]
            best_skill = max(
                candidates,
                key=lambda other: block(other) * (5 if incoming else 1)
                + damage(other) * 3
                + draw_card_count(other) * 10
                + mitigation_prevention(other, state) * 6
                + poison_utility_score(other, state),
            )
            score += (
                28
                + sum(block(skill) for skill in ranked) * (5.5 if incoming else 1.0)
                + sum(damage(skill) for skill in ranked) * 3.2
                + sum(draw_card_count(skill) for skill in ranked) * 14
                + sum(mitigation_prevention(skill, state) for skill in ranked) * 7
                + sum(poison_utility_score(skill, state) for skill in ranked)
                + sum(discard_payoff_score(skill, state) for skill in ranked) * 0.6
            )
        else:
            score -= 120
    if name == "shockwave":
        score += 24
        if need_block > 0:
            score += 60 + weak_saved * 4
        if len(live_enemies(state)) >= 2:
            score += 24
        if hp_ratio < 0.45 and incoming > current_block:
            score += 36
    if name == "piercing wail":
        score += 70
        if incoming >= 14:
            score += 40
    if name == "corrosive wave":
        room_type = inferred_room_type(state)
        target_hp = enemy_hp(target) if target else attack_intensity(state)
        if room_type in {"boss", "elite"} or target_hp >= 80:
            score += 95
        if incoming_damage(state) == 0:
            score += 25
    draws = draw_card_count(card)
    if draws:
        score += 14 + draws * 4
    gain = energy_gain(card)
    if gain:
        other_cards = [
            other
            for other in state.get("hand", [])
            if other.get("can_play") and other.get("index") != card.get("index")
        ]
        other_cost = sum(card_cost(other) for other in other_cards if not is_x_cost(other))
        useful_other_count = sum(
            1
            for other in other_cards
            if damage(other) > 0 or block(other) > 0 or has_draw(other) or utility_score(other) >= 18
        )
        score += 26 + gain * 15
        if useful_other_count >= 2:
            score += 18
        if other_cost > energy:
            score += min(36, (other_cost - energy) * 9)
    if "retain" in text and ctype == "power":
        score += 22
    if "exhaust" in text and "random" not in text:
        score += 10
    if is_x_cost(card):
        if energy <= 0:
            score -= 500
        else:
            score += energy * (16 if ("weak" in text or "strength" in text) else 8)
            if incoming > 0 and ("weak" in text or "strength" in text):
                score += min(30, energy * 7)
    score -= effective_card_cost(card, energy) * 2
    return score


def reward_card_score(card: Json, state: Json | None = None) -> float:
    name = card_base_name(card)
    text = card_text(card)
    ctype = card_type(card)
    hp_ratio = 1.0
    if state is not None:
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        hp_ratio = hp / max_hp
    score = GOOD_CARDS.get(name, 0)
    score += damage(card) * 2.0
    score += block(card) * 1.3
    if hp_ratio < 0.45:
        score += block(card) * 2.2
        if block(card) > 0:
            score += 12
        if block(card) > 0 and damage(card) > 0:
            score += 18
        if "heal" in text:
            score += 25
        if "lose" in text and "hp" in text:
            score -= 35
    if hp_ratio < 0.30 and ctype == "skill" and block(card) > 0:
        score += 18
    if ctype == "power":
        if state is not None and unsupported_accuracy(card, state):
            score -= 90
        score += 16
    for word, value in (
        ("vulnerable", 16),
        ("weak", 18),
        ("strength", 18),
        ("exhaust", 12),
        ("heal", 14),
        ("retain", 8),
    ):
        if word in text:
            score += value
    draws = draw_card_count(card)
    if draws:
        score += 14 + draws * 4
    if state is not None and poison_amount(card) > 0:
        score += min(48.0, poison_utility_score(card, state) * 0.45)
    elif poison_amount(card) > 0:
        score += 16
    if "strike" in text:
        score += 18
    if "unplayable" in text or any(word == name for word in BAD_CARD_WORDS):
        score -= 100
    score -= max(0, card_cost(card) - 1) * 4
    return score


def utility_score(card: Json) -> float:
    text = card_text(card)
    ctype = card_type(card)
    score = 0.0
    hand_hp_loss = end_turn_hand_hp_loss(card)
    if hand_hp_loss:
        score += 40 + hand_hp_loss * 12
    if ctype == "power":
        score += 28
    for word, value in (
        ("vulnerable", 22),
        ("weak", 24),
        ("strength", 24),
        ("exhaust", 10),
        ("heal", 14),
        ("energy", 10),
    ):
        if word in text:
            score += value
    draws = draw_card_count(card)
    if draws:
        score += 12 + draws * 4
    gain = energy_gain(card)
    if gain:
        score += 18 + gain * 8
    if poison_amount(card) > 0:
        score += 18
    return score


def selected_cards(state: Json) -> list[Json]:
    card_select = state.get("card_select", {})
    selected = card_select.get("selected_cards") or state.get("selected_cards") or []
    if selected:
        return selected
    cards = state.get("cards", [])
    return [card for card in cards if card.get("selected") or card.get("is_selected")]


def target_selection_count(state: Json) -> int:
    prompt = n(state.get("prompt"))
    match = re.search(r"\bchoose\s+(\d+)\b", prompt)
    if match:
        return int(match.group(1))
    match = re.search(r"\bselect\s+(\d+)\b", prompt)
    if match:
        return int(match.group(1))
    return 1


def log(message: str) -> None:
    print(message, flush=True)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class Pilot:
    def __init__(
        self,
        *,
        max_steps: int,
        delay: float,
        character: str,
        target_ascension: int,
        auto_continue_after_reflect: bool,
        auto_pick_card_rewards: bool,
        sts_tracker_pro_mode: bool,
    ):
        self.client = Sts2RawClient(timeout=15.0)
        self.max_steps = max_steps
        self.delay = delay
        self.character = character
        self.target_ascension = target_ascension
        self.requested_target_ascension = target_ascension
        self.must_abandon_save = False
        self.ascension_blocker: str | None = None
        self.logged_existing_lower_ascension = False
        self.logged_menu_context_gap = False
        self.bridge_failures = 0
        self.last_action_key: tuple[Any, ...] | None = None
        self.same_action_count = 0
        self.card_selection_memory: dict[tuple[Any, ...], set[int]] = {}
        self.skipped_card_reward_floors: set[tuple[Any, ...]] = set()
        self.claimed_reward_items: set[tuple[Any, ...]] = set()
        self.empty_event_proceed_attempts: set[tuple[Any, ...]] = set()
        self.known_deck: list[Json] = []
        self.picked_cards: list[Json] = []
        self.last_combat_plan: Json | None = None
        self.auto_continue_after_reflect = auto_continue_after_reflect
        self.auto_pick_card_rewards = auto_pick_card_rewards
        self.sts_tracker_pro_mode = sts_tracker_pro_mode
        self.sts_tracker_token = os.environ.get("STS_TRACKER_API_TOKEN", "")
        self.current_combat_actions: list[Json] = []
        self.current_combat_start: Json | None = None
        self.reflected_combat_floors: set[tuple[Any, ...]] = set()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.action_log_path = ROOT / "logs" / f"autopilot-{stamp}.jsonl"
        self.reflection_log_path = ROOT / "logs" / f"combat-reflections-{stamp}.jsonl"
        self.action_log_path.parent.mkdir(exist_ok=True)

    def state(self) -> Json:
        return normalize_state(self.client.get_state())

    def safe_state(self) -> Json | None:
        try:
            state = self.state()
        except (ApiError, OSError, TimeoutError) as exc:
            self.bridge_failures += 1
            log(f"bridge read failed ({self.bridge_failures}/{BRIDGE_FAILURE_LIMIT}): {exc}")
            time.sleep(min(5.0, self.delay * (2 + self.bridge_failures)))
            return None
        self.bridge_failures = 0
        return state

    def record(self, event: str, **data: Any) -> None:
        row = {"ts": datetime.now().isoformat(timespec="seconds"), "event": event, **data}
        with self.action_log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def record_reflection(self, **data: Any) -> None:
        row = {"ts": datetime.now().isoformat(timespec="seconds"), **data}
        with self.reflection_log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def update_deck_memory(self, state: Json) -> None:
        cards = deck_cards_from_state(state)
        if cards:
            self.known_deck = cards

    def profile(self, state: Json | None = None) -> Json:
        if state is not None:
            self.update_deck_memory(state)
        return deck_profile(self.known_deck + self.picked_cards)

    def status_line(self, step: int, state: Json) -> str:
        decision = state.get("decision")
        ctx = state.get("context", {})
        player = state.get("player", {})
        hp = player.get("hp")
        max_hp = player.get("max_hp")
        gold = player.get("gold")
        deck_size = len(deck_cards_from_state(state) or self.known_deck)
        parts = [
            f"step {step}: {decision}",
            f"act={ctx.get('act')} floor={ctx.get('floor')} asc={ctx.get('ascension')}",
            f"hp={hp}/{max_hp}",
        ]
        if gold is not None:
            parts.append(f"gold={gold}")
        if deck_size:
            parts.append(f"deck={deck_size}")
        parts.append(
            "mode="
            + ",".join(
                [
                    "auto-card" if self.auto_pick_card_rewards else "manual-card",
                    "tracker-pro" if self.sts_tracker_pro_mode else "tracker-basic",
                ]
            )
        )

        if decision == "combat_play":
            enemies = [
                f"{enemy.get('name') or enemy.get('entity_id')}:{enemy.get('hp')}"
                for enemy in live_enemies(state)
            ]
            hand = [card_name(card) for card in state.get("hand", [])]
            parts.extend(
                [
                    f"energy={player.get('energy')}",
                    f"block={player.get('block')}",
                    f"incoming={incoming_damage(state)}",
                    f"enemies={compact_list(enemies, 3)}",
                    f"hand={compact_list(hand, 5)}",
                ]
            )
        elif decision == "combat_rewards":
            items = []
            for item in state.get("items", []):
                name = card_name(item.get("card", item)) or n(item.get("name") or item.get("id"))
                state_tag = "claimed" if item.get("claimed") else "open"
                items.append(f"{item.get('index')}:{n(item.get('type'))}:{name}:{state_tag}")
            parts.extend(
                [
                    f"rewards={compact_list(items, 5)}",
                    f"open_potion_slots={player.get('open_potion_slots')}",
                    f"can_proceed={state.get('can_proceed')}",
                ]
            )
        elif decision == "card_reward":
            cards = [f"{card.get('index')}:{card_name(card)}" for card in state.get("cards", [])]
            parts.append(f"cards={compact_list(cards, 5)}")
        elif decision == "event_choice":
            options = [f"{opt.get('index')}:{opt.get('title')}" for opt in state.get("options", [])]
            parts.extend([f"event={state.get('event_name')}", f"options={compact_list(options, 4)}"])
        elif decision == "rest_site":
            options = [f"{opt.get('index')}:{opt.get('title') or opt.get('type')}" for opt in state.get("options", [])]
            parts.append(f"options={compact_list(options, 5)}")
        elif decision == "map_select":
            parts.append(f"map_choices={len(state.get('next_options', []))}")
        elif decision == "shop":
            items = [
                f"{item.get('index')}:{card_name(item)}:{item.get('cost') or item.get('price')}"
                for item in state.get("items", [])
            ]
            parts.append(f"shop_items={compact_list(items, 5)}")
        return " | ".join(parts)

    def combat_summary(self, state: Json) -> Json:
        player = state.get("player", {})
        needs_future_block = any(enemy_death_explosion_amount(enemy) > 0 for enemy in live_enemies(state))
        return {
            "act": state.get("context", {}).get("act"),
            "floor": state.get("context", {}).get("floor"),
            "room_type": inferred_room_type(state),
            "round": state.get("round"),
            "turn": state.get("turn"),
            "is_play_phase": state.get("is_play_phase"),
            "hp": player.get("hp"),
            "max_hp": player.get("max_hp"),
            "block": player.get("block"),
            "energy": state.get("energy") if state.get("energy") is not None else player.get("energy"),
            "incoming": incoming_damage(state),
            "ringing": is_ringing_limited(state),
            "skill_limited": is_skill_limited(state),
            "future_block_ceiling": int(state.get("future_block_ceiling") or (future_block_ceiling(state) if needs_future_block else 0)),
            "player_status": player.get("status", []),
            "draw_pile": [
                {"name": card_name(card), "type": card_type(card), "cost": card.get("cost"), "text": card_text(card)}
                for card in player.get("draw_pile", []) or state.get("draw_pile", []) or []
            ],
            "discard_pile": [
                {
                    "name": card_name(card),
                    "type": card_type(card),
                    "cost": card.get("cost"),
                    "damage": damage(card),
                    "block": block(card),
                    "text": card_text(card),
                }
                for card in player.get("discard_pile", []) or state.get("discard_pile", []) or []
            ],
            "exhaust_pile": [
                {"name": card_name(card), "type": card_type(card), "cost": card.get("cost"), "text": card_text(card)}
                for card in player.get("exhaust_pile", []) or state.get("exhaust_pile", []) or []
            ],
            "hand": [
                {
                    "index": card.get("index"),
                    "name": card_name(card),
                    "type": card_type(card),
                    "cost": card.get("cost"),
                    "can_play": card.get("can_play"),
                    "damage": damage(card),
                    "block": block(card),
                    "end_turn_hp_loss": end_turn_hand_hp_loss(card),
                    "text": card_text(card),
                }
                for card in state.get("hand", [])
            ],
            "enemies": [
                {
                    "id": enemy_entity_id(enemy),
                    "name": enemy.get("name"),
                    "hp": enemy.get("hp"),
                    "block": enemy.get("block"),
                    "incoming": intent_attack_damage(enemy),
                    "attack_hits": intent_attack_hits(enemy),
                    "death_explosion": enemy_death_explosion_amount(enemy),
                    "status": enemy.get("status", []),
                    "intents": enemy.get("intents", []),
                }
                for enemy in live_enemies(state)
            ],
            "potions": [
                {
                    "slot": potion.get("slot"),
                    "name": card_name(potion),
                    "can_use": potion.get("can_use_in_combat"),
                    "text": card_text(potion),
                }
                for potion in player.get("potions", []) or []
            ],
        }

    def record_combat_result(self, before: Json, after: Json, action: str, payload: Json, plan: Json | None = None) -> None:
        before_player = before.get("player", {})
        after_player = after.get("player", {})
        before_summary = self.combat_summary(before)
        after_summary = self.combat_summary(after) if after.get("decision") == "combat_play" else {
                "decision": after.get("decision"),
                "context": after.get("context"),
                "hp": after.get("player", {}).get("hp"),
                "max_hp": after.get("player", {}).get("max_hp"),
            }
        row = {
            "action": action,
            "payload": payload,
            "plan": plan,
            "before": before_summary,
            "after": after_summary,
            "hp_delta": (after_player.get("hp") or 0) - (before_player.get("hp") or 0),
            "enemy_hp_before": {enemy_entity_id(enemy): enemy_hp(enemy) for enemy in live_enemies(before)},
            "enemy_hp_after": {enemy_entity_id(enemy): enemy_hp(enemy) for enemy in live_enemies(after)},
        }
        if self.current_combat_start is None:
            self.current_combat_start = before_summary
        self.current_combat_actions.append(row)
        self.record("combat_action_result", **row)

    def reward_floor_key(self, state: Json) -> tuple[Any, ...]:
        ctx = state.get("context", {})
        return (ctx.get("act"), ctx.get("floor"), state.get("run", {}).get("ascension"))

    def reflect_current_combat(self, reward_state: Json) -> Json:
        start = self.current_combat_start or {}
        actions = list(self.current_combat_actions)
        reward_player = reward_state.get("player", {})
        start_hp = start.get("hp")
        end_hp = reward_player.get("hp")
        hp_lost = (start_hp - end_hp) if isinstance(start_hp, int) and isinstance(end_hp, int) else None
        enemies = start.get("enemies", [])
        cards_played = [
            action.get("plan", {}).get("sequence", [])[0]
            for action in actions
            if action.get("action") == "play_card" and action.get("plan")
        ]
        potions_used = [
            action.get("plan", {}).get("potion")
            for action in actions
            if action.get("action") == "use_potion"
        ]
        negative_plans = [
            action.get("plan")
            for action in actions
            if isinstance(action.get("plan"), dict) and float(action["plan"].get("score") or 0) < 0
        ]
        end_turns_with_energy = [
            action
            for action in actions
            if action.get("action") == "end_turn"
            and int(action.get("before", {}).get("energy") or 0) > 0
            and any(card.get("can_play") for card in action.get("before", {}).get("hand", []))
        ]
        random_exhaust_cards = [
            card
            for action in actions
            for card in action.get("before", {}).get("hand", [])
            if action.get("action") == "play_card"
            and action.get("payload", {}).get("card_index") == card.get("index")
            and "random" in card.get("text", "")
            and "exhaust" in card.get("text", "")
        ]
        issues: list[str] = []
        suggestions: list[str] = []
        if hp_lost is not None and start_hp:
            loss_ratio = hp_lost / max(1, int(start_hp))
            if hp_lost >= 20 or loss_ratio >= 0.35:
                issues.append(f"costly combat: lost {hp_lost} HP from {start_hp}")
                suggestions.append("Increase block/potion priority and avoid optional elite/hard fights until sustain recovers.")
        if negative_plans:
            issues.append(f"played {len(negative_plans)} negative-score combat plans")
            suggestions.append("When best plan is negative, prefer lethal race, potion use, or end-turn over low-impact block/card spam.")
        if end_turns_with_energy:
            issues.append(f"ended {len(end_turns_with_energy)} turns with playable cards and unused energy")
            suggestions.append("Improve sequence simulation for cost-changing cards and low-score but free value plays.")
        if random_exhaust_cards:
            issues.append("used random-exhaust cards during combat")
            suggestions.append("Only use random exhaust when hand has junk, lethal requires it, or incoming damage is otherwise unsafe.")
        if not potions_used and hp_lost is not None and hp_lost >= 18:
            issues.append("held potions through a costly combat")
            suggestions.append("Lower potion-use threshold for elite/boss fights and low-HP turns.")
        if len(set(cards_played)) <= 2 and len(cards_played) >= 6:
            issues.append("combat relied on a narrow repeated card pattern")
            suggestions.append("Reward scoring should seek draw/scaling/alternate defense if deck repeats weak plays.")
        quality = "clean"
        if hp_lost is not None and hp_lost >= 25:
            quality = "near_death" if end_hp is not None and end_hp <= 15 else "costly"
        elif hp_lost is not None and hp_lost >= 12:
            quality = "costly"
        reflection = {
            "context": reward_state.get("context", {}),
            "room_type": start.get("room_type"),
            "enemies": [enemy.get("name") for enemy in enemies],
            "start_hp": start_hp,
            "end_hp": end_hp,
            "hp_lost": hp_lost,
            "turn_actions": len(actions),
            "cards_played": cards_played,
            "potions_used": [p for p in potions_used if p],
            "quality": quality,
            "issues": issues,
            "suggestions": suggestions,
            "deck_profile": self.profile(reward_state),
            "action_log": str(self.action_log_path),
        }
        self.record("combat_reflection", **reflection)
        self.record_reflection(**reflection)
        log(
            "combat reflection: "
            f"{quality}, hp_lost={hp_lost}, issues={len(issues)}, "
            f"log={self.reflection_log_path.name}"
        )
        return reflection

    def clear_current_combat(self) -> None:
        self.current_combat_actions = []
        self.current_combat_start = None
        self.last_combat_plan = None

    def card_reward_score(self, card: Json, state: Json) -> float:
        score = reward_card_score(card, state)
        profile = self.profile(state)
        ctx = state.get("context", {})
        act = int(ctx.get("act") or state.get("run", {}).get("act") or 1)
        floor = int(ctx.get("floor") or state.get("run", {}).get("floor") or 1)
        hp = int(state.get("player", {}).get("hp") or 0)
        max_hp = max(1, int(state.get("player", {}).get("max_hp") or 1))
        hp_ratio = hp / max_hp
        name = card_base_name(card)
        text = card_text(card)
        ctype = card_type(card)

        if is_frontload_attack(card):
            if act == 1 and floor <= 8:
                score += 32
            elif profile["frontload_count"] < 4:
                score += 16
        if has_aoe(card):
            score += 18 if profile["aoe_count"] == 0 else 8
            if act >= 2:
                score += 10
        if block(card) > 0:
            if hp_ratio < 0.55:
                score += 24
            if hp_ratio < 0.40:
                score += 18
            if profile["block_count"] < max(4, profile["size"] // 4):
                score += 18
        if has_draw(card):
            score += 24 if profile["draw_count"] == 0 else 10
        if poison_amount(card) > 0:
            score += 20
            if has_aoe(card):
                score += 12
        if name == "piercing wail":
            score += 44
            if act >= 2 or floor >= 10:
                score += 18
            if profile["names"].count(name) == 0:
                score += 12
        if name == "corrosive wave":
            score += 30
            if act >= 1 and floor >= 12:
                score += 18
        if is_scaling(card):
            if act >= 2 or floor >= 10:
                score += 32 if profile["scaling_count"] == 0 else 12
            elif profile["frontload_count"] >= 3:
                score += 16
            else:
                score -= 8
        if "weak" in text:
            score += 18
        if "vulnerable" in text:
            score += 12 if profile["frontload_count"] >= 3 else 20
        if "exhaust" in text and any(name in profile["names"] for name in ("dark embrace", "feel no pain", "charon's ashes")):
            score += 18
        if "lose" in text and "hp" in text and hp_ratio < 0.55:
            score -= 28
        if profile["size"] >= 18 and score < 75:
            score -= 12
        if profile["size"] >= 22 and score < 85:
            score -= 24
        if profile["size"] >= 26 and score < 95:
            score -= 32
        if profile["names"].count(name) >= 2 and name not in {"shrug it off", "pommel strike", "true grit"}:
            score -= 14
        if ctype == "skill" and profile["attack_count"] < 6 and act == 1:
            score -= 10
        return score

    def deck_power_score(self, state: Json) -> float:
        profile = self.profile(state)
        return (
            profile["frontload_count"] * 14
            + profile["aoe_count"] * 10
            + profile["scaling_count"] * 12
            + profile["draw_count"] * 8
            + max(0, profile["avg_attack_damage"] - 6) * 2
            + profile["block_count"] * 4
            - max(0, profile["starter_count"] - 6) * 4
        )

    def map_node_type(self, node: Json) -> str:
        text = n(node)
        node_type = n(node.get("type") or node.get("room_type") or node.get("symbol") or node.get("node_type"))
        if "elite" in text or node_type == "elite":
            return "elite"
        if "rest" in text or "camp" in text or node_type == "restsite":
            return "rest"
        if "shop" in text or "merchant" in text:
            return "shop"
        if "treasure" in text or "chest" in text:
            return "treasure"
        if "event" in text or "unknown" in text or "?" in text:
            return "event"
        if "monster" in text or "enemy" in text:
            return "monster"
        if "boss" in text:
            return "boss"
        return node_type or "unknown"

    def map_node_key(self, node: Json) -> tuple[int, int] | None:
        if node.get("col") is None or node.get("row") is None:
            return None
        return int(node.get("col")), int(node.get("row"))

    def map_graph(self, state: Json) -> dict[tuple[int, int], Json]:
        graph: dict[tuple[int, int], Json] = {}
        for node in state.get("nodes", []) or []:
            key = self.map_node_key(node)
            if key is not None:
                graph[key] = node
        return graph

    def resolve_map_node(self, node: Json, state: Json) -> Json:
        key = self.map_node_key(node)
        if key is None:
            return node
        return self.map_graph(state).get(key, node)

    def map_child_nodes(self, node: Json, state: Json) -> list[Json]:
        graph = self.map_graph(state)
        resolved = self.resolve_map_node(node, state)
        children: list[Json] = []
        seen: set[tuple[int, int]] = set()
        for lead in resolved.get("leads_to", []) or []:
            key = self.map_node_key(lead)
            if key is None:
                children.append(lead)
                continue
            if key in seen:
                continue
            seen.add(key)
            children.append(graph.get(key, lead))
        for child in resolved.get("children", []) or []:
            key: tuple[int, int] | None = None
            if isinstance(child, (list, tuple)) and len(child) >= 2:
                key = (int(child[0]), int(child[1]))
            elif isinstance(child, dict):
                key = self.map_node_key(child)
            if key is None or key in seen:
                continue
            seen.add(key)
            children.append(graph.get(key, {"col": key[0], "row": key[1]}))
        return children

    def map_node_score(
        self,
        node: Json,
        state: Json,
        *,
        lookahead: bool = False,
        depth: int = 0,
        visited: set[tuple[int, int]] | None = None,
    ) -> float:
        node = self.resolve_map_node(node, state)
        visited = visited or set()
        key = self.map_node_key(node)
        if key is not None:
            if key in visited:
                return 0.0
            visited = {*visited, key}
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        hp_ratio = hp / max_hp
        gold = int(player.get("gold") or 0)
        ctx = state.get("context", {}) or state.get("run", {})
        act = int(ctx.get("act") or 1)
        floor = int(ctx.get("floor") or 0)
        profile = self.profile(state)
        power = self.deck_power_score(state)
        node_type = self.map_node_type(node)
        value = 0.0

        if node_type == "elite":
            if hp_ratio < 0.65:
                value -= 240
            elif hp_ratio < 0.80:
                value -= 130
            else:
                value += 8
            value += clamp((power - 110) * 0.45, -85, 35)
            if profile["frontload_count"] < 3:
                value -= 65
                if act >= 2 and hp_ratio < 0.85:
                    value -= 80
            if profile["block_count"] < 5:
                value -= 24
            if power < 75 and floor < 12:
                value -= 60
        elif node_type == "rest":
            value += 120 if hp_ratio < 0.55 else 70 if hp_ratio < 0.78 else 18
        elif node_type == "shop":
            value += 36 if gold >= 150 else 24 if gold >= 90 else 8
            if profile["starter_count"] >= 6 and gold >= 75:
                value += 14
        elif node_type == "monster":
            value += 12 if hp_ratio >= 0.70 else -26 if hp_ratio < 0.50 else -8
            if profile["frontload_count"] < 3:
                value += 10
        elif node_type == "treasure":
            value += 20
        elif node_type == "event":
            value += 22 if hp_ratio > 0.50 else 12
        elif node_type == "boss":
            value += 4

        if depth == 0 and hp_ratio <= 0.35:
            if node_type == "rest":
                value += 320
            elif node_type == "shop" and gold >= 75:
                value += 35
            elif node_type in {"monster", "elite"}:
                value -= 220
            else:
                value -= 70

        if lookahead:
            value *= 0.45
        if depth >= 5:
            return value
        children = self.map_child_nodes(node, state)
        if children:
            child_scores = [
                self.map_node_score(child, state, lookahead=True, depth=depth + 1, visited=visited)
                for child in children
            ]
            value += max(child_scores) if child_scores else 0.0
            child_types = {self.map_node_type(child) for child in children}
            if node_type == "elite" and "rest" in child_types:
                value += 18 if hp_ratio >= 0.78 else 6
            if node_type == "elite" and child_types & {"shop", "treasure"}:
                value += 10
        return value

    def act(self, action: str, state: Json | None = None, **payload: Any) -> bool:
        if state is not None:
            key = (self.state_sig(state), action, tuple(sorted(payload.items())))
            if key == self.last_action_key:
                self.same_action_count += 1
            else:
                self.last_action_key = key
                self.same_action_count = 0
            if self.same_action_count >= SAME_ACTION_LIMIT:
                log(f"blocked: refusing repeated action on unchanged state: {action} {payload}")
                self.record("blocked_repeated_action", action=action, payload=payload, decision=state.get("decision"))
                return False
        log(f"action {action} {payload}")
        self.record("action", action=action, payload=payload, decision=state.get("decision") if state else None)
        try:
            self.client.post_action(action, **payload)
        except (ApiError, OSError, TimeoutError) as exc:
            self.bridge_failures += 1
            log(f"bridge action failed ({self.bridge_failures}/{BRIDGE_FAILURE_LIMIT}): {exc}")
            self.record("bridge_action_failed", action=action, error=str(exc), failures=self.bridge_failures)
            return False
        settle = TRANSITION_SETTLE_SECONDS if action in ROOM_TRANSITION_ACTIONS else ACTION_SETTLE_SECONDS
        if action in COMBAT_SUPPORT_ACTIONS:
            settle = max(settle, 1.0)
        time.sleep(max(self.delay, settle))
        return True

    def state_sig(self, state: Json) -> tuple[Any, ...]:
        player = state.get("player", {})
        hand = tuple(
            (
                c.get("index"),
                c.get("id") or c.get("card_id") or card_name(c),
                c.get("can_play"),
                c.get("cost") or c.get("card_cost"),
            )
            for c in state.get("hand", [])
        )
        enemies = tuple(
            (
                enemy_entity_id(e),
                e.get("hp"),
                e.get("block"),
                tuple((i.get("type"), i.get("title"), i.get("description")) for i in e.get("intents", [])),
            )
            for e in state.get("enemies", [])
        )
        decision = state.get("decision")
        decision_payload: object
        if decision in {"combat_rewards", "shop"}:
            decision_payload = tuple(
                (
                    i.get("index"),
                    i.get("type") or i.get("category"),
                    i.get("claimed"),
                    i.get("is_stocked"),
                    i.get("can_afford"),
                    i.get("cost") or i.get("price"),
                    i.get("card_id") or i.get("relic_id") or i.get("potion_id"),
                )
                for i in state.get("items", [])
            )
        elif decision in {"card_reward", "card_select", "hand_select"}:
            decision_payload = (
                state.get("prompt"),
                state.get("preview_showing"),
                state.get("can_confirm"),
                tuple((c.get("index"), c.get("id") or c.get("card_id"), card_name(c)) for c in state.get("cards", [])),
                tuple((c.get("index"), c.get("id") or c.get("card_id"), card_name(c)) for c in selected_cards(state)),
            )
        elif decision == "map_select":
            decision_payload = (
                tuple((c.get("index"), c.get("col"), c.get("row"), c.get("type")) for c in state.get("choices", [])),
                tuple(state.get("current_position", {}).items()),
            )
        elif decision == "event_choice":
            decision_payload = (
                state.get("event_id"),
                state.get("in_dialogue"),
                tuple((o.get("index"), o.get("title"), o.get("description"), o.get("was_chosen")) for o in state.get("options", [])),
            )
        elif decision in {"treasure", "relic_select"}:
            decision_payload = tuple((r.get("index"), r.get("id") or r.get("relic_id"), r.get("claimed")) for r in state.get("relics", []))
        else:
            decision_payload = state.get("message")
        return (
            decision,
            state.get("run", {}).get("act"),
            state.get("run", {}).get("floor"),
            state.get("run", {}).get("ascension"),
            state.get("round"),
            state.get("turn"),
            state.get("is_play_phase"),
            player.get("hp"),
            player.get("block"),
            state.get("energy") if state.get("energy") is not None else player.get("energy"),
            player.get("gold"),
            hand,
            enemies,
            decision_payload,
        )

    def wait_for_state_change(self, before: Json, timeout: float = 4.0) -> Json:
        start = time.time()
        before_sig = self.state_sig(before)
        current = before
        while time.time() - start < timeout:
            maybe_state = self.safe_state()
            if maybe_state is None:
                if self.bridge_failures >= BRIDGE_FAILURE_LIMIT:
                    return current
                continue
            current = maybe_state
            if self.state_sig(current) != before_sig:
                return current
            time.sleep(self.delay)
        return current

    def is_waitable_stable_state(self, state: Json) -> bool:
        decision = state.get("decision")
        if decision == "combat_play" and not state.get("is_play_phase", False):
            return True
        if decision == "unknown":
            return True
        return False

    def run(self) -> int:
        last_sig: tuple[Any, ...] | None = None
        repeated_sig_count = 0
        for step in range(1, self.max_steps + 1):
            state = self.safe_state()
            if state is None:
                if self.bridge_failures >= BRIDGE_FAILURE_LIMIT:
                    log("blocked: bridge failed 3 times; use screenshot/UI fallback")
                    return 5
                continue
            self.update_deck_memory(state)
            sig = self.state_sig(state)
            if sig == last_sig:
                repeated_sig_count += 1
            else:
                repeated_sig_count = 0
                last_sig = sig
            if self.is_waitable_stable_state(state):
                repeated_sig_count = 0
            decision = state.get("decision")
            ctx = state.get("context", {})
            hp = state.get("player", {}).get("hp")
            max_hp = state.get("player", {}).get("max_hp")
            status = self.status_line(step, state)
            log(status)
            self.record("state", step=step, decision=decision, context=ctx, hp=hp, max_hp=max_hp, status=status)
            if repeated_sig_count >= 3:
                log("blocked: bridge state did not change after 3 retries; use screenshot/UI fallback")
                self.record("blocked_stale_state", decision=decision, context=ctx, hp=hp, max_hp=max_hp)
                print(state)
                return 5
            if self.ascension_blocker:
                log(f"blocked: {self.ascension_blocker}")
                self.record("blocked_ascension", message=self.ascension_blocker, context=ctx)
                return 6
            if self.is_wrong_active_ascension(state):
                current_ascension = state.get("run", {}).get("ascension")
                log(
                    f"active run ascension={current_ascension}, "
                    f"target ascension={self.target_ascension}; returning to menu to restart"
                )
                self.must_abandon_save = True
            handled = self.step(state)
            if handled == "done":
                return self.finish_code(state)
            if handled == "paused":
                return 6
            if not handled:
                log(f"blocked: no safe handler for decision={decision}")
                print(state)
                return 2
        log(f"blocked: reached max steps {self.max_steps}")
        return 3

    def is_wrong_active_ascension(self, state: Json) -> bool:
        if state.get("decision") == "menu":
            return False
        current_ascension = state.get("run", {}).get("ascension")
        if current_ascension is None:
            return False
        current = int(current_ascension)
        target = int(self.target_ascension)
        ctx = state.get("context", {})
        floor = int(ctx.get("floor") or state.get("run", {}).get("floor") or 0)
        if current < target:
            if not self.logged_existing_lower_ascension:
                log(
                    f"active save is ascension {current} at floor {floor}, below requested "
                    f"ascension {self.requested_target_ascension}; restarting instead of continuing"
                )
                self.record(
                    "restart_existing_lower_ascension",
                    requested=self.requested_target_ascension,
                    actual=current_ascension,
                    context=ctx,
                )
                self.logged_existing_lower_ascension = True
            return True
        if current != target and not self.logged_existing_lower_ascension:
            log(
                f"active save is ascension {current} at floor {floor}, not requested "
                f"ascension {self.requested_target_ascension}; restarting instead of continuing"
            )
            self.record(
                "restart_existing_wrong_ascension",
                requested=self.requested_target_ascension,
                actual=current_ascension,
                context=ctx,
            )
            self.logged_existing_lower_ascension = True
        return current != target

    def target_ascension_satisfied(self, state: Json) -> bool:
        current_ascension = state.get("run", {}).get("ascension") or state.get("context", {}).get("ascension")
        if current_ascension is None:
            return self.requested_target_ascension <= 0
        return int(current_ascension) == int(self.requested_target_ascension)

    def menu_has_saved_run(self, state: Json) -> bool:
        message = n(state.get("message"))
        if state.get("can_continue_game") and state.get("can_abandon_game"):
            if "no run in progress" in message and not self.logged_menu_context_gap:
                self.record(
                    "missing_training_context",
                    decision=state.get("decision"),
                    screen=state.get("screen"),
                    missing_fields=[
                        "saved_run_metadata",
                        "active_run_vs_saved_run_status",
                        "accurate_start_game_availability",
                    ],
                    observed={
                        "message": state.get("message"),
                        "can_continue_game": state.get("can_continue_game"),
                        "can_abandon_game": state.get("can_abandon_game"),
                        "can_start_new_game": state.get("can_start_new_game"),
                        "run": state.get("run"),
                        "context": state.get("context"),
                    },
                    needed_source="bridge menu state or screenshot fallback",
                    rationale=(
                        "main menu can show a saved run even when the bridge reports no active run; "
                        "start_new_game is unavailable until the saved run is abandoned"
                    ),
                )
                self.logged_menu_context_gap = True
            return True
        if "no run in progress" in message:
            return False
        run = state.get("run") or {}
        ctx = state.get("context") or {}
        if any(run.get(key) is not None for key in ("act", "floor", "ascension", "character")):
            return True
        if any(ctx.get(key) is not None for key in ("act", "floor", "ascension")):
            return True
        menu = state.get("menu") or {}
        if menu.get("saved_run") or menu.get("continue_run"):
            return True
        return bool(state.get("can_continue_game") and not state.get("can_start_new_game"))

    def reward_screen_key(self, state: Json) -> tuple[Any, ...]:
        ctx = state.get("context", {})
        return (
            ctx.get("act") or state.get("run", {}).get("act"),
            ctx.get("floor") or state.get("run", {}).get("floor"),
            ctx.get("ascension") or state.get("run", {}).get("ascension"),
        )

    def finish_code(self, state: Json) -> int:
        player = state.get("player", {})
        if int(player.get("hp") or 0) <= 0:
            log("finished: death game_over state detected")
            return 4
        text = n(
            {
                "screen_type": state.get("screen_type"),
                "title": state.get("title"),
                "result": state.get("result"),
                "message": state.get("message"),
                "summary": state.get("summary"),
            }
        )
        if any(word in text for word in ("victory", "win", "won", "cleared")):
            log("finished: victory-like game_over state detected")
            return 0
        log("finished: game_over without victory marker")
        return 4

    def low_hp(self, state: Json, threshold: float = 0.45) -> bool:
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        return hp / max_hp < threshold

    def choose_combat_card(self, state: Json) -> Json | None:
        self.last_combat_plan = None
        energy = int(state.get("energy") or 0)
        ringing = is_ringing_limited(state)

        def combat_filter(card: Json) -> bool:
            return should_play(card, state) and not unsafe_setup_power_under_pressure(card, state)

        playable = [
            c for c in state.get("hand", []) if can_afford_card(c, energy) and combat_filter(c)
        ]
        if not playable:
            return None

        sim_plan = combat_simulator.simulate_best_sequence(
            self.combat_summary(state),
            card_score=lambda card: combat_card_score(card, state),
            card_filter=combat_filter,
            max_cards=1 if ringing else 5,
            candidate_limit=10,
        )
        sim_indexes = sim_plan.get("card_indexes") or []
        sim_score = float(sim_plan.get("score") or float("-inf"))
        incoming = incoming_damage(state)
        current_block = int(state.get("player", {}).get("block") or 0)
        hp = int(state.get("player", {}).get("hp") or 0)
        max_hp = max(1, int(state.get("player", {}).get("max_hp") or 1))
        hp_ratio = hp / max_hp
        room_type = inferred_room_type(state)
        serious_fight = room_type in {"boss", "elite"}
        leak = int(sim_plan.get("leak") or 0)
        setup_power = None if ringing else self.choose_setup_power(state, playable, sim_plan)
        if setup_power is not None:
            self.last_combat_plan = {
                "source": "setup_power_override",
                "score": round(combat_card_score(setup_power, state), 2),
                "sequence": [card_name(setup_power)],
                "card_indexes": [setup_power.get("index")],
                "energy": energy,
                "incoming": incoming,
                "leak": leak,
                "lethal": False,
                "before": self.combat_summary(state),
            }
            self.record("combat_plan", **self.last_combat_plan)
            log(f"combat setup power override: {card_name(setup_power)}")
            return setup_power
        scaling_card = None if ringing else self.choose_long_fight_scaling_skill(state, playable, sim_plan)
        if scaling_card is not None:
            self.last_combat_plan = {
                "source": "long_fight_scaling_override",
                "score": round(combat_card_score(scaling_card, state), 2),
                "sequence": [card_name(scaling_card)],
                "card_indexes": [scaling_card.get("index")],
                "energy": energy,
                "incoming": incoming,
                "leak": leak,
                "lethal": False,
                "before": self.combat_summary(state),
            }
            self.record("combat_plan", **self.last_combat_plan)
            log(f"combat long-fight scaling override: {card_name(scaling_card)}")
            return scaling_card
        if sim_indexes and not sim_plan.get("lethal") and (serious_fight or hp_ratio < 0.60):
            def defensive_card_score(card: Json) -> float:
                return (
                    block(card) * 12
                    + mitigation_prevention(card, state) * 16
                    + utility_score(card)
                    + discard_payoff_score(card, state) * 0.8
                    + (24 if "weak" in card_text(card) else 0)
                    + (18 if "vulnerable" in card_text(card) else 0)
                )

            def defensive_card_filter(card: Json) -> bool:
                text = card_text(card)
                return combat_filter(card) and (
                    block(card) > 0
                    or "weak" in text
                    or "vulnerable" in text
                    or has_draw(card)
                    or mitigation_prevention(card, state) > 0
                    or discard_payoff_score(card, state) > 0
                )

            defensive_plan = combat_simulator.simulate_best_sequence(
                self.combat_summary(state),
                card_score=defensive_card_score,
                card_filter=defensive_card_filter,
                max_cards=1 if ringing else 5,
                candidate_limit=10,
            )
            defensive_indexes = defensive_plan.get("card_indexes") or []
            defensive_leak = int(defensive_plan.get("leak") or 0)
            leak_improvement = leak - defensive_leak
            unsafe_leak = leak >= max(6, int(hp * 0.22)) or (incoming > current_block and hp_ratio < 0.45)
            required_improvement = 2 if hp_ratio < 0.45 and leak >= max(8, int(hp * 0.40)) else max(4, int(incoming * 0.20))
            if defensive_indexes and unsafe_leak and leak_improvement >= required_improvement:
                defensive_first = next((card for card in playable if card.get("index") == defensive_indexes[0]), None)
                if defensive_first is not None:
                    self.last_combat_plan = {
                        "source": "defensive_override",
                        "score": defensive_plan.get("score"),
                        "sequence": defensive_plan.get("sequence") or [],
                        "card_indexes": defensive_indexes,
                        "energy": energy,
                        "incoming": incoming,
                        "leak": defensive_leak,
                        "replaced_leak": leak,
                        "lethal": defensive_plan.get("lethal"),
                        "damage_done": defensive_plan.get("damage_done"),
                        "block": defensive_plan.get("block"),
                        "before": self.combat_summary(state),
                    }
                    self.record("combat_plan", **self.last_combat_plan)
                    log(
                        "combat defensive override: "
                        + " -> ".join(str(name) for name in defensive_plan.get("sequence") or [])
                        + f" leak={defensive_leak} replaced_leak={leak}"
                    )
                    return defensive_first
        if sim_indexes:
            first_index = sim_indexes[0]
            first_card = next((card for card in playable if card.get("index") == first_index), None)
            if first_card is not None:
                if (
                    sim_score < 5
                    and incoming_damage(state) <= current_block
                    and not sim_plan.get("lethal")
                    and not serious_fight
                    and int(sim_plan.get("damage_done") or 0) <= 0
                ):
                    return None
                self.last_combat_plan = {
                    "source": "one_turn_sim",
                    "score": round(sim_score, 2),
                    "sequence": sim_plan.get("sequence") or [],
                    "card_indexes": sim_indexes,
                    "energy": energy,
                    "incoming": incoming_damage(state),
                    "leak": sim_plan.get("leak"),
                    "lethal": sim_plan.get("lethal"),
                    "damage_done": sim_plan.get("damage_done"),
                    "block": sim_plan.get("block"),
                    "before": self.combat_summary(state),
                }
                self.record("combat_plan", **self.last_combat_plan)
                log(
                    "combat sim plan: "
                    + " -> ".join(str(name) for name in sim_plan.get("sequence") or [])
                    + f" score={sim_score:.1f} leak={sim_plan.get('leak')}"
                )
                return first_card

        best_score = float("-inf")
        best_sequence: tuple[Json, ...] = ()
        capped = sorted(playable, key=lambda c: combat_card_score(c, state), reverse=True)[:7]
        for length in range(1, min(1 if ringing else 5, len(capped)) + 1):
            for sequence in itertools.permutations(capped, length):
                if not sequence_fits_energy(sequence, energy):
                    continue
                if not sequence_respects_skill_limit(sequence, state):
                    continue
                score = self.combat_sequence_score(sequence, state)
                if score > best_score:
                    best_score = score
                    best_sequence = sequence
        if not best_sequence:
            return max(playable, key=lambda c: combat_card_score(c, state))
        current_block = int(state.get("player", {}).get("block") or 0)
        if (
            best_score < 5
            and incoming_damage(state) <= current_block
            and room_type not in {"boss", "elite"}
            and not any(damage(card) > 0 for card in best_sequence)
        ):
            return None
        self.last_combat_plan = {
            "score": round(best_score, 2),
            "sequence": [card_name(card) for card in best_sequence],
            "card_indexes": [card.get("index") for card in best_sequence],
            "energy": energy,
            "incoming": incoming_damage(state),
            "before": self.combat_summary(state),
        }
        self.record("combat_plan", **self.last_combat_plan)
        log("combat plan: " + " -> ".join(card_name(card) for card in best_sequence) + f" score={best_score:.1f}")
        return best_sequence[0]

    def choose_long_fight_scaling_skill(self, state: Json, playable: list[Json], sim_plan: Json) -> Json | None:
        if sim_plan.get("lethal"):
            return None
        room_type = inferred_room_type(state)
        target = target_enemy(state)
        target_hp = enemy_hp(target) if target else 0
        if room_type not in {"boss", "elite"} and attack_intensity(state) < 100 and target_hp < 80:
            return None
        incoming = incoming_damage(state)
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        hp_ratio = hp / max_hp
        current_block = int(player.get("block") or 0)
        energy = int(state.get("energy") or 0)
        baseline_leak = int(sim_plan.get("leak") or 0)
        skill_limited = is_skill_limited(state)
        candidates = [
            card
            for card in playable
            if card_base_name(card) in LONG_FIGHT_SCALING_SKILLS and card_cost(card) <= energy
        ]
        if not candidates:
            return None
        for card in sorted(candidates, key=lambda c: combat_card_score(c, state), reverse=True):
            remaining_energy = energy - card_cost(card)
            affordable_block = current_block
            spent = 0
            other_playables = [
                other
                for other in playable
                if other.get("index") != card.get("index") and card_type(other) != "power"
            ]
            skills_taken = 1 if skill_limited and card_type(card) == "skill" else 0
            for block_amount, cost, other_type in sorted(
                ((block(other), card_cost(other), card_type(other)) for other in other_playables if block(other) > 0),
                reverse=True,
            ):
                if skill_limited and other_type == "skill" and skills_taken >= 1:
                    continue
                if spent + cost <= remaining_energy:
                    affordable_block += block_amount
                    spent += cost
                    if other_type == "skill":
                        skills_taken += 1
            leak_after_scaling = max(0, incoming - affordable_block)
            if leak_after_scaling >= hp:
                continue
            if incoming == 0 or leak_after_scaling <= baseline_leak:
                return card
            tolerated_leak = max(10, int(hp * (0.25 if hp_ratio >= 0.65 else 0.16)))
            if room_type == "boss" and target_hp >= 80:
                tolerated_leak += 4
            if leak_after_scaling <= tolerated_leak:
                return card
        return None

    def choose_setup_power(self, state: Json, playable: list[Json], sim_plan: Json) -> Json | None:
        if sim_plan.get("lethal"):
            return None
        powers = [card for card in playable if card_type(card) == "power"]
        if not powers:
            return None
        incoming = incoming_damage(state)
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        current_block = int(player.get("block") or 0)
        energy = int(state.get("energy") or 0)
        skill_limited = is_skill_limited(state)
        has_shivs = has_shiv_support(state)

        def priority(card: Json) -> float:
            name = card_base_name(card)
            score = combat_card_score(card, state)
            if name == "noxious fumes":
                score += 90
                if len(live_enemies(state)) >= 2:
                    score += 25
            elif name == "accuracy":
                score += 80 if has_shivs else 20
            elif name == "envenom":
                has_attacks = any(card_type(card) == "attack" for card in playable)
                score += 85 if has_shivs or has_attacks else 35
            elif name == "well-laid plans":
                score += 95
            elif name in PREMIUM_SETUP_POWERS:
                score += 75
            else:
                score += 25
            return score

        for power in sorted(powers, key=priority, reverse=True):
            if unsafe_setup_power_under_pressure(power, state):
                continue
            remaining_energy = energy - card_cost(power)
            if remaining_energy < 0:
                continue
            other_playables = [card for card in playable if card.get("index") != power.get("index")]
            affordable_block = current_block
            spent = 0
            block_options = sorted(
                ((block(card), card_cost(card), card_type(card)) for card in other_playables if block(card) > 0),
                reverse=True,
            )
            skills_taken = 0
            for block_amount, cost, other_type in block_options:
                if skill_limited and other_type == "skill" and skills_taken >= 1:
                    continue
                if spent + cost <= remaining_energy:
                    affordable_block += block_amount
                    spent += cost
                    if other_type == "skill":
                        skills_taken += 1
            leak_after_power = max(0, incoming - affordable_block)
            baseline_leak = int(sim_plan.get("leak") or 0)
            hp_ratio_after = (hp - leak_after_power) / max_hp
            if leak_after_power >= hp:
                continue
            if incoming > current_block and hp / max_hp < 0.45 and leak_after_power > 0:
                continue
            if incoming > current_block and hp / max_hp < 0.55 and leak_after_power > min(baseline_leak, 2):
                continue
            if incoming > current_block and leak_after_power > baseline_leak + max(3, int(incoming * 0.15)):
                continue
            if card_base_name(power) == "envenom" and incoming >= 12 and leak_after_power > max(4, int(hp * 0.12)):
                continue
            if leak_after_power > max(12, int(hp * 0.35)) and hp_ratio_after < 0.45:
                continue
            if priority(power) >= 105:
                return power
        return None

    def combat_sequence_score(self, sequence: tuple[Json, ...], state: Json) -> float:
        incoming = incoming_damage(state)
        current_block = int(state.get("player", {}).get("block") or 0)
        hp = int(state.get("player", {}).get("hp") or 0)
        max_hp = max(1, int(state.get("player", {}).get("max_hp") or 1))
        hp_ratio = hp / max_hp
        target = target_enemy(state)
        target_hp = enemy_hp(target) if target else 999
        total_damage = 0
        total_block = current_block
        total_hp_loss = 0
        utility = 0.0
        spent = 0
        available_energy = int(state.get("energy") or 0)
        temporary_strength = 0
        vulnerable = any("vulnerable" in n(status) for status in (target or {}).get("status", []))
        for card in sequence:
            text = card_text(card)
            cost = effective_card_cost(card, available_energy)
            available_energy = max(0, available_energy - cost)
            dmg = damage(card)
            if dmg > 0:
                dmg += temporary_strength
                if vulnerable:
                    dmg = int(dmg * 1.5)
            total_damage += dmg
            total_block += block(card)
            if not end_turn_hand_hp_loss(card):
                total_hp_loss += hp_loss(card)
            utility += utility_score(card)
            gained_energy = energy_gain(card)
            if gained_energy:
                available_energy += gained_energy
                utility += gained_energy * 10
            spent += cost
            if "strength" in text:
                nums = all_numbers(text)
                if nums:
                    temporary_strength += max(nums)
            if "vulnerable" in text:
                vulnerable = True
            if "weak" in text and incoming:
                utility += min(12, incoming * 0.25)
        mitigated = min(incoming, total_block)
        unblocked = max(0, incoming - total_block)
        effective_hp_after = hp - total_hp_loss - unblocked
        lethal_bonus = 90 if target and total_damage >= target_hp else 0
        all_enemies_lethal = (
            bool(live_enemies(state))
            and any(has_aoe(card) for card in sequence)
            and total_damage >= sum(enemy_hp(enemy) for enemy in live_enemies(state))
        )
        if all_enemies_lethal:
            lethal_bonus += 120
        overblock_penalty = max(0, total_block - incoming - 8) * (0.8 if incoming else 1.5)
        block_weight = 7.5 if hp_ratio < 0.45 else 5.0 if hp_ratio < 0.70 else 4.0
        leak_penalty = 24.0 if hp_ratio < 0.45 else 13.0 if hp_ratio < 0.70 else 9.0
        life_loss_penalty = 42.0 if hp_ratio < 0.55 else 24.0 if incoming > current_block else 12.0
        death_penalty = 10000.0 if effective_hp_after <= 0 and not lethal_bonus else 0.0
        return (
            total_damage * 3.4
            + mitigated * block_weight
            + utility
            + lethal_bonus
            + spent * 1.2
            - total_hp_loss * life_loss_penalty
            - unblocked * leak_penalty
            - overblock_penalty
            - death_penalty
        )

    def choose_emergency_potion(self, state: Json) -> tuple[Json, Json] | None:
        incoming = incoming_damage(state)
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        block_now = int(player.get("block") or 0)
        room_type = inferred_room_type(state)
        target = target_enemy(state)
        enemies = live_enemies(state)
        playable = [card for card in state.get("hand", []) if card.get("can_play")]
        energy = int(state.get("energy") or 0)
        hp_ratio = hp / max_hp
        leak_now = max(0, incoming - block_now)
        sim_plan = combat_simulator.simulate_best_sequence(
            self.combat_summary(state),
            card_score=lambda card: combat_card_score(card, state),
            card_filter=lambda card: should_play(card, state) and not unsafe_setup_power_under_pressure(card, state),
            candidate_limit=8,
        )
        planned_leak_value = sim_plan.get("leak")
        planned_leak = int(planned_leak_value if planned_leak_value is not None else leak_now)
        planned_score = float(sim_plan.get("score") or 0.0)
        planned_lethal = bool(sim_plan.get("lethal"))
        serious_fight = (
            room_type in {"boss", "elite"}
            or hp <= max(30, int(max_hp * 0.40))
            or (hp_ratio <= 0.55 and (incoming >= 16 or leak_now >= max(10, int(max_hp * 0.18))))
            or (len(enemies) >= 3 and incoming >= 12)
            or (planned_leak >= max(8, int(max_hp * 0.16)) and not planned_lethal)
            or (planned_score < -80 and incoming > 0 and not planned_lethal)
        )
        potion_worth_fight = room_type in {"boss", "elite"} or planned_leak >= hp or hp_ratio <= 0.40
        potion_worth_fight = potion_worth_fight or planned_leak >= max(16, int(max_hp * 0.25))
        potion_worth_fight = potion_worth_fight or (planned_score < -120 and incoming > 0 and not planned_lethal)
        if planned_lethal and planned_leak <= 0:
            return None
        hand_cost = sum(effective_card_cost(card, energy) for card in playable)
        good_playables = [
            card
            for card in playable
            if damage(card) >= 9 or block(card) >= 8 or utility_score(card) >= 18 or combat_card_score(card, state) >= 55
        ]

        def target_payload(potion: Json, enemy: Json | None = target) -> Json:
            if enemy and potion_needs_enemy_target(potion):
                return {"target": enemy_entity_id(enemy)}
            return {}

        def delayed_damage_target() -> Json | None:
            if not enemies:
                return target
            return max(
                enemies,
                key=lambda enemy: (
                    intent_attack_damage(enemy) * 3
                    + enemy_scaling_threat(enemy) * 0.25
                    + min(enemy_hp(enemy), 45)
                ),
            )

        def should_spend_exhausting_draw(potion: Json) -> bool:
            if not is_draw_potion(potion) or energy <= 0:
                return False
            if not is_exhausting_draw_potion(potion):
                return incoming > block_now and (
                    planned_leak > 0
                    or planned_leak >= hp
                    or planned_score < -60
                    or hp_ratio <= 0.45
                    or len(good_playables) <= 1
                )
            if planned_leak >= max(8, int(hp * 0.25)) and not planned_lethal:
                return True
            if planned_score < -120 and incoming > 0 and not planned_lethal:
                return True
            useful_cards = [
                card
                for card in playable
                if damage(card) >= 8 or block(card) >= 6 or "weak" in card_text(card) or utility_score(card) >= 18
            ]
            return len(useful_cards) <= 1 and incoming > block_now

        discard_pile = player.get("discard_pile", []) or state.get("discard_pile", [])

        def recall_card_score(card: Json) -> float:
            score = combat_card_score(card, state)
            if incoming > block_now:
                score += block(card) * (18 if hp_ratio <= 0.35 else 12)
                score += strength_loss_prevention(card, state) * 9
            target_for_card = target_enemy_for_card(card, state)
            if target_for_card and damage(card) >= enemy_hp(target_for_card):
                score += 120
            if has_draw(card):
                score += 18
            return score

        def should_spend_recall(potion: Json) -> bool:
            if not is_recall_potion(potion) or not discard_pile:
                return False
            best_recall = max(discard_pile, key=recall_card_score)
            best_recall_score = recall_card_score(best_recall)
            if planned_leak >= hp and best_recall_score >= 30:
                return True
            if hp_ratio <= 0.35 and incoming > block_now and best_recall_score >= 35:
                return True
            if serious_fight and planned_leak >= max(6, int(hp * 0.25)) and best_recall_score >= 45:
                return True
            if potion_worth_fight and planned_score < -180 and best_recall_score >= 50:
                return True
            return False

        def attack_budget(extra_strength: int = 0) -> tuple[int, int]:
            remaining = energy
            total = 0
            count = 0
            attack_values: list[tuple[float, int, int]] = []
            for card in playable:
                name = card_base_name(card)
                cost = effective_card_cost(card, energy)
                value = damage(card)
                if name == "blade dance":
                    value = 12
                    value += extra_strength * 3
                elif value > 0:
                    value += extra_strength
                if value <= 0:
                    continue
                attack_values.append((value / max(1, cost), cost, value))
            for _, cost, value in sorted(attack_values, reverse=True):
                if cost <= remaining:
                    remaining -= cost
                    total += value
                    count += 1
            return total, count

        base_attack_damage, base_attack_count = attack_budget(0)
        flex_attack_damage, flex_attack_count = attack_budget(5)
        for potion in player.get("potions", []):
            if not potion.get("can_use_in_combat", True):
                continue
            text = card_text(potion)
            name = card_name(potion)
            if should_spend_recall(potion):
                return potion, {}
            if serious_fight and is_regen_potion(potion):
                if room_type == "boss" and hp <= max_hp - 10:
                    return potion, {}
                if hp_ratio <= 0.45 and hp <= max_hp - 8:
                    return potion, {}
            if is_block_potion(potion) and incoming > block_now:
                potion_block = block_potion_projected_block(potion, block_now)
                potion_leak = max(0, incoming - potion_block)
                leak_saved = planned_leak - potion_leak
                affordable_block_cards = [
                    card
                    for card in playable
                    if block(card) > 0 and can_afford_card(card, energy)
                ]
                if potion_block > block_now and leak_saved > 0:
                    if planned_leak >= hp or hp_ratio <= 0.35:
                        if energy <= 0 or not affordable_block_cards or leak_saved >= max(6, int(hp * 0.40)):
                            return potion, {}
                    if serious_fight and planned_leak >= max(8, int(max_hp * 0.14)) and leak_saved >= max(8, int(incoming * 0.30)):
                        return potion, {}
            if serious_fight and is_delayed_damage_potion(potion):
                delayed_target = delayed_damage_target()
                if delayed_target and (
                    len(enemies) >= 2
                    or incoming >= max(12, int(hp * 0.35))
                    or hp_ratio <= 0.60
                    or planned_score < -50
                ):
                    return potion, target_payload(potion, delayed_target)
            if is_strength_potion(potion) and target and flex_attack_count > 0:
                scaling_threat = enemy_scaling_threat(target)
                if flex_attack_damage >= enemy_hp(target) and base_attack_damage < enemy_hp(target):
                    if potion_worth_fight or incoming > block_now or scaling_threat >= 80:
                        return potion, {}
                if potion_worth_fight and scaling_threat >= 80 and (flex_attack_count >= 2 or incoming >= max(14, int(hp * 0.45))):
                    return potion, {}
                if potion_worth_fight and hp_ratio <= 0.45 and incoming >= max(16, int(hp * 0.55)) and flex_attack_damage >= base_attack_damage + 10:
                    return potion, {}
            if is_dexterity_potion(potion) and any(block(card) > 0 for card in playable):
                scaling_pressure = bool(target and enemy_scaling_threat(target) >= 40 and planned_leak > 0)
                if (
                    planned_leak >= max(6, int(max_hp * 0.10))
                    or incoming >= max(18, int(hp * 0.45))
                    or scaling_pressure
                ):
                    return potion, {}
            if serious_fight and is_upgrade_potion(potion) and any(card.get("can_play") for card in playable):
                strong_upgrade_targets = [
                    card
                    for card in playable
                    if damage(card) >= 8
                    or block(card) >= 6
                    or strength_loss_prevention(card, state) >= 8
                    or "draw" in card_text(card)
                ]
                if (
                    room_type == "boss"
                    and incoming > 0
                    and (planned_leak > 0 or hp_ratio <= 0.65 or len(strong_upgrade_targets) >= 2)
                ):
                    return potion, {}
                if planned_score < -80 and (planned_leak > 0 or hp_ratio <= 0.60):
                    return potion, {}
            if serious_fight and should_spend_exhausting_draw(potion):
                if room_type == "boss" and (planned_leak > 0 or len(good_playables) <= 1 or planned_score < -80):
                    return potion, {}
            if (
                serious_fight
                and incoming > block_now
                and planned_leak >= max(10, int(hp * 0.30))
                and not planned_lethal
            ):
                if is_card_generation_potion(potion):
                    return potion, {}
                if should_spend_exhausting_draw(potion):
                    return potion, {}
                if should_spend_recall(potion):
                    return potion, {}
                if is_energy_potion(potion) and (hand_cost > energy or len(good_playables) >= 2):
                    return potion, {}
            if serious_fight and hp_ratio <= 0.55:
                if is_dexterity_potion(potion) and any(block(card) > 0 for card in playable):
                    return potion, {}
                if potion_worth_fight and is_strength_potion(potion) and flex_attack_count > 0:
                    return potion, {}
                if should_spend_exhausting_draw(potion):
                    return potion, {}
                if should_spend_recall(potion):
                    return potion, {}
                if is_energy_potion(potion) and (hand_cost > energy + 1 or len(good_playables) >= 2):
                    return potion, {}
                if is_power_potion(potion):
                    return potion, {}
                if is_card_generation_potion(potion) and (
                    incoming > block_now or planned_leak > 0 or (incoming > 0 and planned_score < -80)
                ):
                    return potion, {}
                if is_upgrade_potion(potion) and any(card.get("can_play") for card in playable):
                    return potion, {}
            if serious_fight and "buffer" in text and incoming > 0:
                return potion, {}
            if serious_fight and ("extra time" in text or "duplicator" in name):
                duplicate_lethal = bool(
                    target
                    and any(0 < damage(card) < enemy_hp(target) <= damage(card) * 2 for card in playable)
                )
                duplicate_defense = planned_leak >= max(8, int(max_hp * 0.12)) and any(
                    block(card) >= 8 or strength_loss_prevention(card, state) >= 8 for card in playable
                )
                if duplicate_lethal or duplicate_defense or (room_type in {"boss", "elite"} and planned_score < -120):
                    return potion, {}
            if serious_fight and ("weak" in text or "vulnerable" in text):
                if not potion_worth_fight and planned_leak < max(10, int(max_hp * 0.16)):
                    continue
                payload: Json = {}
                if n(potion.get("target_type")) in {"anyenemy", "enemy"} and target:
                    payload["target"] = enemy_entity_id(target)
                return potion, payload
        leak = leak_now
        if leak <= 0:
            return None
        hand_block = sum(block(card) for card in state.get("hand", []) if card.get("can_play"))
        large_hit = leak >= max(10, int(max_hp * 0.20))
        if hp_ratio <= 0.30 or leak >= hp:
            for potion in player.get("potions", []):
                if not potion.get("can_use_in_combat", True):
                    continue
                text = card_text(potion)
                name = card_name(potion)
                if is_block_potion(potion):
                    return potion, {}
                if "buffer" in text:
                    return potion, {}
                if is_strength_potion(potion) and flex_attack_count > 0:
                    return potion, {}
                if is_dexterity_potion(potion) and any(block(card) > 0 for card in playable):
                    return potion, {}
                if is_delayed_damage_potion(potion) and target:
                    return potion, target_payload(potion, delayed_damage_target())
                if (
                    should_spend_exhausting_draw(potion)
                    or should_spend_recall(potion)
                    or is_energy_potion(potion)
                    or is_power_potion(potion)
                    or is_upgrade_potion(potion)
                    or is_card_generation_potion(potion)
                ):
                    return potion, {}
                if any(word in text or word in name for word in ("damage", "fire", "explosive")) and target:
                    return potion, target_payload(potion, target)
        if leak + max(0, leak - hand_block) < hp and hp_ratio >= 0.45 and not large_hit:
            return None
        for potion in player.get("potions", []):
            text = card_text(potion)
            name = card_name(potion)
            if not potion.get("can_use_in_combat", True):
                continue
            if is_block_potion(potion):
                return potion, {}
            if "buffer" in text and leak >= hp:
                return potion, {}
            if is_delayed_damage_potion(potion) and target:
                return potion, target_payload(potion, delayed_damage_target())
            if ("weak" in text or "vulnerable" in text or "fear" in name) and target:
                return potion, target_payload(potion, target)
            if any(word in text or word in name for word in ("damage", "fire", "explosive")) and target:
                if large_hit or enemy_hp(target) <= max(20, first_number(text)):
                    return potion, target_payload(potion, target)
        if target:
            for potion in player.get("potions", []):
                text = card_text(potion)
                if "weak" in text and potion.get("can_use_in_combat", True):
                    return potion, target_payload(potion, target)
        return None

    def step(self, state: Json) -> bool | str:
        decision = state.get("decision")
        if self.must_abandon_save and decision not in {"menu", "game_over"}:
            if decision == "unknown":
                self.ascension_blocker = (
                    "target ascension restart is blocked because the bridge reports an unknown screen; "
                    "use screenshot/UI fallback to restore a known menu state"
                )
                self.record("target_ascension_restart_unknown_state", context=state.get("context", {}))
                return "paused"
            log("active run needs abandonment; returning to main menu before restart")
            self.record("returning_to_menu_for_restart", decision=decision, context=state.get("context", {}))
            if not self.act("return_to_main_menu", state=state):
                self.ascension_blocker = (
                    "target ascension restart is blocked because return_to_main_menu did not change state"
                )
                return "paused"
            return True
        if decision == "menu":
            has_saved_run = self.menu_has_saved_run(state)
            if self.target_ascension > 0 and state.get("can_abandon_game") and has_saved_run:
                log(
                    f"saved run exists while target ascension {self.target_ascension} was requested; "
                    "abandoning before starting target run"
                )
                self.record(
                    "abandon_saved_run_for_target_ascension",
                    requested=self.requested_target_ascension,
                    menu=state.get("menu", {}),
                )
                self.act("abandon_game", state=state)
                return True
            if self.must_abandon_save and state.get("can_abandon_game") and has_saved_run:
                self.act("abandon_game", state=state)
                return True
            if self.must_abandon_save and not has_saved_run:
                self.must_abandon_save = False
            if state.get("can_continue_game") and has_saved_run:
                self.act("continue_game", state=state)
                return True
            if state.get("can_start_new_game"):
                self.act("start_new_game", state=state, character=self.character, ascension=self.target_ascension)
                return True
            if state.get("can_continue_game"):
                self.act("continue_game", state=state)
                return True
            return False
        if decision == "combat_play":
            return self.combat(state)
        if decision == "combat_rewards":
            return self.combat_rewards(state)
        if decision == "card_reward":
            return self.card_reward(state)
        if decision == "map_select":
            return self.map_select(state)
        if decision == "event_choice":
            return self.event_choice(state)
        if decision == "rest_site":
            return self.rest_site(state)
        if decision == "shop":
            return self.shop(state)
        if decision == "treasure":
            return self.treasure(state)
        if decision == "card_select":
            return self.card_select(state)
        if decision == "hand_select":
            return self.hand_select(state)
        if decision == "relic_select":
            return self.relic_select(state)
        if decision == "game_over":
            log(f"game_over screen={state.get('screen_type')} options={state.get('options')}")
            finished = self.finish_code(state)
            if finished == 0 and self.target_ascension_satisfied(state):
                return "done"
            if finished == 0:
                self.record(
                    "lower_ascension_victory",
                    requested=self.requested_target_ascension,
                    actual=state.get("run", {}).get("ascension"),
                    context=state.get("context", {}),
                )
            if state.get("can_return_to_main_menu", False) or state.get("can_continue", False):
                self.act("return_to_main_menu", state=state)
            else:
                log("paused: game_over has no enabled bridge return option; use screenshot/UI fallback")
                self.record(
                    "game_over_bridge_recovery_required",
                    screen=state.get("screen_type"),
                    options=state.get("options"),
                    context=state.get("context", {}),
                )
                return "paused"
            return True
        if decision == "unknown":
            log("unknown bridge state; waiting for room/screen to finish loading")
            time.sleep(max(self.delay, 1.0))
            return True
        if decision == "overlay":
            return False
        return False

    def combat(self, state: Json) -> bool:
        before = state
        if not state.get("is_play_phase", False):
            log("combat is not in play phase; waiting for enemy/animation transition")
            time.sleep(max(self.delay, ACTION_SETTLE_SECONDS))
            self.wait_for_state_change(before)
            return True
        potion_choice = self.choose_emergency_potion(state)
        if potion_choice:
            potion, extra = potion_choice
            payload = {"slot": int(potion.get("slot", 0)), **extra}
            log(f"potion plan: {card_name(potion)} {payload}")
            if not self.act("use_potion", state=state, **payload):
                return False
            after = self.wait_for_state_change(before)
            self.record_combat_result(before, after, "use_potion", payload, {"potion": card_name(potion)})
            return True
        card = self.choose_combat_card(state)
        if not card:
            card = self.choose_end_turn_safety_card(state)
        if not card:
            if not self.act("end_turn", state=state):
                return False
            after = self.wait_for_state_change(before)
            self.record_combat_result(before, after, "end_turn", {}, None)
            return True
        target = target_enemy_for_card(card, state)
        payload: Json = {"card_index": card["index"]}
        if n(card.get("target_type")) in {"anyenemy", "enemy"} and target:
            payload["target"] = enemy_entity_id(target)
        if not self.act("play_card", state=state, **payload):
            return False
        after = self.wait_for_state_change(before)
        self.record_combat_result(before, after, "play_card", payload, self.last_combat_plan)
        return True

    def choose_end_turn_safety_card(self, state: Json) -> Json | None:
        incoming = incoming_damage(state)
        player = state.get("player", {})
        current_block = int(player.get("block") or 0)
        leak_now = max(0, incoming - current_block)
        if leak_now <= 0:
            return None
        energy = int(state.get("energy") or player.get("energy") or 0)
        if energy <= 0:
            return None
        hp = int(player.get("hp") or 0)
        candidates: list[tuple[float, Json, int]] = []
        for card in state.get("hand", []):
            if not can_afford_card(card, energy):
                continue
            if risky_random_exhaust(card, state):
                continue
            life_cost = hp_loss(card) if not end_turn_hand_hp_loss(card) else 0
            if life_cost and hp <= life_cost + leak_now + 10:
                continue
            text = card_text(card)
            prevention = block(card)
            if "weak" in text:
                prevention += max(1, int(incoming * 0.25))
            prevention += strength_loss_prevention(card, state)
            if prevention <= 0:
                continue
            score = prevention * 14 + combat_card_score(card, state)
            if prevention >= leak_now:
                score += 45
            candidates.append((score, card, prevention))
        if not candidates:
            return None
        score, card, prevention = max(candidates, key=lambda item: item[0])
        self.last_combat_plan = {
            "source": "end_turn_safety",
            "score": round(score, 2),
            "sequence": [card_name(card)],
            "card_indexes": [card.get("index")],
            "energy": energy,
            "incoming": incoming,
            "leak": max(0, leak_now - prevention),
            "lethal": False,
            "before": self.combat_summary(state),
        }
        self.record("combat_plan", **self.last_combat_plan)
        log(f"combat safety override before end-turn: {card_name(card)} leak={leak_now} prevention={prevention}")
        return card

    def combat_rewards(self, state: Json) -> bool | str:
        before = state
        reward_key = self.reward_screen_key(state)
        if reward_key not in self.reflected_combat_floors and self.current_combat_actions:
            self.reflected_combat_floors.add(reward_key)
            self.reflect_current_combat(state)
            if not self.auto_continue_after_reflect:
                log("paused: combat reflection written; use --auto-continue-after-reflect to keep playing")
                return "paused"
        if reward_key in self.skipped_card_reward_floors and state.get("can_proceed", False):
            log("card reward already skipped on this floor; proceeding to avoid reward loop")
            self.clear_current_combat()
            if not self.act("proceed", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        items = state.get("items", [])
        player = state.get("player", {})
        open_potion_slots = int(player.get("open_potion_slots") or 0)
        for item in items:
            if not item.get("claimed", False):
                if n(item.get("type")) == "card" and reward_key in self.skipped_card_reward_floors:
                    continue
                idx = int(item.get("index", items.index(item)))
                item_key = reward_item_key(reward_key, item, idx)
                if item_key in self.claimed_reward_items:
                    continue
                if n(item.get("type")) == "potion" and open_potion_slots <= 0:
                    log(f"skipping potion reward {idx}; potion slots are full")
                    self.claimed_reward_items.add(item_key)
                    continue
                if not self.act("claim_reward", state=state, index=idx):
                    return False
                self.claimed_reward_items.add(item_key)
                self.wait_for_state_change(before)
                return True
        if state.get("can_proceed", False):
            self.clear_current_combat()
            if not self.act("proceed", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        return False

    def card_reward(self, state: Json) -> bool | str:
        before = state
        cards = state.get("cards", [])
        if not cards:
            if state.get("can_skip"):
                if not self.act("skip_card_reward", state=state):
                    return False
                self.wait_for_state_change(before)
                return True
            return False
        scored = [(self.card_reward_score(card, state), int(card.get("index", i)), card) for i, card in enumerate(cards)]
        scored.sort(reverse=True, key=lambda row: row[0])
        best_score, best_idx, best = scored[0]
        log("card_reward scores: " + ", ".join(f"{card_name(c)}={s:.1f}" for s, _, c in scored))
        tracker = self.sts_tracker_card_recommendation(state)
        tracker_used = False
        tracker_top_total: float | None = None
        tracker_decision: Json = {"source": "local"}
        if tracker is not None:
            tracker_order = tracker.get("recommendations", [])
            usable_tracker_order = [rec for rec in tracker_order if rec.get("hasData")] or tracker_order
            tracker_best = usable_tracker_order[0] if usable_tracker_order else None
            if tracker_best:
                top_total = float(tracker_best.get("total") or 0.0)
                tracker_top_total = top_total
                local_by_index = {idx: score for score, idx, _ in scored}
                tracker_by_index = {
                    int(rec.get("index")): rec
                    for rec in usable_tracker_order
                    if str(rec.get("index", "")).lstrip("-").isdigit()
                }
                tied = [
                    rec
                    for rec in usable_tracker_order
                    if float(rec.get("total") or 0.0) >= top_total - 0.15
                    and any(int(card.get("index", -1)) == int(rec.get("index", -1)) for card in cards)
                ]
                tracker_pick = max(tied or [tracker_best], key=lambda rec: local_by_index.get(int(rec.get("index", -1)), -9999))
                tracker_idx = tracker_pick.get("index")
                tracker_card = next((card for card in cards if int(card.get("index", -1)) == tracker_idx), None)
                if tracker_card is not None:
                    candidate_idx = int(tracker_idx)
                    candidate = tracker_card
                    candidate_score = local_by_index.get(candidate_idx, best_score)
                    local_best_score, local_best_idx, local_best_card = scored[0]
                    local_best_rec = tracker_by_index.get(local_best_idx)
                    tracker_margin_over_local = (
                        float(tracker_pick.get("total") or 0.0) - float(local_best_rec.get("total") or 0.0)
                        if local_best_rec is not None
                        else 999.0
                    )
                    local_margin_over_tracker = local_best_score - candidate_score
                    close_tracker_override = (
                        local_best_idx != candidate_idx
                        and tracker_margin_over_local <= 0.35
                        and local_margin_over_tracker >= 25
                    )
                    unsupported_synergy_override = (
                        local_best_idx != candidate_idx
                        and unsupported_accuracy(candidate, state)
                        and local_best_score >= 35
                        and float(tracker_pick.get("total") or 0.0) < 6.5
                    )
                    strong_local_override = (
                        local_best_idx != candidate_idx
                        and local_best_score >= 70
                        and local_margin_over_tracker >= 45
                        and float(tracker_pick.get("total") or 0.0) < 6.2
                    )
                    if close_tracker_override or strong_local_override or unsupported_synergy_override:
                        best_idx = local_best_idx
                        best = local_best_card
                        best_score = local_best_score
                        reason = "strong_local_override" if strong_local_override else "close_tracker_override"
                        if unsupported_synergy_override:
                            reason = "unsupported_accuracy_without_shivs"
                        tracker_decision = {
                            "source": "local_context_override",
                            "tracker_index": candidate_idx,
                            "tracker_name": card_name(candidate),
                            "local_index": local_best_idx,
                            "local_name": card_name(local_best_card),
                            "tracker_margin_over_local": round(tracker_margin_over_local, 3),
                            "local_margin_over_tracker": round(local_margin_over_tracker, 1),
                            "reason": reason,
                        }
                    else:
                        best_idx = candidate_idx
                        best = candidate
                        best_score = candidate_score
                        tracker_decision = {
                            "source": "sts_tracker",
                            "tracker_index": candidate_idx,
                            "tracker_name": card_name(candidate),
                            "tie_break_candidates": [rec.get("index") for rec in tied],
                        }
                    tracker_used = True
            log(
                "sts_tracker pro recommendations: "
                + ", ".join(
                    f"{rec.get('index')}:{rec.get('name')}={rec.get('total')} hasData={rec.get('hasData')}"
                    for rec in tracker_order
                )
            )
        ctx = state.get("context", {})
        floor = int(ctx.get("floor") or state.get("run", {}).get("floor") or 1)
        profile = self.profile(state)
        skip_threshold = 34 if floor <= 6 and profile["frontload_count"] < 3 else 45
        if profile["size"] >= 20:
            skip_threshold += 12
        tracker_context_skip = False
        if tracker_used and state.get("can_skip"):
            local_best_score = scored[0][0]
            # STS Tracker scores are centered around 5, so a 4.7-5.1 pro-mode
            # recommendation can still be the correct low-variance pick. Only
            # override tracker into a skip when the deck is already broad enough
            # and the tracker signal is clearly poor.
            marginal_tracker = tracker_top_total is None or tracker_top_total < 4.2
            mature_enough_to_skip = floor >= 8 or profile["size"] >= 16
            tracker_skip_threshold = max(skip_threshold, 50 if mature_enough_to_skip else skip_threshold)
            all_local_options_weak = local_best_score < tracker_skip_threshold
            tracker_pick_locally_weak = best_score < tracker_skip_threshold
            tracker_context_skip = (
                marginal_tracker
                and all_local_options_weak
                and tracker_pick_locally_weak
                and mature_enough_to_skip
            )
            if tracker_context_skip:
                tracker_decision["source"] = "skip_low_confidence_tracker_pick"
                tracker_decision["tracker_top_total"] = round(tracker_top_total or 0.0, 2)
                tracker_decision["skip_threshold"] = tracker_skip_threshold
                tracker_decision["local_best_score"] = round(local_best_score, 1)
        should_skip = bool(state.get("can_skip")) and (
            ((not tracker_used) and best_score < skip_threshold) or tracker_context_skip
        )
        self.record(
            "card_reward_options",
            context=state.get("context", {}),
            scores=[
                {"index": idx, "name": card_name(card), "score": round(score, 1)}
                for score, idx, card in scored
            ],
            sts_tracker=tracker,
            tracker_decision=tracker_decision,
            recommended_action="skip" if should_skip else "pick",
            recommended_index=best_idx,
            auto_pick=self.auto_pick_card_rewards,
        )
        if not self.auto_pick_card_rewards:
            return self.wait_for_human_card_reward(state, scored)
        if should_skip:
            self.skipped_card_reward_floors.add(self.reward_screen_key(state))
            if not self.act("skip_card_reward", state=state):
                return False
        else:
            self.picked_cards.append(best)
            if not self.act("select_card_reward", state=state, card_index=best_idx):
                return False
        self.wait_for_state_change(before)
        return True

    def sts_tracker_card_recommendation(self, state: Json) -> Json | None:
        if not self.sts_tracker_token:
            return None
        player = state.get("player") or {}
        deck = player.get("deck") or []
        cards = state.get("cards") or []
        if not deck or not cards:
            return None
        payload = {
            "character": "CHARACTER.IRONCLAD" if "ironclad" in n(player.get("character")) else f"CHARACTER.{n(player.get('character')).upper()}",
            "deck": [f"CARD.{card.get('id')}" for card in deck if card.get("id")],
            "deckFloors": [int(card.get("floor_added") or 0) for card in deck if card.get("id")],
            "candidates": [f"CARD.{card.get('id')}" for card in cards if card.get("id")],
            "candidateUpgrades": [1 if card.get("is_upgraded") else 0 for card in cards if card.get("id")],
            "floor": int(state.get("context", {}).get("floor") or state.get("run", {}).get("floor") or 0),
            "ascension": int(state.get("context", {}).get("ascension") or state.get("run", {}).get("ascension") or 0),
            "proMode": self.sts_tracker_pro_mode,
        }
        try:
            request = urllib.request.Request(
                "https://ststracker.app/api/companion/recommend",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.sts_tracker_token}",
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            self.record("sts_tracker_recommendation_failed", context=state.get("context", {}), error=str(exc))
            log(f"sts_tracker recommendation failed: {exc}")
            return None
        by_id = {f"CARD.{card.get('id')}": card for card in cards}
        recommendations = []
        for rec in body.get("recommendations", []):
            card = by_id.get(rec.get("cardId"))
            if not card:
                continue
            recommendations.append(
                {
                    "index": int(card.get("index")),
                    "name": card.get("name"),
                    "cardId": rec.get("cardId"),
                    "total": rec.get("total"),
                    "hasData": rec.get("hasData"),
                    "powerScore": rec.get("powerScore"),
                    "synergy": rec.get("synergy"),
                    "countAdjust": rec.get("countAdjust"),
                    "upgrade": rec.get("upgrade"),
                }
            )
        result = {
            "proMode": body.get("proMode"),
            "proPlayerCount": body.get("proPlayerCount"),
            "recommendations": recommendations,
        }
        self.record("sts_tracker_recommendation", context=state.get("context", {}), result=result)
        return result

    def wait_for_human_card_reward(self, state: Json, scored: list[tuple[float, int, Json]]) -> bool:
        reward_key = self.reward_screen_key(state)
        options = [
            {"index": idx, "name": card_name(card), "score": round(score, 1)}
            for score, idx, card in scored
        ]
        log(
            "waiting for human card reward choice: "
            + ", ".join(f"{item['index']}:{item['name']}={item['score']}" for item in options)
            + "; choose in-game or via npm run sts2 -- pick-card-reward <index> / skip-card-reward"
        )
        self.record("waiting_for_human_card_reward", context=state.get("context", {}), options=options)
        polls = 0
        while True:
            time.sleep(max(self.delay, 0.75))
            current = self.state()
            decision = current.get("decision")
            if decision != "card_reward" or self.reward_screen_key(current) != reward_key:
                log(f"human card reward choice detected; continuing at decision={decision}")
                self.record(
                    "human_card_reward_choice_detected",
                    previous_context=state.get("context", {}),
                    next_decision=decision,
                    next_context=current.get("context", {}),
                )
                return True
            polls += 1
            if polls % 12 == 0:
                log("still waiting for human card reward choice")

    def map_select(self, state: Json) -> bool:
        before = state
        choices = state.get("choices", [])
        if not choices:
            log("map has no available next_options; waiting for room transition")
            time.sleep(self.delay)
            return True
        def score(choice: Json) -> float:
            return self.map_node_score(choice, state)
        best_i, best = max(enumerate(choices), key=lambda row: score(row[1]))
        index = int(best.get("index", best_i))
        self.record(
            "route_scores",
            scores=[round(score(c), 1) for c in choices],
            choices=[{"index": c.get("index"), "type": self.map_node_type(c), "leads_to": c.get("leads_to")} for c in choices],
            deck_power=round(self.deck_power_score(state), 1),
            profile=self.profile(state),
        )
        log(f"map choices scored: {[round(score(c), 1) for c in choices]} choosing {index} {best}")
        if not self.act("choose_map_node", state=state, index=index):
            return False
        self.wait_for_state_change(before)
        return True

    def event_choice(self, state: Json) -> bool | str:
        before = state
        options = state.get("options", [])
        enabled = [
            (i, o)
            for i, o in enumerate(options)
            if o.get("enabled", not o.get("is_locked", False)) and not o.get("is_locked", False)
        ]
        if len(enabled) == 1 and enabled[0][1].get("is_proceed"):
            index = int(enabled[0][1].get("index", enabled[0][0]))
            log(f"event {state.get('event_name')} has only proceed option; choosing {index}")
            if not self.act("choose_event_option", state=state, index=index):
                return False
            self.wait_for_state_change(before)
            return True
        tracker = self.sts_tracker_event_recommendation(state)
        if tracker is not None and tracker.get("recommendations"):
            usable = [rec for rec in tracker["recommendations"] if rec.get("hasData")]
            if usable:
                best = max(usable, key=lambda rec: float(rec.get("total") or 0))
                option_index = int(best["index"])
                self.record(
                    "event_choice_sts_tracker",
                    context=state.get("context", {}),
                    event_id=state.get("event_id"),
                    event_name=state.get("event_name"),
                    choice=best,
                    recommendations=tracker.get("recommendations", []),
                )
                log(
                    f"event {state.get('event_name')} choosing {option_index} from STS Tracker: "
                    f"{best.get('name')}={best.get('total')}"
                )
                if not self.act("choose_event_option", state=state, index=option_index):
                    return False
                self.wait_for_state_change(before)
                return True
            log(f"sts_tracker event recommendation had no data for {state.get('event_name')}; agent fallback")
        decision_record = {
            "context": state.get("context", {}),
            "event_id": state.get("event_id"),
            "event_name": state.get("event_name"),
            "in_dialogue": state.get("in_dialogue"),
            "body": state.get("body") or state.get("description"),
            "options": [
                {
                    "index": int(option.get("index", i)),
                    "title": option.get("title"),
                    "description": option.get("description"),
                    "is_locked": option.get("is_locked"),
                    "is_proceed": option.get("is_proceed"),
                    "was_chosen": option.get("was_chosen"),
                    "keywords": option.get("keywords", []),
                    "enabled": option.get("enabled", True),
                }
                for i, option in enumerate(options)
            ],
            "enabled_indexes": [int(option.get("index", i)) for i, option in enabled],
            "player": {
                "hp": state.get("player", {}).get("hp"),
                "max_hp": state.get("player", {}).get("max_hp"),
                "gold": state.get("player", {}).get("gold"),
            },
            "deck_profile": self.profile(state),
            "deck": state.get("player", {}).get("deck", []),
        }
        self.record("agent_event_decision_context", **decision_record)
        if state.get("in_dialogue"):
            log(f"event {state.get('event_name')} dialogue exposed; advancing dialogue")
            if not self.act("advance_dialogue", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        if not options:
            log(f"event {state.get('event_name')} has no exposed options; waiting")
            time.sleep(max(self.delay, 1.0))
            self.wait_for_state_change(before)
            return True
        if not enabled:
            log(f"event {state.get('event_name')} only has disabled options; waiting")
            time.sleep(max(self.delay, 1.0))
            self.wait_for_state_change(before)
            return True
        self.record("agent_event_decision_required", **decision_record)
        log(
            f"paused: agent event decision required for {state.get('event_name')}; "
            "inspect screenshot overlay/guide context because STS Tracker did not provide usable data"
        )
        return "paused"

    def choose_event_fallback_option(self, state: Json, enabled: list[tuple[int, Json]]) -> tuple[Json, str, list[Json]]:
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        hp_ratio = hp / max_hp
        ctx = state.get("context", {}) or state.get("run", {})
        act = int(ctx.get("act") or 1)
        floor = int(ctx.get("floor") or 1)

        def option_score(option: Json) -> float:
            text = n(
                {
                    "title": option.get("title"),
                    "description": option.get("description"),
                    "relic": option.get("relic_name"),
                    "relic_description": option.get("relic_description"),
                    "keywords": option.get("keywords"),
                }
            )
            nums = all_numbers(text)
            score = 0.0
            if option.get("is_proceed"):
                score -= 8
            if "random rare card" in text or ("rare card" in text and "obtain" in text):
                score += 92 if act == 1 and floor <= 3 else 72
            if "upgrade" in text:
                score += 66 if act == 1 and floor <= 3 else 42
            if "transform" in text:
                score += 58
                if "strike" in text:
                    score += 18
                if "defend" in text:
                    score += 10
            if "remove" in text:
                score += 62
                if "strike" in text:
                    score += 15
            if "relic" in text and "upon pickup" not in text:
                score += 72
            if "gold" in text:
                score += min(70, (max(nums) if nums else 0) * 0.35)
            if "potion" in text or "ampoule" in text:
                score += 18
            if "heal" in text or "regain" in text:
                score += 30 if hp_ratio < 0.65 else 10
            if "lose" in text and "max hp" in text:
                loss = max(nums) if nums else 8
                score -= loss * (7.0 if act == 1 else 5.0)
            elif "lose" in text and "hp" in text:
                loss = max(nums) if nums else 8
                score -= loss * (4.0 if hp_ratio < 0.65 else 2.0)
            if "curse" in text or "doubt" in text or "injury" in text:
                score -= 95
            if "arcane scroll" in text:
                score += 14
            if "pomander" in text:
                score += 8
            if "leafy poultice" in text:
                score -= 12
            return score

        scored = [
            {
                "index": int(option.get("index", i)),
                "title": option.get("title"),
                "score": round(option_score(option), 1),
            }
            for i, option in enabled
        ]
        best_i, best = max(enabled, key=lambda row: option_score(row[1]))
        best_score = option_score(best)
        rationale = f"local score={best_score:.1f}; hp={hp}/{max_hp}; act={act} floor={floor}"
        return best, rationale, scored

    def sts_tracker_event_recommendation(self, state: Json) -> Json | None:
        if not self.sts_tracker_token:
            return None
        player = state.get("player") or {}
        deck = player.get("deck") or []
        options = state.get("options") or []
        if not deck or not options:
            return None
        candidates: list[str] = []
        option_by_candidate: dict[str, tuple[int, Json]] = {}
        for i, option in enumerate(options):
            if not option.get("enabled", True):
                continue
            raw_name = option.get("relic_name") or option.get("card_name") or option.get("title")
            prefix = "RELIC" if option.get("relic_name") else "EVENT"
            candidate = api_id(prefix, raw_name)
            candidates.append(candidate)
            option_by_candidate[candidate] = (int(option.get("index", i)), option)
        if len(candidates) < 2:
            return None
        payload = {
            "character": "CHARACTER.IRONCLAD" if "ironclad" in n(player.get("character")) else api_id("CHARACTER", player.get("character")),
            "deck": [api_id("CARD", card.get("id")) for card in deck if card.get("id")],
            "deckFloors": [int(card.get("floor_added") or 0) for card in deck if card.get("id")],
            "candidates": candidates,
            "candidateUpgrades": [0 for _ in candidates],
            "floor": int(state.get("context", {}).get("floor") or state.get("run", {}).get("floor") or 0),
            "ascension": int(state.get("context", {}).get("ascension") or state.get("run", {}).get("ascension") or 0),
            "proMode": self.sts_tracker_pro_mode,
            "eventId": state.get("event_id"),
        }
        try:
            request = urllib.request.Request(
                "https://ststracker.app/api/companion/recommend",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {self.sts_tracker_token}",
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(request, timeout=20) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            self.record("sts_tracker_event_recommendation_failed", context=state.get("context", {}), error=str(exc))
            log(f"sts_tracker event recommendation failed: {exc}")
            return None
        recommendations = []
        for rec in body.get("recommendations", []):
            option_data = option_by_candidate.get(rec.get("cardId"))
            if option_data is None:
                continue
            index, option = option_data
            recommendations.append(
                {
                    "index": index,
                    "name": option.get("title") or option.get("relic_name"),
                    "candidateId": rec.get("cardId"),
                    "total": rec.get("total"),
                    "hasData": rec.get("hasData"),
                    "powerScore": rec.get("powerScore"),
                    "synergy": rec.get("synergy"),
                    "countAdjust": rec.get("countAdjust"),
                    "upgrade": rec.get("upgrade"),
                }
            )
        result = {
            "proMode": body.get("proMode"),
            "proPlayerCount": body.get("proPlayerCount"),
            "recommendations": recommendations,
        }
        self.record("sts_tracker_event_recommendation", context=state.get("context", {}), result=result)
        return result

    def rest_site(self, state: Json) -> bool | str:
        before = state
        options = state.get("options", [])
        if not options and state.get("can_proceed"):
            if not self.act("proceed", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        if not options:
            log("rest site has no options yet; waiting for room transition")
            time.sleep(max(self.delay, 1.0))
            self.wait_for_state_change(before)
            return True
        choice, rationale = self.choose_rest_site_option(state, options)
        self.record(
            "agent_rest_site_decision",
            context=state.get("context", {}),
            chosen_index=int(choice.get("index", 0)),
            chosen_name=choice.get("name") or choice.get("id"),
            rationale=rationale,
            options=[
                {
                    "index": int(option.get("index", i)),
                    "id": option.get("id"),
                    "name": option.get("name"),
                    "description": option.get("description"),
                    "is_enabled": option.get("is_enabled", True),
                }
                for i, option in enumerate(options)
            ],
            player={
                "hp": state.get("player", {}).get("hp"),
                "max_hp": state.get("player", {}).get("max_hp"),
                "gold": state.get("player", {}).get("gold"),
            },
            deck_profile=self.profile(state),
            deck=state.get("player", {}).get("deck", []),
        )
        log(
            "rest-site decision: "
            + f"{int(choice.get('index', 0))}:{choice.get('name') or choice.get('id')} "
            + rationale
        )
        if not self.act("choose_rest_option", state=state, index=int(choice.get("index", 0))):
            return False
        self.wait_for_state_change(before)
        return True

    def choose_rest_site_option(self, state: Json, options: list[Json]) -> tuple[Json, str]:
        enabled = [option for option in options if option.get("is_enabled", True)]
        if not enabled:
            return options[0], "only disabled options are visible; selecting first option to unblock"
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        hp_ratio = hp / max_hp
        ctx = state.get("context", {}) or state.get("run", {})
        act = int(ctx.get("act") or 1)
        floor = int(ctx.get("floor") or 0)
        profile = self.profile(state)

        def option_text(option: Json) -> str:
            return n({k: option.get(k) for k in ("id", "name", "label", "description", "type")})

        rest = next((option for option in enabled if "rest" in option_text(option)), None)
        smith = next((option for option in enabled if "smith" in option_text(option) or "upgrade" in option_text(option)), None)
        if rest is None and len(enabled) >= 2:
            rest = enabled[0]
        if smith is None and len(enabled) >= 2:
            smith = enabled[1]
        pre_boss_rest = floor in {16, 33, 50}
        late_act_one_with_fragile_deck = (
            act == 1
            and floor >= 11
            and hp_ratio <= 0.70
            and (profile["block_per_block_card"] < 7 or profile["scaling_count"] < 2)
        )
        act_two_plus_fragile_deck = (
            act >= 2
            and hp_ratio <= 0.72
            and (
                profile["frontload_count"] < 3
                or profile["block_per_block_card"] < 7
                or profile["starter_count"] >= 8
            )
        )
        must_rest = hp_ratio <= 0.50 or hp <= 35 or (pre_boss_rest and hp_ratio <= 0.80) or late_act_one_with_fragile_deck
        must_rest = must_rest or act_two_plus_fragile_deck
        if must_rest and rest is not None:
            return rest, f"hp={hp}/{max_hp} before danger; preserving survival over one upgrade"
        if smith is not None:
            return smith, f"hp={hp}/{max_hp} is healthy enough to improve deck power"
        if rest is not None:
            return rest, f"smith unavailable; resting at hp={hp}/{max_hp}"
        return enabled[0], "no recognized rest/smith label; selecting first enabled option"

    def shop(self, state: Json) -> bool | str:
        items = state.get("items", [])
        player = state.get("player", {})
        stocked_items = [
            item
            for item in items
            if item.get("is_stocked", not item.get("sold", False))
        ]
        self.record(
            "agent_shop_decision_required",
            context=state.get("context", {}),
            player={
                "hp": player.get("hp"),
                "max_hp": player.get("max_hp"),
                "gold": player.get("gold"),
                "potion_slots": player.get("potion_slots"),
                "open_potion_slots": player.get("open_potion_slots"),
            },
            items=[
                {
                    "index": int(item.get("index", i)),
                    "category": item.get("category"),
                    "cost": item.get("cost") or item.get("price"),
                    "can_afford": item.get("can_afford"),
                    "name": (
                        item.get("card_name")
                        or item.get("relic_name")
                        or item.get("potion_name")
                        or ("Remove a card" if item.get("category") == "card_removal" else None)
                    ),
                    "id": item.get("card_id") or item.get("relic_id") or item.get("potion_id"),
                    "description": item.get("card_description")
                    or item.get("relic_description")
                    or item.get("potion_description"),
                    "on_sale": item.get("on_sale"),
                    "is_stocked": item.get("is_stocked"),
                }
                for i, item in enumerate(stocked_items)
            ],
            deck_profile=self.profile(state),
            deck=player.get("deck", []),
            can_proceed=state.get("can_proceed"),
        )
        log(
            "paused: agent shop decision required; inspect screen win-rate overlay plus bridge prices. items="
            + ", ".join(
                f"{int(item.get('index', i))}:"
                f"{item.get('category')}:"
                f"{item.get('card_name') or item.get('relic_name') or item.get('potion_name') or 'Remove a card'}:"
                f"{item.get('cost') or item.get('price')}"
                for i, item in enumerate(stocked_items)
            )
        )
        return "paused"

    def treasure(self, state: Json) -> bool:
        before = state
        relics = state.get("relics", [])
        for i, relic in enumerate(relics):
            if not relic.get("claimed", False):
                if not self.act("claim_treasure_relic", state=state, index=int(relic.get("index", i))):
                    return False
                self.wait_for_state_change(before)
                return True
        if state.get("can_proceed"):
            if not self.act("proceed", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        if not relics:
            log("empty treasure state without proceed; waiting for chest/room transition")
            time.sleep(max(self.delay, 1.0))
            self.wait_for_state_change(before)
            return True
        return False

    def card_select(self, state: Json) -> bool:
        before = state
        cards = state.get("cards", [])
        ctx = state.get("context", {}) or state.get("run", {})
        memory_key = (
            state.get("decision"),
            ctx.get("act"),
            ctx.get("floor"),
            ctx.get("ascension"),
            state.get("screen_type"),
            state.get("prompt"),
            tuple((c.get("index"), c.get("id") or c.get("card_id"), card_name(c)) for c in cards),
        )
        remembered = self.card_selection_memory.setdefault(memory_key, set())
        for card in selected_cards(state):
            if card.get("index") is not None:
                remembered.add(int(card["index"]))
        if not cards:
            if state.get("can_confirm"):
                if not self.act("confirm_selection", state=state):
                    return False
                self.wait_for_state_change(before)
                return True
            if state.get("can_skip"):
                if not self.act("cancel_selection", state=state):
                    return False
                self.wait_for_state_change(before)
                return True
            return False
        prompt = n(state.get("prompt"))
        selected = selected_cards(state)
        required = target_selection_count(state)
        if state.get("preview_showing") and state.get("can_confirm"):
            if not self.act("confirm_selection", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        if len(selected) >= required and state.get("can_confirm"):
            if not self.act("confirm_selection", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        if len(remembered) >= required:
            if state.get("can_confirm"):
                log(f"card_select confirming remembered selection {sorted(remembered)}")
                if not self.act("confirm_selection", state=state):
                    return False
                self.wait_for_state_change(before)
                return True
            log(f"card_select selected {sorted(remembered)} but bridge state has not advanced; waiting for transition")
            time.sleep(max(self.delay, ACTION_SETTLE_SECONDS))
            self.wait_for_state_change(before)
            return True
        remove_mode = any(word in prompt for word in ("remove", "transform", "exhaust", "discard"))
        upgrade_mode = "upgrade" in prompt or n(state.get("screen_type")) == "upgrade_select"
        add_mode = "add to your deck" in prompt or "to add" in prompt
        recall_mode = "discard pile" in prompt and ("hand" in prompt or "return" in prompt or "put" in prompt)
        def badness(card: Json) -> float:
            name = card_base_name(card)
            value = 0.0
            if any(word in name for word in BAD_CARD_WORDS):
                value += 100
            if name == "strike":
                value += 45
            if name == "defend":
                value += 25
            value -= self.card_reward_score(card, state) * 0.1
            return value
        selected_indexes = {int(c.get("index")) for c in selected if c.get("index") is not None} | remembered
        candidates = [card for card in cards if int(card.get("index", -1)) not in selected_indexes]
        if not candidates:
            return False
        if recall_mode:
            incoming = incoming_damage(state)
            current_block = int(state.get("player", {}).get("block") or 0)

            def recall_score(card: Json) -> float:
                score = combat_card_score(card, state)
                if incoming > current_block:
                    score += block(card) * 16 + strength_loss_prevention(card, state) * 9
                target_for_card = target_enemy_for_card(card, state)
                if target_for_card and damage(card) >= enemy_hp(target_for_card):
                    score += 120
                if has_draw(card):
                    score += 18
                return score

            idx = int(max(candidates, key=recall_score).get("index", 0))
        elif add_mode or upgrade_mode:
            idx = int(max(candidates, key=lambda card: self.card_reward_score(card, state)).get("index", 0))
        else:
            idx = int((max if remove_mode else min)(candidates, key=badness).get("index", 0))
        remembered.add(idx)
        if not self.act("select_card", state=state, index=idx):
            return False
        self.wait_for_state_change(before)
        return True

    def hand_select(self, state: Json) -> bool:
        before = state
        cards = state.get("cards", [])
        prompt = n(state.get("prompt"))
        if state.get("can_confirm") and (state.get("selected_cards") or "confirm" in prompt):
            if not self.act("combat_confirm_selection", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        if not cards:
            return False
        rich_hand = state.get("player", {}).get("hand", []) or state.get("hand", [])
        rich_by_index = {
            int(card.get("index")): card
            for card in rich_hand
            if str(card.get("index", "")).lstrip("-").isdigit()
        }

        def enriched_select_card(card: Json) -> Json:
            idx_raw = card.get("index")
            match = rich_by_index.get(int(idx_raw)) if str(idx_raw).lstrip("-").isdigit() else None
            if not match:
                return card
            merged = dict(match)
            merged.update(card)
            return merged

        cards = [enriched_select_card(card) for card in cards]
        plan = self.last_combat_plan or {}
        planned_indexes = {
            int(idx)
            for idx in plan.get("card_indexes", [])
            if str(idx).lstrip("-").isdigit()
        }
        planned_names = [card_base_name_text(name) for name in (plan.get("sequence") or [])]
        for row in reversed(self.current_combat_actions):
            row_plan = row.get("plan") or {}
            if (row_plan.get("sequence") or []) != (plan.get("sequence") or []):
                break
            if row.get("action") != "play_card":
                continue
            played_idx = row.get("payload", {}).get("card_index")
            before_hand = (row.get("before") or {}).get("hand", [])
            played = next((card_base_name(card) for card in before_hand if card.get("index") == played_idx), None)
            if played and played in planned_names:
                planned_names.remove(played)
        planned_name_counts = collections.Counter(planned_names)
        scoring_state = plan.get("before") or state
        incoming = int(plan.get("incoming") or incoming_damage(scoring_state) or incoming_damage(state))
        current_block = int(
            scoring_state.get("block")
            or scoring_state.get("player", {}).get("block")
            or state.get("player", {}).get("block")
            or 0
        )
        need_block = max(0, incoming - current_block)
        energy = int(state.get("energy") or state.get("player", {}).get("energy") or plan.get("energy") or 0)
        plan_lethal = bool(plan.get("lethal"))
        current_target = target_enemy(state)
        draw_count = int(state.get("player", {}).get("draw_pile_count") or state.get("draw_pile_count") or 0)

        def currently_unplayable(card: Json) -> bool:
            text = card_text(card)
            reason = n(card.get("unplayable_reason"))
            energy_only_reasons = {"energycosttoohigh", "notenoughenergy", "notenoughenergyavailable"}
            if reason and reason not in energy_only_reasons:
                return True
            if card.get("can_play") is False and reason and reason not in energy_only_reasons:
                return True
            if "unplayable" in text:
                return True
            if "can only be played if there are no cards in your draw pile" in text and draw_count > 0:
                return True
            return False

        def retain_score(card: Json) -> float:
            name = card_base_name(card)
            text = card_text(card)
            score = combat_card_score(card, scoring_state)
            if any(word in name for word in BAD_CARD_WORDS) or currently_unplayable(card):
                score -= 500
            if need_block > 0:
                score += block(card) * 10
                if "weak" in text:
                    score += 28
            if "draw" in text:
                score += 24
            if "sly" in text:
                score += 18
                if name == "tactician":
                    score += 26
            if name in {"burst", "acrobatics", "expertise", "ultimate defend"}:
                score += 20
            return score

        def discard_score(card: Json) -> float:
            idx = int(card.get("index", -1))
            name = card_base_name(card)
            text = card_text(card)
            score = 0.0
            planned_by_name = planned_name_counts.get(name, 0) > 0
            unplayable_now = currently_unplayable(card)
            if idx not in planned_indexes and not planned_by_name:
                score += 60
            if planned_by_name:
                score -= 140
            if any(word in name for word in BAD_CARD_WORDS):
                score += 200
            if end_turn_hand_hp_loss(card):
                score += 220
            if unplayable_now:
                score += 240
                if name == "grand finale" and draw_count <= 1:
                    score -= 140
            if "sly" in text:
                score += 140
                if name == "tactician":
                    score += 160
                score += block(card) * (18 if need_block > 0 else 10)
                score += damage(card) * 8
            if name == "strike":
                score += 45
            if name == "defend":
                score += 18
            if need_block > 0:
                score -= block(card) * 12
                if "weak" in text:
                    score -= 28
                if can_afford_card(card, energy) and (block(card) > 0 or "weak" in text):
                    score -= 20
            if damage(card) > 0:
                if current_target and damage(card) >= enemy_hp(current_target):
                    score -= 280 if plan_lethal else 80
                elif plan_lethal and planned_by_name:
                    score -= 120
                elif need_block > 0:
                    score += 10
            if "draw" in text and idx in planned_indexes:
                score -= 25
            if "exhaust" in text and idx not in planned_indexes:
                score += 8
            if not unplayable_now:
                score -= max(0, combat_card_score(card, scoring_state)) * 0.15
            return score

        retain_mode = "retain" in prompt
        chooser = retain_score if retain_mode else discard_score
        idx = int(max(cards, key=chooser).get("index", 0))
        self.record(
            "hand_select_choice",
            prompt=prompt,
            selected_index=idx,
            mode="retain" if retain_mode else "discard",
            planned_indexes=sorted(planned_indexes),
            planned_names=sorted(planned_name_counts.elements()),
            cards=[
                {
                    "index": card.get("index"),
                    "name": card_name(card),
                    "discard_score": round(discard_score(card), 2),
                    "retain_score": round(retain_score(card), 2),
                    "block": block(card),
                    "damage": damage(card),
                    "text": card_text(card),
                }
                for card in cards
            ],
            incoming=incoming,
            block=current_block,
        )
        if not self.act("combat_select_card", state=state, card_index=idx):
            return False
        self.wait_for_state_change(before)
        return True

    def relic_select(self, state: Json) -> bool:
        before = state
        relics = state.get("relics", [])
        if not relics:
            if state.get("can_skip"):
                if not self.act("skip_relic_selection", state=state):
                    return False
                self.wait_for_state_change(before)
                return True
            return False
        def score(relic: Json) -> float:
            text = n(relic)
            value = 0.0
            for word, delta in (
                ("energy", 60),
                ("draw", 40),
                ("strength", 35),
                ("heal", 30),
                ("potion", 18),
                ("curse", -35),
                ("injury", -35),
                ("cannot", -10),
            ):
                if word in text:
                    value += delta
            return value
        idx, relic = max(enumerate(relics), key=lambda row: score(row[1]))
        if not self.act("select_relic", state=state, index=int(relic.get("index", idx))):
            return False
        self.wait_for_state_change(before)
        return True


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-steps", type=int, default=300)
    parser.add_argument("--delay", type=float, default=0.35)
    parser.add_argument("--character", default="IRONCLAD")
    parser.add_argument("--target-ascension", type=int, default=0)
    parser.add_argument("--auto-continue-after-reflect", action="store_true")
    parser.add_argument("--auto-pick-card-rewards", action="store_true")
    parser.add_argument("--no-sts-tracker-pro-mode", dest="sts_tracker_pro_mode", action="store_false")
    parser.set_defaults(sts_tracker_pro_mode=True)
    args = parser.parse_args()
    try:
        return Pilot(
            max_steps=args.max_steps,
            delay=args.delay,
            character=args.character,
            target_ascension=args.target_ascension,
            auto_continue_after_reflect=args.auto_continue_after_reflect,
            auto_pick_card_rewards=args.auto_pick_card_rewards,
            sts_tracker_pro_mode=args.sts_tracker_pro_mode,
        ).run()
    except ApiError as exc:
        log(f"bridge error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
