"""When the KB hasn't been built, retrieval must degrade gracefully."""
from pathlib import Path

import coach.retrieve as r


def test_top_k_with_no_kb(monkeypatch, tmp_path):
    monkeypatch.setattr(r, "CHUNKS_PATH", tmp_path / "missing.jsonl")
    monkeypatch.setattr(r, "EMBED_PATH", tmp_path / "missing.npy")
    monkeypatch.setattr(r, "_chunks_cache", None)
    monkeypatch.setattr(r, "_embed_cache", None)
    assert r.top_k("anything") == []


def test_format_chunks_block_handles_empty():
    assert "first principles" in r.format_chunks_block([])
