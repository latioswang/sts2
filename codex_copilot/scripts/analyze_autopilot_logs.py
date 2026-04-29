#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


Json = dict[str, Any]
ROOT = Path(__file__).resolve().parents[1]


def load_rows(paths: list[Path]) -> list[Json]:
    rows: list[Json] = []
    for path in paths:
        with path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    rows.append({"event": "parse_error", "path": str(path), "line": line_no, "error": str(exc)})
                    continue
                row["_path"] = str(path)
                rows.append(row)
    return rows


def event_rows(rows: list[Json], event: str) -> list[Json]:
    return [row for row in rows if row.get("event") == event]


def max_progress(states: list[Json]) -> tuple[int, int]:
    best = (0, 0)
    for row in states:
        ctx = row.get("context") or {}
        act = int(ctx.get("act") or 0)
        floor = int(ctx.get("floor") or 0)
        best = max(best, (act, floor))
    return best


def summarize_file(path: Path) -> Json:
    rows = load_rows([path])
    states = event_rows(rows, "state")
    actions = event_rows(rows, "action")
    combat_results = event_rows(rows, "combat_action_result")
    reflections = event_rows(rows, "combat_reflection")
    route_scores = event_rows(rows, "route_scores")
    bridge_failures = event_rows(rows, "bridge_action_failed")
    stale = event_rows(rows, "blocked_stale_state")
    repeated = event_rows(rows, "blocked_repeated_action")
    progress = max_progress(states)
    decisions = Counter(row.get("decision") for row in states)
    action_counts = Counter(row.get("action") for row in actions)
    hp_lost = 0
    hp_gain = 0
    state_hp_lost = 0
    state_hp_gain = 0
    last_hp: int | None = None
    for row in states:
        hp = row.get("hp")
        if not isinstance(hp, int):
            continue
        if last_hp is not None:
            delta = hp - last_hp
            if delta < 0:
                state_hp_lost += -delta
            elif delta > 0:
                state_hp_gain += delta
        last_hp = hp
    negative_plans = 0
    end_turn_with_energy = 0
    potion_uses = 0
    for row in combat_results:
        delta = int(row.get("hp_delta") or 0)
        if delta < 0:
            hp_lost += -delta
        else:
            hp_gain += delta
        plan = row.get("plan") or {}
        if isinstance(plan, dict) and float(plan.get("score") or 0) < 0:
            negative_plans += 1
        if row.get("action") == "end_turn":
            before = row.get("before") or {}
            if int(before.get("energy") or 0) > 0:
                end_turn_with_energy += 1
        if row.get("action") == "use_potion":
            potion_uses += 1
    quality_counts = Counter(row.get("quality") for row in reflections)
    issues = Counter(issue for row in reflections for issue in row.get("issues", []))
    game_over = any(row.get("decision") == "game_over" for row in states)
    victory = any("victory" in json.dumps(row).lower() or "won" in json.dumps(row).lower() for row in states)
    return {
        "path": str(path),
        "rows": len(rows),
        "max_act": progress[0],
        "max_floor": progress[1],
        "game_over": game_over,
        "victory_signal": victory,
        "states": len(states),
        "decisions": dict(decisions),
        "actions": dict(action_counts),
        "combats_logged": len(reflections),
        "combat_actions": len(combat_results),
        "hp_lost_observed": hp_lost,
        "hp_gain_observed": hp_gain,
        "state_hp_lost": state_hp_lost,
        "state_hp_gain": state_hp_gain,
        "negative_plans": negative_plans,
        "end_turn_with_energy": end_turn_with_energy,
        "potion_uses": potion_uses,
        "quality": dict(quality_counts),
        "top_issues": issues.most_common(5),
        "route_decisions": len(route_scores),
        "bridge_failures": len(bridge_failures),
        "stale_blocks": len(stale),
        "repeat_blocks": len(repeated),
    }


def aggregate(summaries: list[Json]) -> Json:
    if not summaries:
        return {}
    n = len(summaries)
    max_floors = [s["max_floor"] for s in summaries]
    max_acts = [s["max_act"] for s in summaries]
    issue_counts: Counter[str] = Counter()
    for summary in summaries:
        issue_counts.update(dict(summary["top_issues"]))
    return {
        "runs": n,
        "avg_max_floor": round(sum(max_floors) / n, 2),
        "best_progress": max((s["max_act"], s["max_floor"]) for s in summaries),
        "act2_reach_rate": round(sum(1 for s in summaries if s["max_act"] >= 2) / n, 3),
        "act3_reach_rate": round(sum(1 for s in summaries if s["max_act"] >= 3) / n, 3),
        "game_over_rate": round(sum(1 for s in summaries if s["game_over"]) / n, 3),
        "victory_signal_rate": round(sum(1 for s in summaries if s["victory_signal"]) / n, 3),
        "total_hp_lost_observed": sum(s["hp_lost_observed"] for s in summaries),
        "total_state_hp_lost": sum(s["state_hp_lost"] for s in summaries),
        "total_state_hp_gain": sum(s["state_hp_gain"] for s in summaries),
        "total_negative_plans": sum(s["negative_plans"] for s in summaries),
        "total_end_turn_with_energy": sum(s["end_turn_with_energy"] for s in summaries),
        "total_potion_uses": sum(s["potion_uses"] for s in summaries),
        "total_bridge_failures": sum(s["bridge_failures"] for s in summaries),
        "total_stale_blocks": sum(s["stale_blocks"] for s in summaries),
        "total_repeat_blocks": sum(s["repeat_blocks"] for s in summaries),
        "top_issues": issue_counts.most_common(10),
    }


def game_plan_recommendations(agg: Json) -> list[str]:
    recs: list[str] = []
    if not agg:
        return ["No logs found."]
    if agg["total_repeat_blocks"] or agg["total_stale_blocks"]:
        recs.append("Control reliability is still a blocker: fix repeat/stale state loops before judging strategy.")
    if agg["total_negative_plans"] > 0:
        recs.append("Combat policy is playing negative-score plans; add a fallback to potion/lethal race/end-turn rather than low-impact plays.")
    if agg["total_end_turn_with_energy"] > 0:
        recs.append("Combat sequencing is leaving energy unused; improve search for cost-changing/draw cards and low-value playable cards.")
    if agg["act2_reach_rate"] < 0.5:
        recs.append("Whole-run plan should focus on Act 1 reliability: frontload, elite gating, and boss preparation.")
    elif agg["act3_reach_rate"] < 0.3:
        recs.append("Whole-run plan should shift to Act 2 scaling/block/draw and route risk management.")
    if agg["total_potion_uses"] == 0 and agg["game_over_rate"] > 0:
        recs.append("Potion policy is too conservative or not observed; track potions held at death and lower use thresholds.")
    if not recs:
        recs.append("No dominant blocker from current logs; gather a larger batch before changing strategy.")
    return recs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*", type=Path, help="autopilot JSONL logs")
    parser.add_argument("--latest", type=int, default=0, help="analyze latest N autopilot logs")
    args = parser.parse_args()

    paths = args.paths
    if args.latest:
        paths = sorted((ROOT / "logs").glob("autopilot-*.jsonl"), key=lambda p: p.stat().st_mtime)[-args.latest:]
    if not paths:
        paths = sorted((ROOT / "logs").glob("autopilot-*.jsonl"))

    summaries = [summarize_file(path) for path in paths]
    agg = aggregate(summaries)
    print(json.dumps({"aggregate": agg, "recommendations": game_plan_recommendations(agg), "runs": summaries}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
