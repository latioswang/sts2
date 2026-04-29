#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import autopilot
import combat_simulator
from analyze_autopilot_logs import aggregate, summarize_file


Json = dict[str, Any]
ROOT = Path(__file__).resolve().parents[1]
autopilot.log = lambda message: None


def discover_log_paths() -> list[Path]:
    return sorted((ROOT / "logs").glob("autopilot-*.jsonl"), key=lambda path: path.name)


def load_rows(paths: list[Path]) -> list[Json]:
    rows: list[Json] = []
    for path in paths:
        with path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                row["_path"] = str(path)
                row["_line"] = line_no
                rows.append(row)
    return rows


def state_from_summary(summary: Json) -> Json:
    return {
        "decision": "combat_play",
        "context": {
            "act": summary.get("act"),
            "floor": summary.get("floor"),
        },
        "room_type": summary.get("room_type"),
        "round": summary.get("round"),
        "turn": summary.get("turn"),
        "is_play_phase": bool(summary.get("is_play_phase", True)),
        "energy": summary.get("energy"),
        "skill_limited": summary.get("skill_limited"),
        "future_block_ceiling": summary.get("future_block_ceiling"),
        "player": {
            "hp": summary.get("hp"),
            "max_hp": summary.get("max_hp"),
            "block": summary.get("block"),
            "energy": summary.get("energy"),
            "status": summary.get("player_status", []),
            "potions": summary.get("potions", []),
            "draw_pile": summary.get("draw_pile", []),
            "discard_pile": summary.get("discard_pile", []),
            "exhaust_pile": summary.get("exhaust_pile", []),
        },
        "player_status": summary.get("player_status", []),
        "hand": [
            {
                "index": card.get("index"),
                "name": card.get("name"),
                "cost": card.get("cost"),
                "type": card.get("type") or card.get("card_type"),
                "description": card.get("text"),
                "damage": card.get("damage"),
                "block": card.get("block"),
                "end_turn_hp_loss": card.get("end_turn_hp_loss"),
                "can_play": card.get("can_play", True),
                "target_type": card.get("target_type") or ("enemy" if card.get("damage") else None),
            }
            for card in summary.get("hand", [])
        ],
        "enemies": summary.get("enemies", []),
    }


def state_key(summary: Json) -> tuple[Any, ...]:
    enemies = tuple((enemy.get("id"), enemy.get("hp"), enemy.get("block")) for enemy in summary.get("enemies", []))
    hand = tuple((card.get("index"), card.get("name"), card.get("cost"), card.get("text")) for card in summary.get("hand", []))
    return (
        summary.get("act"),
        summary.get("floor"),
        summary.get("round"),
        summary.get("hp"),
        summary.get("block"),
        summary.get("energy"),
        summary.get("incoming"),
        enemies,
        hand,
    )


def extract_combat_states(rows: list[Json]) -> list[Json]:
    states: dict[tuple[Any, ...], Json] = {}
    for row in rows:
        if row.get("event") == "combat_plan":
            before = row.get("before")
        elif row.get("event") == "combat_action_result":
            before = row.get("before")
        else:
            continue
        if not isinstance(before, dict) or not before.get("is_play_phase"):
            continue
        if not before.get("hand") or not before.get("enemies"):
            continue
        states.setdefault(state_key(before), before)
    return list(states.values())


def synthetic_combat_states() -> list[Json]:
    return [
        {
            "_synthetic": "waterfall_giant_unsafe_death_explosion",
            "act": 1,
            "floor": 17,
            "room_type": "boss",
            "round": 10,
            "turn": "player",
            "is_play_phase": True,
            "hp": 13,
            "max_hp": 70,
            "block": 0,
            "energy": 2,
            "incoming": 0,
            "future_block_ceiling": 20,
            "player_status": [],
            "draw_pile": [
                {"name": "Defend", "text": "Gain 5 Block."},
                {"name": "Backflip", "text": "Gain 5 Block. Draw 2 cards."},
            ],
            "discard_pile": [
                {"name": "Survivor", "text": "Gain 8 Block. Discard 1 card."},
                {"name": "Untouchable", "text": "Sly. Gain 6 Block."},
            ],
            "exhaust_pile": [],
            "hand": [
                {
                    "index": 0,
                    "name": "Strike",
                    "type": "attack",
                    "cost": "1",
                    "can_play": True,
                    "damage": 6,
                    "block": 0,
                    "text": "Deal 6 damage.",
                },
                {
                    "index": 1,
                    "name": "Backflip",
                    "type": "skill",
                    "cost": "1",
                    "can_play": True,
                    "damage": 0,
                    "block": 5,
                    "text": "Gain 5 Block. Draw 2 cards.",
                },
            ],
            "enemies": [
                {
                    "id": "WATERFALL_GIANT_0",
                    "name": "Waterfall Giant",
                    "hp": 6,
                    "block": 0,
                    "incoming": 0,
                    "attack_hits": 0,
                    "death_explosion": 45,
                    "status": [{"name": "Steam Eruption", "amount": 45}],
                    "intents": [{"type": "Heal", "title": "Heal", "description": "This enemy intends to Heal."}],
                }
            ],
            "potions": [],
        }
    ]


def make_policy_probe() -> autopilot.Pilot:
    pilot = autopilot.Pilot.__new__(autopilot.Pilot)
    pilot.last_combat_plan = None
    pilot.record = lambda *args, **kwargs: None  # type: ignore[method-assign]
    return pilot


def projected_policy(summary: Json) -> Json:
    state = state_from_summary(summary)
    pilot = make_policy_probe()
    potion = autopilot.Pilot.choose_emergency_potion(pilot, state)
    if potion:
        potion_card, payload = potion
        return {
            "kind": "potion",
            "name": autopilot.card_name(potion_card),
            "payload": payload,
            "leak": max(0, int(summary.get("incoming") or 0) - int(summary.get("block") or 0)),
            "score": None,
            "lethal": False,
        }
    card = autopilot.Pilot.choose_combat_card(pilot, state)
    plan = pilot.last_combat_plan or {}
    if card is None:
        return {
            "kind": "end_turn",
            "name": None,
            "leak": max(0, int(summary.get("incoming") or 0) - int(summary.get("block") or 0)),
            "score": 0,
            "lethal": False,
        }
    if "leak" not in plan:
        sim = combat_simulator.simulate_best_sequence(
            autopilot.Pilot.combat_summary(pilot, state),
            card_score=lambda c: autopilot.combat_card_score(c, state),
            card_filter=lambda c: autopilot.should_play(c, state),
            candidate_limit=8,
        )
        plan = {**plan, **sim}
    return {
        "kind": "card",
        "name": autopilot.card_name(card),
        "index": card.get("index"),
        "leak": int(plan.get("leak") or 0),
        "score": float(plan.get("score") or 0),
        "lethal": bool(plan.get("lethal")),
        "sequence": plan.get("sequence") or [],
    }


def evaluate_state(summary: Json) -> Json:
    hp = int(summary.get("hp") or 0)
    max_hp = max(1, int(summary.get("max_hp") or 1))
    incoming = int(summary.get("incoming") or 0)
    block = int(summary.get("block") or 0)
    room_type = str(summary.get("room_type") or "").lower()
    potions = summary.get("potions") or []
    policy = projected_policy(summary)
    leak = int(policy.get("leak") or 0)
    potion_planned = policy.get("kind") == "potion"
    baseline = combat_simulator.initial_sim(summary)
    baseline_score = float(combat_simulator.score_state(baseline))
    policy_score = policy.get("score")
    score_delta = None if policy_score is None else float(policy_score) - baseline_score
    policy["baseline_score"] = round(baseline_score, 2)
    policy["score_delta"] = None if score_delta is None else round(score_delta, 2)
    serious = room_type in {"boss", "elite"} or hp / max_hp <= 0.35
    critical = serious or incoming >= max(10, int(max_hp * 0.18)) or hp <= 15
    penalties: list[str] = []
    score = 100.0
    if leak >= hp and not policy.get("lethal") and not potion_planned:
        score -= 70
        penalties.append("projected_death")
    elif leak >= max(8, int(hp * 0.40)) and not policy.get("lethal") and not potion_planned:
        score -= 28
        penalties.append("large_leak")
    if potion_planned and leak >= hp and not policy.get("lethal"):
        score -= 8
        penalties.append("potion_needed_to_survive")
    if critical and potions and not potion_planned and leak > 0:
        score -= 18
        penalties.append("held_potion_under_pressure")
    if score_delta is not None and score_delta < -1.0 and incoming > block and not policy.get("lethal"):
        score -= 12
        penalties.append("negative_pressure_plan")
    if hp / max_hp <= 0.25 and leak > 0 and not policy.get("lethal") and not potion_planned:
        score -= 15
        penalties.append("low_hp_leak")
    return {
        "score": max(0.0, round(score, 2)),
        "critical": critical,
        "penalties": penalties,
        "policy": policy,
        "summary": {
            "act": summary.get("act"),
            "floor": summary.get("floor"),
            "round": summary.get("round"),
            "room_type": room_type,
            "hp": hp,
            "max_hp": max_hp,
            "incoming": incoming,
            "block": block,
            "potions": [p.get("name") for p in potions],
        },
    }


def strategy_score(run_aggregate: Json, combat_scores: list[Json]) -> Json:
    if combat_scores:
        avg_combat = statistics.mean(row["score"] for row in combat_scores)
        critical = [row for row in combat_scores if row["critical"]]
        critical_avg = statistics.mean(row["score"] for row in critical) if critical else avg_combat
    else:
        avg_combat = 0.0
        critical_avg = 0.0
    act2 = float(run_aggregate.get("act2_reach_rate") or 0)
    act3 = float(run_aggregate.get("act3_reach_rate") or 0)
    victory = float(run_aggregate.get("victory_signal_rate") or 0)
    bridge_penalty = min(
        20.0,
        2.0 * int(run_aggregate.get("total_bridge_failures") or 0)
        + 1.5 * int(run_aggregate.get("total_stale_blocks") or 0)
        + 1.5 * int(run_aggregate.get("total_repeat_blocks") or 0),
    )
    progress_component = 100.0 * (0.25 * act2 + 0.35 * act3 + 0.40 * victory)
    score = 0.55 * critical_avg + 0.25 * avg_combat + 0.20 * progress_component - bridge_penalty
    return {
        "strategy_score": round(max(0.0, min(100.0, score)), 2),
        "combat_policy_score": round(avg_combat, 2),
        "critical_combat_score": round(critical_avg, 2),
        "progress_component": round(progress_component, 2),
        "bridge_penalty": round(bridge_penalty, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--latest", type=int, default=0)
    parser.add_argument("--fail-under", type=float, default=0.0)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--top", type=int, default=12)
    parser.add_argument("--max-states", type=int, default=0)
    parser.add_argument("--synthetic-only", action="store_true")
    parser.add_argument("--require-logs", action="store_true")
    args = parser.parse_args()

    paths = args.paths
    if args.synthetic_only:
        paths = []
    elif args.latest:
        paths = discover_log_paths()[-args.latest:]
    if not paths and not args.synthetic_only:
        paths = discover_log_paths()
    if args.require_logs and not paths:
        print("error: no real autopilot logs found", file=sys.stderr)
        return 2
    if args.require_logs and args.latest and len(paths) < args.latest:
        print(f"error: expected at least {args.latest} real autopilot logs, found {len(paths)}", file=sys.stderr)
        return 2

    summaries = [summarize_file(path) for path in paths]
    rows = load_rows(paths)
    combat_states = extract_combat_states(rows)
    if args.require_logs and args.max_states > 0 and len(combat_states) < args.max_states:
        print(f"error: expected at least {args.max_states} real combat states, found {len(combat_states)}", file=sys.stderr)
        return 2
    if args.max_states > 0:
        combat_states = combat_states[-args.max_states :]
    if args.require_logs and not combat_states:
        print("error: real autopilot logs did not contain combat states", file=sys.stderr)
        return 2
    if not combat_states:
        combat_states = synthetic_combat_states()
    evaluations = [evaluate_state(summary) for summary in combat_states]
    agg = aggregate(summaries)
    score = strategy_score(agg, evaluations)
    penalty_counts = Counter(penalty for row in evaluations for penalty in row["penalties"])
    worst = sorted(evaluations, key=lambda row: row["score"])[: args.top]
    report = {
        "score": score,
        "sample": {
            "logs": len(paths),
            "combat_states": len(combat_states),
            "critical_states": sum(1 for row in evaluations if row["critical"]),
        },
        "penalties": dict(penalty_counts),
        "run_aggregate": agg,
        "worst_cases": worst,
    }
    text = json.dumps(report, indent=2)
    print(text)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text + "\n", encoding="utf-8")
    return 1 if score["strategy_score"] < args.fail_under else 0


if __name__ == "__main__":
    raise SystemExit(main())
