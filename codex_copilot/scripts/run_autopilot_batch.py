#!/usr/bin/env python3
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run(cmd: list[str]) -> int:
    print("+ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=ROOT).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Run bounded autopilot batches for strategy evaluation.")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--max-steps", type=int, default=500)
    parser.add_argument("--delay", type=float, default=0.45)
    parser.add_argument("--target-ascension", type=int, default=0)
    parser.add_argument("--auto-continue-after-reflect", action="store_true")
    parser.add_argument("--label", default=datetime.now().strftime("%Y%m%d-%H%M%S"))
    parser.add_argument("--stop-on-code", type=int, nargs="*", default=[])
    args = parser.parse_args()

    batch_dir = ROOT / "logs" / "batches"
    batch_dir.mkdir(parents=True, exist_ok=True)
    manifest = batch_dir / f"batch-{args.label}.txt"
    with manifest.open("w", encoding="utf-8") as fh:
        fh.write(f"label={args.label}\n")
        fh.write(f"runs={args.runs}\n")
        fh.write(f"max_steps={args.max_steps}\n")
        fh.write(f"target_ascension={args.target_ascension}\n")

    codes: list[int] = []
    for run_no in range(1, args.runs + 1):
        cmd = [
            "npm",
            "run",
            "autopilot",
            "--",
            "--max-steps",
            str(args.max_steps),
            "--delay",
            str(args.delay),
            "--target-ascension",
            str(args.target_ascension),
        ]
        if args.auto_continue_after_reflect:
            cmd.append("--auto-continue-after-reflect")
        code = run(cmd)
        codes.append(code)
        with manifest.open("a", encoding="utf-8") as fh:
            fh.write(f"run={run_no} exit_code={code}\n")
        if code in args.stop_on_code:
            break

    analyze = ["npm", "run", "autopilot:analyze", "--", "--latest", str(len(codes))]
    analyze_code = run(analyze)
    return analyze_code if analyze_code else (0 if all(code in {0, 3, 4, 5, 6} for code in codes) else max(codes))


if __name__ == "__main__":
    raise SystemExit(main())

