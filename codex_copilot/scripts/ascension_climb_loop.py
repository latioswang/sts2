#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SUPPORT = Path.home() / "Library" / "Application Support" / "SlayTheSpire2"

CHARACTER_IDS = {
    "CHARACTER.IRONCLAD": "IRONCLAD",
    "CHARACTER.SILENT": "SILENT",
    "CHARACTER.REGENT": "REGENT",
    "CHARACTER.NECROBINDER": "NECROBINDER",
    "CHARACTER.DEFECT": "DEFECT",
}


def run(cmd: list[str]) -> int:
    print("+ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT).returncode


def latest_progress_path() -> Path | None:
    paths = list(SUPPORT.glob("**/profile*/saves/progress.save"))
    if not paths:
        return None
    return max(paths, key=lambda path: path.stat().st_mtime)


def read_unlocks() -> dict[str, int]:
    path = latest_progress_path()
    if path is None:
        return {"IRONCLAD": 0}
    data = json.loads(path.read_text(encoding="utf-8"))
    unlocks: dict[str, int] = {}
    for row in data.get("character_stats", []):
        character = CHARACTER_IDS.get(str(row.get("id")))
        if not character:
            continue
        unlocks[character] = int(row.get("max_ascension") or 0)
    return unlocks or {"IRONCLAD": 0}


def choose_climb_run(unlocks: dict[str, int], target: int, preferred: str | None) -> tuple[str, int, bool]:
    candidates = {char: level for char, level in unlocks.items() if char in CHARACTER_IDS.values()}
    if preferred and preferred in candidates:
        level = min(candidates[preferred], target)
        return preferred, level, level == target
    character, unlocked = max(candidates.items(), key=lambda item: (item[1], item[0]))
    level = min(unlocked, target)
    return character, level, level == target


def write_manifest_line(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), **row}) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the copilot through ascension unlocks until the target can be beaten.")
    parser.add_argument("--target-ascension", type=int, default=0)
    parser.add_argument("--attempts", type=int, default=20)
    parser.add_argument("--max-steps", type=int, default=600)
    parser.add_argument("--delay", type=float, default=0.35)
    parser.add_argument("--prefer-character")
    parser.add_argument("--no-regression", action="store_true")
    parser.add_argument("--regression-latest", type=int, default=40)
    args = parser.parse_args()

    manifest_dir = ROOT / "logs" / "climb"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest = manifest_dir / f"climb-{datetime.now().strftime('%Y%m%d-%H%M%S')}.jsonl"

    for attempt in range(1, args.attempts + 1):
        unlocks = read_unlocks()
        character, ascension, target_run = choose_climb_run(unlocks, args.target_ascension, args.prefer_character)
        write_manifest_line(
            manifest,
            {
                "event": "attempt_start",
                "attempt": attempt,
                "target_ascension": args.target_ascension,
                "effective_character": character,
                "effective_ascension": ascension,
                "target_run": target_run,
                "unlocks": unlocks,
            },
        )
        print(
            f"attempt {attempt}: character={character} ascension={ascension} "
            f"target={args.target_ascension} unlocks={unlocks}",
            flush=True,
        )

        cmd = [
            "npm",
            "run",
            "autopilot",
            "--",
            "--max-steps",
            str(args.max_steps),
            "--delay",
            str(args.delay),
            "--character",
            character,
            "--target-ascension",
            str(ascension),
            "--auto-pick-card-rewards",
            "--auto-continue-after-reflect",
        ]
        code = run(cmd)
        new_unlocks = read_unlocks()
        write_manifest_line(
            manifest,
            {
                "event": "attempt_end",
                "attempt": attempt,
                "exit_code": code,
                "effective_character": character,
                "effective_ascension": ascension,
                "target_run": target_run,
                "unlocks_after": new_unlocks,
            },
        )

        if not args.no_regression:
            regression_out = ROOT / "logs" / "regression-latest.json"
            regression_code = run(
                [
                    "npm",
                    "run",
                    "autopilot:regress",
                    "--",
                    "--latest",
                    str(args.regression_latest),
                    "--json-out",
                    str(regression_out),
                ]
            )
            write_manifest_line(manifest, {"event": "regression", "attempt": attempt, "exit_code": regression_code})

        if code == 0 and target_run:
            write_manifest_line(manifest, {"event": "target_success", "attempt": attempt})
            return 0
        if code in {2, 5, 6}:
            write_manifest_line(manifest, {"event": "blocked", "attempt": attempt, "exit_code": code})
            return code
        time.sleep(1.0)

    write_manifest_line(manifest, {"event": "attempt_budget_exhausted", "attempts": args.attempts})
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
