"""data/chunks.jsonl -> data/embeddings.npy.

Batches text through OpenAI's text-embedding-3-small (default; override via
STS2_EMBED_MODEL). The output array is row-aligned with chunks.jsonl.
"""
from __future__ import annotations

from coach import _env  # noqa: F401  -- load .env

import json
import os
from pathlib import Path

import numpy as np
from openai import OpenAI


CHUNKS = Path("data/chunks.jsonl")
OUT = Path("data/embeddings.npy")
BATCH = 96


def main() -> None:
    if not CHUNKS.exists():
        raise SystemExit(f"missing {CHUNKS}; run `python -m ingest.chunk` first")

    rows = [json.loads(l) for l in CHUNKS.read_text().splitlines() if l.strip()]
    texts = [_text_for(r) for r in rows]
    print(f"embedding {len(texts)} chunks…")

    model = os.environ.get("STS2_EMBED_MODEL", "text-embedding-3-small")
    client = OpenAI()

    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        batch = texts[i : i + BATCH]
        resp = client.embeddings.create(model=model, input=batch)
        out.extend([d.embedding for d in resp.data])
        print(f"  {i + len(batch)}/{len(texts)}")

    arr = np.array(out, dtype=np.float32)
    np.save(OUT, arr)
    print(f"wrote {arr.shape} -> {OUT}")


def _text_for(row: dict) -> str:
    """Embed-friendly form: title + body so the title contributes to the score."""
    return f"{row.get('title', '')}\n\n{row.get('text', '')}".strip()


if __name__ == "__main__":
    main()
