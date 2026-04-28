"""Cosine top-k retrieval over the embedded chunks.

The KB lives in two files that are loaded lazily and cached in memory:
  data/chunks.jsonl    — one JSON record per chunk, row-aligned with embeddings
  data/embeddings.npy  — float32 [N, D] matrix

Both are produced by `python -m ingest.embed`. If they don't exist, retrieval
returns an empty list and the coach falls back to first-principles reasoning
without citations.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .state import RunState


CHUNKS_PATH = Path("data/chunks.jsonl")
EMBED_PATH = Path("data/embeddings.npy")


@dataclass(frozen=True)
class Chunk:
    id: str
    kind: str
    character: str | None
    patch: str | None
    title: str
    text: str
    url: str

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Chunk:
        return cls(
            id=d["id"],
            kind=d.get("kind", "unknown"),
            character=d.get("character"),
            patch=d.get("patch"),
            title=d.get("title", ""),
            text=d.get("text", ""),
            url=d.get("url", ""),
        )


_chunks_cache: list[Chunk] | None = None
_embed_cache: np.ndarray | None = None
_name_index: dict[tuple[str, str | None], str] | None = None
_id_index: dict[str, Chunk] | None = None


def _normalize_name(name: str) -> str:
    """Map a card/relic name to a stable lookup key.

    Strips upgrade marker, lowercases, replaces non-word chars with '_'.
    'Sword Boomerang+' -> 'sword_boomerang'
    "Ascender's Bane"  -> 'ascender_s_bane'
    """
    n = name.lower().strip().rstrip("+").strip()
    n = re.sub(r"[^\w]+", "_", n).strip("_")
    return n


def _build_indices() -> None:
    global _name_index, _id_index
    loaded = _load()
    if not loaded:
        _name_index = {}
        _id_index = {}
        return
    chunks, _ = loaded
    name_idx: dict[tuple[str, str | None], str] = {}
    id_idx: dict[str, Chunk] = {}
    for c in chunks:
        id_idx[c.id] = c
        # Two indexings: with character (precise) and without (fallback).
        # The codex slug usually contains the character (e.g. 'strike_ironclad'),
        # so we also derive a name from the slug to widen the match.
        candidates: list[str] = [c.title]
        slug = c.id.split(":", 1)[-1]
        candidates.append(slug.replace("_", " "))
        for cand in candidates:
            n = _normalize_name(cand)
            if not n:
                continue
            # for 'strike_ironclad' the slug-derived name is 'strike ironclad'
            # → normalized 'strike_ironclad'; we also want plain 'strike' to
            # find it (with character disambig).
            name_idx.setdefault((n, c.character), c.id)
            name_idx.setdefault((n, None), c.id)
            # short form: drop trailing '_<character>' if present
            for ch in ("ironclad", "silent", "necrobinder", "regent", "defect"):
                suffix = f"_{ch}"
                if n.endswith(suffix):
                    short = n[: -len(suffix)]
                    name_idx.setdefault((short, c.character), c.id)
                    name_idx.setdefault((short, None), c.id)
    _name_index = name_idx
    _id_index = id_idx


def _load() -> tuple[list[Chunk], np.ndarray] | None:
    global _chunks_cache, _embed_cache
    if _chunks_cache is not None and _embed_cache is not None:
        return _chunks_cache, _embed_cache
    if not CHUNKS_PATH.exists() or not EMBED_PATH.exists():
        return None
    chunks = [Chunk.from_dict(json.loads(line)) for line in CHUNKS_PATH.read_text().splitlines() if line.strip()]
    embeds = np.load(EMBED_PATH)
    if embeds.shape[0] != len(chunks):
        raise RuntimeError(
            f"chunks ({len(chunks)}) and embeddings ({embeds.shape[0]}) are misaligned. Re-run ingest."
        )
    # L2-normalize once so cosine = dot product
    norms = np.linalg.norm(embeds, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    embeds = embeds / norms
    _chunks_cache, _embed_cache = chunks, embeds
    return chunks, embeds


def embed_query(text: str) -> np.ndarray:
    """Embed a single query. Uses the same model as ingest/embed.py."""
    from openai import OpenAI

    model = os.environ.get("STS2_EMBED_MODEL", "text-embedding-3-small")
    client = OpenAI()
    resp = client.embeddings.create(model=model, input=text)
    v = np.array(resp.data[0].embedding, dtype=np.float32)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def state_chunk_ids(state: RunState, max_deck: int = 24) -> list[str]:
    """Return chunk IDs for the entities the player currently has.

    Always include: character page, every relic, every potion, every
    distinct card in the deck (capped at `max_deck` distinct names).
    Returned in priority order: character, relics, potions, deck.
    """
    if _name_index is None or _id_index is None:
        _build_indices()
    if not _name_index:
        return []
    char = state.character.lower() if state.character else None
    seen: set[str] = set()
    out: list[str] = []

    def lookup(name: str) -> None:
        n = _normalize_name(name)
        if not n:
            return
        for key in ((n, char), (n, None)):
            cid = _name_index.get(key)
            if cid and cid not in seen:
                seen.add(cid)
                out.append(cid)
                return

    if char:
        # try common character-id forms
        for k in (char, "the_" + char, char + "_character"):
            lookup(k)
            if out:
                break

    for relic in state.relics:
        lookup(relic)
    for potion in state.potions:
        lookup(potion)

    distinct: list[str] = []
    seen_cards: set[str] = set()
    for card in state.deck:
        key = card.lower().rstrip("+").strip()
        if key in seen_cards:
            continue
        seen_cards.add(key)
        distinct.append(card)
    for card in distinct[:max_deck]:
        lookup(card)

    return out


def top_k(
    query: str,
    k: int = 8,
    character: str | None = None,
    must_include: list[str] | None = None,
) -> list[tuple[Chunk, float | None]]:
    """Cosine top-k, optionally pre-pended with a must-include set.

    must_include items are chunk IDs that should always appear in the result
    (with score=None to mark them as state-pinned, not similarity-matched).
    The query top-K then fills the remaining slots, deduplicated.
    """
    if _id_index is None:
        _build_indices()

    out: list[tuple[Chunk, float | None]] = []
    seen: set[str] = set()
    if must_include and _id_index:
        for cid in must_include:
            c = _id_index.get(cid)
            if c is not None and c.id not in seen:
                out.append((c, None))
                seen.add(c.id)

    loaded = _load()
    if loaded is None:
        return out
    chunks, embeds = loaded

    if not query.strip():
        return out

    qv = embed_query(query)
    scores = embeds @ qv

    if character:
        ch = character.lower()
        for i, c in enumerate(chunks):
            if c.character is not None and c.character.lower() != ch:
                scores[i] -= 0.15

    idx = np.argsort(-scores)
    for i in idx:
        if len(out) >= k + len(seen):
            break
        c = chunks[i]
        if c.id in seen:
            continue
        s = float(scores[i])
        if s <= 0:
            break
        out.append((c, s))
        seen.add(c.id)
    return out


def format_chunks_block(hits: list[tuple[Chunk, float | None]]) -> str:
    if not hits:
        return "(KB empty or unbuilt — reason from first principles)"
    out: list[str] = []
    for c, score in hits:
        head = f"[{c.id}] {c.title} ({c.kind}"
        if c.patch:
            head += f", {c.patch}"
        if score is None:
            head += ", state-pinned)"
        else:
            head += f", score={score:.2f})"
        out.append(head + "\n" + c.text.strip())
    return "\n\n".join(out)
