#!/usr/bin/env python3
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor" / "cli-anything-sts2"))

from cli_anything.slay_the_spire_ii.core.state_adapter import normalize_state
from cli_anything.slay_the_spire_ii.utils.sts2_backend import ApiError, Sts2RawClient


Json = dict[str, Any]
BRIDGE_FAILURE_LIMIT = 3
SAME_ACTION_LIMIT = 1
TRANSITION_SETTLE_SECONDS = 2.5
ACTION_SETTLE_SECONDS = 0.8
ROOM_TRANSITION_ACTIONS = {
    "choose_map_node",
    "choose_event_option",
    "choose_rest_option",
    "claim_reward",
    "select_card_reward",
    "skip_card_reward",
    "proceed",
    "claim_treasure_relic",
    "select_relic",
}
COMBAT_SUPPORT_ACTIONS = {"use_potion"}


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
    "colossus": 66,
    "cruelty": 72,
    "pyre": 78,
    "reaper": 82,
    "immolate": 80,
    "fiend fire": 78,
    "feel no pain": 70,
    "power through": 64,
    "metallicize": 60,
}

BAD_CARD_WORDS = ("injury", "wound", "burn", "dazed", "void", "slimed", "curse")
STARTER_CARD_NAMES = {"strike", "defend", "bash"}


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


def damage(card: Json) -> int:
    text = card_text(card)
    if "damage" not in text:
        return 0
    nums = all_numbers(text)
    base = nums[0] if nums else 0
    if "twice" in text:
        base *= 2
    if "3 times" in text:
        base *= 3
    if "4 times" in text:
        base *= 4
    if "all enemies" in text:
        base = int(base * 1.35)
    return base


def block(card: Json) -> int:
    text = card_text(card)
    if "block" not in text:
        return 0
    nums = all_numbers(text)
    return nums[0] if nums else 0


def enemy_hp(enemy: Json) -> int:
    return int(enemy.get("hp") or 0) + int(enemy.get("block") or 0)


def live_enemies(state: Json) -> list[Json]:
    return [e for e in state.get("enemies", []) if int(e.get("hp") or 0) > 0]


def card_name(card: Json) -> str:
    return n(card.get("name") or card.get("card_name") or card.get("potion_name") or card.get("relic_name"))


def card_text(card: Json) -> str:
    return n(
        card.get("description")
        or card.get("card_description")
        or card.get("potion_description")
        or card.get("relic_description")
    )


def card_type(card: Json) -> str:
    return n(card.get("type") or card.get("card_type") or card.get("category"))


def incoming_damage(state: Json) -> int:
    total = 0
    for enemy in live_enemies(state):
        for intent in enemy.get("intents", []):
            text = " ".join(str(intent.get(k) or "") for k in ("label", "title", "description", "type"))
            lower = text.lower()
            if "attack" not in lower and not re.search(r"\b\d+\b", lower):
                continue
            nums = all_numbers(text)
            total += max(nums) if nums else 0
    return total


def target_enemy(state: Json) -> Json | None:
    enemies = live_enemies(state)
    if not enemies:
        return None
    attacking = [
        e
        for e in enemies
        if any("attack" in n(i.get("type")) or "attack" in n(i.get("title")) for i in e.get("intents", []))
    ]
    pool = attacking or enemies
    return min(pool, key=enemy_hp)


def should_play(card: Json, state: Json) -> bool:
    if not card.get("can_play", False):
        return False
    name = card_name(card)
    text = card_text(card)
    ctype = card_type(card)
    if any(word == name for word in BAD_CARD_WORDS):
        return False
    if ctype == "power":
        return incoming_damage(state) < int(state.get("player", {}).get("hp") or 0) or "block" in text
    if damage(card) > 0:
        return True
    need_block = max(0, incoming_damage(state) - int(state.get("player", {}).get("block") or 0))
    if block(card) > 0 and (need_block > 0 or not any(damage(c) for c in state.get("hand", []) if c.get("can_play"))):
        return True
    return any(word in text for word in ("draw", "strength", "weak", "vulnerable", "exhaust", "upgrade"))


def card_names(cards: list[Json]) -> list[str]:
    return [card_name(card) for card in cards]


def is_bad_card(card: Json) -> bool:
    name = card_name(card)
    ctype = card_type(card)
    return any(word == name for word in BAD_CARD_WORDS) or ctype in {"status", "curse"}


def is_starter(card: Json) -> bool:
    return card_name(card).replace("+", "") in STARTER_CARD_NAMES


def has_aoe(card: Json) -> bool:
    text = card_text(card)
    return "all enemies" in text or n(card.get("target_type")) == "allenemies"


def is_scaling(card: Json) -> bool:
    text = card_text(card)
    ctype = card_type(card)
    name = card_name(card)
    return (
        ctype == "power"
        or "strength" in text
        or "at the start of your turn" in text
        or name in {"demon form", "inflame", "pyre", "brimstone", "cruelty", "feel no pain", "dark embrace"}
    )


def is_frontload_attack(card: Json) -> bool:
    return card_type(card) == "attack" and damage(card) >= 9 and card_cost(card) <= 2


def deck_cards_from_state(state: Json) -> list[Json]:
    player = state.get("player", {})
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
    draw_cards = [card for card in cards if "draw" in card_text(card)]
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


def attack_intensity(state: Json) -> int:
    return sum(enemy_hp(enemy) for enemy in live_enemies(state))


def combat_card_score(card: Json, state: Json) -> float:
    name = card_name(card)
    text = card_text(card)
    ctype = card_type(card)
    score = GOOD_CARDS.get(name, 0)
    dmg = damage(card)
    blk = block(card)
    target = target_enemy(state)
    if target and dmg >= enemy_hp(target):
        score += 100
    score += dmg * 4
    score += blk * (2.2 if incoming_damage(state) else 0.4)
    if ctype == "power":
        score += 35
    if "vulnerable" in text:
        score += 24
    if "weak" in text:
        score += 26
    if "strength" in text:
        score += 24
    if "draw" in text:
        score += 18
    if "exhaust" in text and "random" not in text:
        score += 10
    score -= card_cost(card) * 2
    return score


def reward_card_score(card: Json, state: Json | None = None) -> float:
    name = card_name(card)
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
        score += 16
    for word, value in (
        ("draw", 18),
        ("vulnerable", 16),
        ("weak", 18),
        ("strength", 18),
        ("exhaust", 12),
        ("heal", 14),
        ("retain", 8),
    ):
        if word in text:
            score += value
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
    if ctype == "power":
        score += 28
    for word, value in (
        ("vulnerable", 22),
        ("weak", 24),
        ("strength", 24),
        ("draw", 16),
        ("exhaust", 10),
        ("heal", 14),
        ("energy", 10),
    ):
        if word in text:
            score += value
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
    def __init__(self, *, max_steps: int, delay: float, character: str, target_ascension: int):
        self.client = Sts2RawClient(timeout=15.0)
        self.max_steps = max_steps
        self.delay = delay
        self.character = character
        self.target_ascension = target_ascension
        self.requested_target_ascension = target_ascension
        self.must_abandon_save = False
        self.bridge_failures = 0
        self.last_action_key: tuple[Any, ...] | None = None
        self.same_action_count = 0
        self.card_selection_memory: dict[tuple[Any, ...], set[int]] = {}
        self.known_deck: list[Json] = []
        self.picked_cards: list[Json] = []
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.action_log_path = ROOT / "logs" / f"autopilot-{stamp}.jsonl"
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

    def update_deck_memory(self, state: Json) -> None:
        cards = deck_cards_from_state(state)
        if cards:
            self.known_deck = cards

    def profile(self, state: Json | None = None) -> Json:
        if state is not None:
            self.update_deck_memory(state)
        return deck_profile(self.known_deck + self.picked_cards)

    def card_reward_score(self, card: Json, state: Json) -> float:
        score = reward_card_score(card, state)
        profile = self.profile(state)
        ctx = state.get("context", {})
        act = int(ctx.get("act") or state.get("run", {}).get("act") or 1)
        floor = int(ctx.get("floor") or state.get("run", {}).get("floor") or 1)
        hp = int(state.get("player", {}).get("hp") or 0)
        max_hp = max(1, int(state.get("player", {}).get("max_hp") or 1))
        hp_ratio = hp / max_hp
        name = card_name(card)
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
            if profile["block_count"] < max(4, profile["size"] // 4):
                score += 18
        if "draw" in text:
            score += 24 if profile["draw_count"] == 0 else 10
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
        if profile["size"] >= 22 and score < 70:
            score -= 18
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

    def map_node_score(self, node: Json, state: Json, *, lookahead: bool = False) -> float:
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        max_hp = max(1, int(player.get("max_hp") or 1))
        hp_ratio = hp / max_hp
        gold = int(player.get("gold") or 0)
        profile = self.profile(state)
        power = self.deck_power_score(state)
        node_type = self.map_node_type(node)
        value = 0.0

        if node_type == "elite":
            if hp_ratio < 0.50:
                value -= 140
            elif hp_ratio < 0.70:
                value -= 70
            else:
                value += 34
            value += clamp((power - 70) * 0.35, -30, 35)
            if profile["frontload_count"] < 3:
                value -= 24
        elif node_type == "rest":
            value += 90 if hp_ratio < 0.50 else 44 if hp_ratio < 0.70 else 12
        elif node_type == "shop":
            value += 36 if gold >= 150 else 24 if gold >= 90 else 8
            if profile["starter_count"] >= 6 and gold >= 75:
                value += 14
        elif node_type == "monster":
            value += 18 if hp_ratio >= 0.60 else -18
            if profile["frontload_count"] < 3:
                value += 10
        elif node_type == "treasure":
            value += 20
        elif node_type == "event":
            value += 14 if hp_ratio > 0.50 else 8
        elif node_type == "boss":
            value += 4

        if lookahead:
            value *= 0.45
        for lead in node.get("leads_to", []) or []:
            lead_type = self.map_node_type(lead)
            value += self.map_node_score(lead, state, lookahead=True)
            if node_type == "elite" and lead_type == "rest":
                value += 24
            if node_type == "elite" and lead_type in {"shop", "treasure"}:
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
                e.get("entity_id"),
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
            decision = state.get("decision")
            ctx = state.get("context", {})
            hp = state.get("player", {}).get("hp")
            max_hp = state.get("player", {}).get("max_hp")
            log(f"step {step}: {decision} act={ctx.get('act')} floor={ctx.get('floor')} hp={hp}/{max_hp}")
            self.record("state", step=step, decision=decision, context=ctx, hp=hp, max_hp=max_hp)
            if repeated_sig_count >= 3:
                log("blocked: bridge state did not change after 3 retries; use screenshot/UI fallback")
                self.record("blocked_stale_state", decision=decision, context=ctx, hp=hp, max_hp=max_hp)
                print(state)
                return 5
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
            if not handled:
                log(f"blocked: no safe handler for decision={decision}")
                print(state)
                return 2
        log(f"blocked: reached max steps {self.max_steps}")
        return 3

    def is_wrong_active_ascension(self, state: Json) -> bool:
        if self.target_ascension <= 0 or state.get("decision") == "menu":
            return False
        current_ascension = state.get("run", {}).get("ascension")
        if int(current_ascension or 0) == 0 and self.target_ascension > 0:
            ctx = state.get("context", {})
            log(
                f"requested ascension {self.requested_target_ascension}, but the profile/game "
                "forced ascension 0; continuing at ascension 0 to unlock higher levels"
            )
            self.record(
                "ascension_fallback",
                requested=self.requested_target_ascension,
                actual=current_ascension,
                context=ctx,
            )
            self.target_ascension = 0
            self.must_abandon_save = False
            return False
        return current_ascension is not None and int(current_ascension) != self.target_ascension

    def finish_code(self, state: Json) -> int:
        text = n(state)
        if any(word in text for word in ("victory", "win", "won", "complete", "cleared")):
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
        energy = int(state.get("energy") or 0)
        playable = [
            c for c in state.get("hand", []) if c.get("can_play") and card_cost(c) <= energy and should_play(c, state)
        ]
        if not playable:
            return None
        best_score = float("-inf")
        best_sequence: tuple[Json, ...] = ()
        capped = sorted(playable, key=lambda c: combat_card_score(c, state), reverse=True)[:7]
        for length in range(1, min(5, len(capped)) + 1):
            for sequence in itertools.permutations(capped, length):
                if sum(card_cost(card) for card in sequence) > energy:
                    continue
                score = self.combat_sequence_score(sequence, state)
                if score > best_score:
                    best_score = score
                    best_sequence = sequence
        if not best_sequence:
            return max(playable, key=lambda c: combat_card_score(c, state))
        current_block = int(state.get("player", {}).get("block") or 0)
        if best_score < 5 and incoming_damage(state) <= current_block:
            return None
        self.record(
            "combat_plan",
            score=round(best_score, 2),
            sequence=[card_name(card) for card in best_sequence],
            energy=energy,
            incoming=incoming_damage(state),
        )
        log("combat plan: " + " -> ".join(card_name(card) for card in best_sequence) + f" score={best_score:.1f}")
        return best_sequence[0]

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
        utility = 0.0
        spent = 0
        temporary_strength = 0
        vulnerable = any("vulnerable" in n(status) for status in (target or {}).get("status", []))
        for card in sequence:
            text = card_text(card)
            dmg = damage(card)
            if dmg > 0:
                dmg += temporary_strength
                if vulnerable:
                    dmg = int(dmg * 1.5)
            total_damage += dmg
            total_block += block(card)
            utility += utility_score(card)
            spent += card_cost(card)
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
        lethal_bonus = 90 if target and total_damage >= target_hp else 0
        all_enemies_lethal = (
            bool(live_enemies(state))
            and any(has_aoe(card) for card in sequence)
            and total_damage >= sum(enemy_hp(enemy) for enemy in live_enemies(state))
        )
        if all_enemies_lethal:
            lethal_bonus += 120
        overblock_penalty = max(0, total_block - incoming - 8) * (0.8 if incoming else 1.5)
        block_weight = 6.0 if hp_ratio < 0.35 else 4.0
        leak_penalty = 18.0 if hp_ratio < 0.35 else 8.0
        return (
            total_damage * 3.4
            + mitigated * block_weight
            + utility
            + lethal_bonus
            + spent * 1.2
            - unblocked * leak_penalty
            - overblock_penalty
        )

    def choose_emergency_potion(self, state: Json) -> tuple[Json, Json] | None:
        incoming = incoming_damage(state)
        player = state.get("player", {})
        hp = int(player.get("hp") or 0)
        block_now = int(player.get("block") or 0)
        room_type = n(state.get("room_type"))
        serious_fight = room_type in {"boss", "elite"} or hp <= 30
        target = target_enemy(state)
        playable = [card for card in state.get("hand", []) if card.get("can_play")]
        for potion in player.get("potions", []):
            if not potion.get("can_use_in_combat", True):
                continue
            text = card_text(potion)
            name = card_name(potion)
            if serious_fight and "buffer" in text and incoming > 0:
                return potion, {}
            if serious_fight and ("extra time" in text or "duplicator" in name):
                if any(damage(card) >= 9 or utility_score(card) >= 22 for card in playable):
                    return potion, {}
            if serious_fight and ("weak" in text or "vulnerable" in text):
                payload: Json = {}
                if n(potion.get("target_type")) in {"anyenemy", "enemy"} and target:
                    payload["target"] = target["entity_id"]
                return potion, payload
        leak = max(0, incoming - block_now)
        if leak <= 0:
            return None
        hand_block = sum(block(card) for card in state.get("hand", []) if card.get("can_play"))
        hp_ratio = hp / max(1, int(player.get("max_hp") or 1))
        if leak + max(0, leak - hand_block) < hp and hp_ratio >= 0.30:
            return None
        for potion in player.get("potions", []):
            text = card_text(potion)
            if not potion.get("can_use_in_combat", True):
                continue
            if "gain 12 block" in text or ("block" in text and first_number(text) >= 10):
                return potion, {}
            if "buffer" in text and leak >= hp:
                return potion, {}
        if target:
            for potion in player.get("potions", []):
                text = card_text(potion)
                if "weak" in text and potion.get("can_use_in_combat", True):
                    return potion, {"target": target["entity_id"]}
        return None

    def step(self, state: Json) -> bool | str:
        decision = state.get("decision")
        if self.must_abandon_save and decision not in {"menu", "game_over"}:
            log("blocked: active run needs abandonment; relaunch to recover instead of using return_to_main_menu")
            self.record("blocked_active_abandon", decision=decision, context=state.get("context", {}))
            return False
        if decision == "menu":
            if self.must_abandon_save and state.get("can_abandon_game"):
                self.act("abandon_game", state=state)
                return True
            if self.must_abandon_save and not state.get("can_continue_game"):
                self.must_abandon_save = False
            if state.get("can_continue_game"):
                self.act("continue_game", state=state)
                return True
            if state.get("can_start_new_game"):
                self.act("start_new_game", state=state, character=self.character, ascension=self.target_ascension)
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
            if self.finish_code(state) == 0 and not self.is_wrong_active_ascension(state):
                return "done"
            if state.get("can_return_to_main_menu", True):
                self.act("return_to_main_menu", state=state)
            else:
                log("game_over cannot return to menu yet; waiting")
                time.sleep(max(self.delay, 1.0))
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
            self.wait_for_state_change(before)
            return True
        card = self.choose_combat_card(state)
        if not card:
            if not self.act("end_turn", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        target = target_enemy(state)
        payload: Json = {"card_index": card["index"]}
        if n(card.get("target_type")) in {"anyenemy", "enemy"} and target:
            payload["target"] = target["entity_id"]
        if not self.act("play_card", state=state, **payload):
            return False
        self.wait_for_state_change(before)
        return True

    def combat_rewards(self, state: Json) -> bool:
        before = state
        items = state.get("items", [])
        for item in items:
            if not item.get("claimed", False):
                idx = int(item.get("index", items.index(item)))
                if not self.act("claim_reward", state=state, index=idx):
                    return False
                self.wait_for_state_change(before)
                return True
        if state.get("can_proceed", False):
            if not self.act("proceed", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        return False

    def card_reward(self, state: Json) -> bool:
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
        if state.get("can_skip") and best_score < 28:
            if not self.act("skip_card_reward", state=state):
                return False
        else:
            self.picked_cards.append(best)
            if not self.act("select_card_reward", state=state, card_index=best_idx):
                return False
        self.wait_for_state_change(before)
        return True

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

    def event_choice(self, state: Json) -> bool:
        before = state
        if state.get("in_dialogue"):
            if not self.act("advance_dialogue", state=state):
                return False
            self.wait_for_state_change(before)
            return True
        options = state.get("options", [])
        if not options:
            log(f"event {state.get('event_name')} has no options yet; waiting")
            time.sleep(max(self.delay, 1.0))
            self.wait_for_state_change(before)
            return True
        enabled = [(i, o) for i, o in enumerate(options) if o.get("enabled", True)]
        if not enabled:
            return False
        def score(option: Json) -> float:
            text = n(option)
            value = 0.0
            for word, delta in (
                ("leave", -5),
                ("ignore", -4),
                ("fight", -20 if self.low_hp(state) else 8),
                ("heal", 18),
                ("remove", 24),
                ("upgrade", 20),
                ("relic", 26),
                ("gold", 12),
                ("card", 8),
                ("lose", -24 if self.low_hp(state) else -10),
                ("damage", -28 if self.low_hp(state) else -12),
                ("curse", -30),
                ("injury", -30),
                ("max hp", 14),
            ):
                if word in text:
                    value += delta
            return value
        best_i, best = max(enabled, key=lambda row: score(row[1]))
        log(f"event {state.get('event_name')} choosing {best_i}: {best}")
        if not self.act("choose_event_option", state=state, index=best_i):
            return False
        self.wait_for_state_change(before)
        return True

    def rest_site(self, state: Json) -> bool:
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
        hp = int(state.get("player", {}).get("hp") or 0)
        max_hp = max(1, int(state.get("player", {}).get("max_hp") or 1))
        def score(option: Json) -> float:
            text = n(option)
            if "rest" in text or "heal" in text:
                return 70 if hp / max_hp < 0.70 else 5
            if "smith" in text or "upgrade" in text:
                return 30 if hp / max_hp >= 0.70 else 10
            return 0
        best_i, best = max(enumerate(options), key=lambda row: score(row[1]))
        log(f"rest choosing {best_i}: {best}")
        if not self.act("choose_rest_option", state=state, index=best_i):
            return False
        self.wait_for_state_change(before)
        return True

    def shop(self, state: Json) -> bool:
        before = state
        gold = int(state.get("player", {}).get("gold") or 0)
        items = [
            i
            for i in state.get("items", [])
            if i.get("is_stocked", not i.get("sold", False))
            and i.get("can_afford", int(i.get("price") or i.get("cost") or 0) <= gold)
        ]
        if items:
            def score(item: Json) -> float:
                text = n(item)
                cat = n(item.get("category"))
                value = 0.0
                if cat == "card_removal":
                    value += 60
                if cat == "relic":
                    value += 45
                if cat == "card":
                    value += self.card_reward_score(item.get("card", item), state)
                if cat == "potion":
                    if self.low_hp(state, 0.65) or n(state.get("room_type")) in {"elite", "boss"}:
                        value += 34
                    else:
                        value += 18
                value -= int(item.get("price") or 0) * 0.08
                if "injury" in text or "curse" in text:
                    value += 20
                return value
            best = max(items, key=score)
            if score(best) > 20:
                idx = int(best.get("index", state.get("items", []).index(best)))
                log(f"shop buying {idx}: {best}")
                if not self.act("shop_purchase", state=state, index=idx):
                    return False
                self.wait_for_state_change(before)
                return True
        # The merchant state can report can_proceed=false while inventory is open.
        # The bridge's proceed action closes inventory first, then leaves on a later call.
        if not self.act("proceed", state=state):
            return False
        self.wait_for_state_change(before)
        return True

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
        memory_key = self.state_sig(state)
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
            log(f"card_select selected {sorted(remembered)} but bridge state has not advanced; waiting for transition")
            time.sleep(max(self.delay, ACTION_SETTLE_SECONDS))
            self.wait_for_state_change(before)
            return True
        remove_mode = any(word in prompt for word in ("remove", "transform", "exhaust", "discard"))
        upgrade_mode = "upgrade" in prompt or n(state.get("screen_type")) == "upgrade_select"
        add_mode = "add to your deck" in prompt or "to add" in prompt
        def badness(card: Json) -> float:
            name = card_name(card)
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
        if add_mode or upgrade_mode:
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
        idx = int(max(cards, key=lambda c: 100 if any(w in n(c.get("name")) for w in BAD_CARD_WORDS) else -combat_card_score(c, state)).get("index", 0))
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
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-steps", type=int, default=300)
    parser.add_argument("--delay", type=float, default=0.35)
    parser.add_argument("--character", default="IRONCLAD")
    parser.add_argument("--target-ascension", type=int, default=0)
    args = parser.parse_args()
    try:
        return Pilot(
            max_steps=args.max_steps,
            delay=args.delay,
            character=args.character,
            target_ascension=args.target_ascension,
        ).run()
    except ApiError as exc:
        log(f"bridge error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
