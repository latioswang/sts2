#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from typing import Any


Json = dict[str, Any]
ROOT = Path(__file__).resolve().parents[1]


def load_autopilot_module():
    path = ROOT / "scripts" / "autopilot.py"
    spec = importlib.util.spec_from_file_location("autopilot_policy", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def state_from_summary(summary: Json) -> Json:
    return {
        "decision": "combat_play",
        "room_type": summary.get("room_type"),
        "context": {"act": summary.get("act"), "floor": summary.get("floor")},
        "round": summary.get("round"),
        "turn": summary.get("turn"),
        "is_play_phase": summary.get("is_play_phase"),
        "energy": summary.get("energy"),
        "hand": [
            {
                "index": card.get("index"),
                "name": card.get("name"),
                "description": card.get("text"),
                "cost": card.get("cost"),
                "type": card.get("type") or card.get("card_type"),
                "damage": card.get("damage"),
                "block": card.get("block"),
                "end_turn_hp_loss": card.get("end_turn_hp_loss"),
                "can_play": card.get("can_play"),
                "target_type": "AnyEnemy" if card.get("damage", 0) else "Self",
            }
            for card in summary.get("hand", [])
        ],
        "enemies": [
            {
                "entity_id": enemy.get("id"),
                "name": enemy.get("name"),
                "hp": enemy.get("hp"),
                "block": enemy.get("block") or 0,
                "intents": enemy.get("intents", []),
            }
            for enemy in summary.get("enemies", [])
        ],
        "player": {
            "hp": summary.get("hp"),
            "max_hp": summary.get("max_hp"),
            "block": summary.get("block"),
            "energy": summary.get("energy"),
            "hand": summary.get("hand", []),
            "potions": summary.get("potions", []),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--latest", type=int, default=3)
    args = parser.parse_args()

    paths = args.paths
    if not paths:
        paths = sorted((ROOT / "logs").glob("autopilot-*.jsonl"), key=lambda p: p.stat().st_mtime)[-args.latest:]
    module = load_autopilot_module()
    rows = load_rows(paths)
    comparisons: list[Json] = []
    for row in rows:
        if row.get("event") != "combat_action_result" or row.get("action") != "play_card":
            continue
        before = row.get("before") or {}
        state = state_from_summary(before)
        playable = [card for card in state.get("hand", []) if card.get("can_play")]
        if not playable:
            continue
        scored = sorted(
            ((module.combat_card_score(card, state), card) for card in playable),
            key=lambda item: item[0],
            reverse=True,
        )
        current_best = scored[0][1]
        actual_idx = row.get("payload", {}).get("card_index")
        actual_card = next((card for card in playable if card.get("index") == actual_idx), None)
        comparisons.append(
            {
                "path": row.get("_path"),
                "act": before.get("act"),
                "floor": before.get("floor"),
                "enemy": [enemy.get("name") for enemy in before.get("enemies", [])],
                "actual": actual_card.get("name") if actual_card else None,
                "actual_index": actual_idx,
                "current_best": current_best.get("name"),
                "current_best_index": current_best.get("index"),
                "match": actual_idx == current_best.get("index"),
                "incoming": before.get("incoming"),
                "hp": before.get("hp"),
            }
        )
    matches = sum(1 for row in comparisons if row["match"])
    report = {
        "states": len(comparisons),
        "policy_match_rate": round(matches / max(1, len(comparisons)), 3),
        "mismatches": [row for row in comparisons if not row["match"]][:50],
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
