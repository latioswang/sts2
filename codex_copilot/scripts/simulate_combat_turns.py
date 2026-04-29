#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


Json = dict[str, Any]
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import combat_simulator


def load_autopilot_module():
    path = ROOT / "scripts" / "autopilot.py"
    spec = importlib.util.spec_from_file_location("autopilot_policy", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


AUTO = load_autopilot_module()


@dataclass
class EnemySim:
    id: str
    name: str
    hp: int
    block: int = 0
    vulnerable: bool = False
    weak: bool = False

    @property
    def alive(self) -> bool:
        return self.hp > 0


@dataclass
class TurnSim:
    hp: int
    max_hp: int
    block: int
    energy: int
    incoming: int
    enemies: list[EnemySim]
    strength: int = 0
    cards_played: list[str] = field(default_factory=list)
    damage_done: int = 0
    block_gained: int = 0
    utility: float = 0.0

    def clone(self) -> "TurnSim":
        return TurnSim(
            hp=self.hp,
            max_hp=self.max_hp,
            block=self.block,
            energy=self.energy,
            incoming=self.incoming,
            enemies=[EnemySim(**enemy.__dict__) for enemy in self.enemies],
            strength=self.strength,
            cards_played=list(self.cards_played),
            damage_done=self.damage_done,
            block_gained=self.block_gained,
            utility=self.utility,
        )

    @property
    def live_enemies(self) -> list[EnemySim]:
        return [enemy for enemy in self.enemies if enemy.alive]


def load_rows(paths: list[Path]) -> list[Json]:
    rows: list[Json] = []
    for path in paths:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    row = json.loads(line)
                    row["_path"] = str(path)
                    rows.append(row)
    return rows


def card_text(card: Json) -> str:
    return str(card.get("text") or card.get("description") or "").lower()


def card_name(card: Json) -> str:
    return str(card.get("name") or "").lower()


def card_cost(card: Json) -> int:
    try:
        cost = int(card.get("cost"))
    except (TypeError, ValueError):
        return 0
    return max(0, cost)


def numbers(text: str) -> list[int]:
    return [int(match) for match in re.findall(r"-?\d+", text)]


def first_number(text: str, default: int = 0) -> int:
    nums = numbers(text)
    return nums[0] if nums else default


def is_aoe(card: Json) -> bool:
    text = card_text(card)
    return " all " in f" {text} " or "all enemies" in text or "aoe" in text


def damage(card: Json) -> int:
    try:
        return int(card.get("damage") or 0)
    except (TypeError, ValueError):
        return 0


def block(card: Json) -> int:
    try:
        return int(card.get("block") or 0)
    except (TypeError, ValueError):
        return 0


def has_damage(card: Json) -> bool:
    return damage(card) > 0 or "deal" in card_text(card)


def target_enemy(sim: TurnSim) -> EnemySim | None:
    live = sim.live_enemies
    if not live:
        return None
    return min(live, key=lambda enemy: enemy.hp + enemy.block)


def apply_damage(enemy: EnemySim, raw_damage: int) -> int:
    effective = max(0, raw_damage)
    blocked = min(enemy.block, effective)
    enemy.block -= blocked
    effective -= blocked
    enemy.hp = max(0, enemy.hp - effective)
    return effective


def apply_card(sim: TurnSim, card: Json) -> TurnSim | None:
    cost = card_cost(card)
    if cost > sim.energy:
        return None
    nxt = sim.clone()
    text = card_text(card)
    name = card_name(card)
    nxt.energy -= cost
    nxt.cards_played.append(str(card.get("name") or "?"))

    gained_block = block(card)
    if gained_block:
        nxt.block += gained_block
        nxt.block_gained += gained_block

    base_damage = damage(card)
    if base_damage <= 0 and "deal" in text:
        base_damage = first_number(text)
    if base_damage > 0:
        if is_aoe(card):
            targets = nxt.live_enemies
        else:
            target = target_enemy(nxt)
            targets = [target] if target else []
        for enemy in targets:
            if enemy is None:
                continue
            dmg = base_damage + nxt.strength
            if enemy.vulnerable:
                dmg = int(dmg * 1.5)
            nxt.damage_done += apply_damage(enemy, dmg)

    if "vulnerable" in text:
        for enemy in (nxt.live_enemies if is_aoe(card) else [target_enemy(nxt)]):
            if enemy is not None:
                enemy.vulnerable = True
    if "weak" in text:
        for enemy in (nxt.live_enemies if is_aoe(card) else [target_enemy(nxt)]):
            if enemy is not None:
                enemy.weak = True
        nxt.incoming = int(nxt.incoming * 0.75)
    if "strength" in text and ("gain" in text or name in {"inflame", "demon form"}):
        nxt.strength += max(numbers(text) or [0])

    if "draw" in text:
        nxt.utility += 8 + min(10, first_number(text, 1) * 3)
    if "exhaust" in text and "random" not in text:
        nxt.utility += 5
    if "retain" in text:
        nxt.utility += 3
    return nxt


def score_state(sim: TurnSim) -> float:
    live_hp = sum(enemy.hp + enemy.block for enemy in sim.live_enemies)
    lethal = not sim.live_enemies
    leak = 0 if lethal else max(0, sim.incoming - sim.block)
    hp_ratio = sim.hp / max(1, sim.max_hp)
    leak_penalty = 24.0 if hp_ratio < 0.45 else 14.0 if hp_ratio < 0.70 else 9.0
    overblock = max(0, sim.block - sim.incoming - 8)
    return (
        (1000 if lethal else 0)
        + sim.damage_done * 4.0
        - live_hp * 1.6
        + min(sim.block, sim.incoming) * 5.0
        + sim.block_gained * 1.2
        + sim.utility
        - leak * leak_penalty
        - overblock * 0.8
        + sim.energy * 1.0
    )


def initial_sim(summary: Json) -> TurnSim:
    return TurnSim(
        hp=int(summary.get("hp") or 0),
        max_hp=max(1, int(summary.get("max_hp") or 1)),
        block=int(summary.get("block") or 0),
        energy=int(summary.get("energy") or 0),
        incoming=int(summary.get("incoming") or 0),
        enemies=[
            EnemySim(
                id=str(enemy.get("id") or enemy.get("entity_id") or enemy.get("name") or idx),
                name=str(enemy.get("name") or "?"),
                hp=int(enemy.get("hp") or 0),
                block=int(enemy.get("block") or 0),
            )
            for idx, enemy in enumerate(summary.get("enemies", []))
        ],
    )


def simulate_best_sequence(summary: Json, max_cards: int = 5, candidate_limit: int = 8) -> Json:
    state = {
        "decision": "combat_play",
        "energy": summary.get("energy"),
        "player": {"hp": summary.get("hp"), "max_hp": summary.get("max_hp"), "block": summary.get("block")},
        "hand": summary.get("hand", []),
        "enemies": [
            {"entity_id": e.get("id"), "name": e.get("name"), "hp": e.get("hp"), "block": e.get("block"), "intents": e.get("intents", [])}
            for e in summary.get("enemies", [])
        ],
    }
    playable = [
        card
        for card in summary.get("hand", [])
        if card.get("can_play") and card_cost(card) <= int(summary.get("energy") or 0)
    ]
    if not playable:
        sim = initial_sim(summary)
        return {"sequence": [], "score": round(score_state(sim), 2), "leak": max(0, sim.incoming - sim.block)}

    candidates = sorted(playable, key=lambda card: AUTO.combat_card_score(card, state), reverse=True)[:candidate_limit]
    best: tuple[float, TurnSim] | None = None
    for length in range(1, min(max_cards, len(candidates)) + 1):
        for sequence in itertools.permutations(candidates, length):
            sim = initial_sim(summary)
            valid = True
            for card in sequence:
                sim_next = apply_card(sim, card)
                if sim_next is None:
                    valid = False
                    break
                sim = sim_next
                if not sim.live_enemies:
                    break
            if not valid:
                continue
            scored = score_state(sim)
            if best is None or scored > best[0]:
                best = (scored, sim)
    if best is None:
        sim = initial_sim(summary)
        return {"sequence": [], "score": round(score_state(sim), 2), "leak": max(0, sim.incoming - sim.block)}
    score, sim = best
    return {
        "sequence": sim.cards_played,
        "score": round(score, 2),
        "damage_done": sim.damage_done,
        "block": sim.block,
        "leak": 0 if not sim.live_enemies else max(0, sim.incoming - sim.block),
        "lethal": not sim.live_enemies,
        "remaining_energy": sim.energy,
    }


def actual_sequence_for_state(rows: list[Json], start_idx: int) -> list[str]:
    sequence: list[str] = []
    first = rows[start_idx]
    first_floor = (first.get("before") or {}).get("floor")
    for row in rows[start_idx:]:
        if row.get("event") != "combat_action_result":
            continue
        before = row.get("before") or {}
        if before.get("floor") != first_floor:
            break
        if row.get("action") != "play_card":
            if row.get("action") == "end_turn":
                break
            continue
        plan_seq = (row.get("plan") or {}).get("sequence") or []
        if plan_seq:
            sequence.append(plan_seq[0])
            continue
        idx = row.get("payload", {}).get("card_index")
        card = next((c for c in before.get("hand", []) if c.get("index") == idx), None)
        sequence.append(str((card or {}).get("name") or idx))
    return sequence


def main() -> int:
    parser = argparse.ArgumentParser(description="Approximate one-turn simulator for logged combat bridge states.")
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--latest", type=int, default=3)
    parser.add_argument("--max-states", type=int, default=80)
    parser.add_argument("--candidate-limit", type=int, default=8)
    args = parser.parse_args()

    paths = args.paths
    if not paths:
        paths = sorted((ROOT / "logs").glob("autopilot-*.jsonl"), key=lambda p: p.stat().st_mtime)[-args.latest:]
    rows = load_rows(paths)
    reports: list[Json] = []
    for idx, row in enumerate(rows):
        if row.get("event") != "combat_action_result" or row.get("action") != "play_card":
            continue
        before = row.get("before") or {}
        state_for_score = {
            "decision": "combat_play",
            "energy": before.get("energy"),
            "player": {"hp": before.get("hp"), "max_hp": before.get("max_hp"), "block": before.get("block")},
            "hand": before.get("hand", []),
            "enemies": [
                {
                    "entity_id": enemy.get("id"),
                    "name": enemy.get("name"),
                    "hp": enemy.get("hp"),
                    "block": enemy.get("block"),
                    "intents": enemy.get("intents", []),
                }
                for enemy in before.get("enemies", [])
            ],
        }
        result = combat_simulator.simulate_best_sequence(
            before,
            card_score=lambda card: AUTO.combat_card_score(card, state_for_score),
            candidate_limit=args.candidate_limit,
        )
        actual = actual_sequence_for_state(rows, idx)
        reports.append(
            {
                "path": row.get("_path"),
                "act": before.get("act"),
                "floor": before.get("floor"),
                "hp": before.get("hp"),
                "incoming": before.get("incoming"),
                "enemies": [enemy.get("name") for enemy in before.get("enemies", [])],
                "actual_prefix": actual[:5],
                "sim_best": result,
                "first_action_match": bool(actual) and bool(result["sequence"]) and actual[0].lower() == result["sequence"][0].lower(),
                "sequence_prefix_match": [name.lower() for name in actual[: len(result["sequence"])]] == [name.lower() for name in result["sequence"]],
            }
        )
        if len(reports) >= args.max_states:
            break
    first_matches = sum(1 for row in reports if row["first_action_match"])
    sequence_matches = sum(1 for row in reports if row["sequence_prefix_match"])
    missed_lethals = [
        row
        for row in reports
        if row["sim_best"].get("lethal") and not row["sequence_prefix_match"]
    ][:25]
    print(
        json.dumps(
            {
                "assumptions": [
                    "one player turn only",
                    "uses observed hand/enemy/energy/block/incoming from bridge logs",
                    "models direct damage, block, vulnerable, weak, simple strength, and AoE",
                    "does not model draw-generated follow-up cards, relic triggers, enemy next turns, or long-term deck/resource changes",
                ],
                "states": len(reports),
                "first_action_match_rate": round(first_matches / max(1, len(reports)), 3),
                "sequence_prefix_match_rate": round(sequence_matches / max(1, len(reports)), 3),
                "missed_lethal_candidates": missed_lethals,
                "samples": reports[:50],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
