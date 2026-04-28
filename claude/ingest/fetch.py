"""Fetch authoritative game data from the spire-codex GitHub repo.

spire-codex (github.com/ptrlrd/spire-codex) decompiles the STS2 .NET DLL
and publishes structured JSON: cards, relics, monsters, encounters,
events, powers, etc., per language. We pull the per-language tree (default
'eng') so we have full effect text, damage values, attack patterns —
the things sts2guide.com's scraped pages were missing.

  python -m ingest.fetch           # eng
  python -m ingest.fetch --lang deu
  python -m ingest.fetch --kinds cards relics monsters
"""
from __future__ import annotations

from coach import _env  # noqa: F401  -- load .env (unused here, kept for symmetry)

import argparse
import asyncio
import json
from pathlib import Path

import httpx


CODEX_RAW = "https://raw.githubusercontent.com/ptrlrd/spire-codex/main/data"
OUT_ROOT = Path("data/raw")

# Kinds we ingest. Each is a single JSON file under data/<lang>/<kind>.json.
# Skipping low-value-for-coaching files: badges, glossary, translations,
# stories, modifiers, achievements, ascensions (all available, just noisy).
KINDS = (
    "cards",
    "relics",
    "potions",
    "monsters",
    "encounters",
    "events",
    "powers",
    "characters",
    "intents",
    "keywords",
    "acts",
    "afflictions",
    "enchantments",
    "epochs",
    "orbs",
)


async def fetch_one(client: httpx.AsyncClient, lang: str, kind: str, out_dir: Path) -> tuple[str, int | None]:
    url = f"{CODEX_RAW}/{lang}/{kind}.json"
    try:
        r = await client.get(url, follow_redirects=True, timeout=60.0)
    except httpx.HTTPError as e:
        return kind, None
    if r.status_code != 200:
        return kind, None
    data = r.json()
    out = out_dir / f"{kind}.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    n = len(data) if isinstance(data, list) else len(data.keys()) if isinstance(data, dict) else 1
    return kind, n


async def run(lang: str, kinds: tuple[str, ...]) -> None:
    out_dir = OUT_ROOT / lang
    out_dir.mkdir(parents=True, exist_ok=True)

    async with httpx.AsyncClient() as client:
        results = await asyncio.gather(*(fetch_one(client, lang, k, out_dir) for k in kinds))

    print(f"fetched into {out_dir}/:")
    for kind, n in results:
        if n is None:
            print(f"  {kind:13} FAILED")
        else:
            print(f"  {kind:13} {n} entries")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="eng", help="codex language code (eng, deu, fra, jpn, ...)")
    ap.add_argument("--kinds", nargs="+", default=list(KINDS))
    args = ap.parse_args()
    unknown = set(args.kinds) - set(KINDS)
    if unknown:
        ap.error(f"unknown kinds: {unknown}\nknown: {KINDS}")
    asyncio.run(run(args.lang, tuple(args.kinds)))


if __name__ == "__main__":
    main()
