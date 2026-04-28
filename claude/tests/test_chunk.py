"""Round-trip codex JSON fixtures through the chunker."""
import json
import shutil
from pathlib import Path

import ingest.chunk as chunkmod


def test_card_chunks(tmp_path, monkeypatch):
    raw = tmp_path / "raw" / "eng"
    raw.mkdir(parents=True)
    shutil.copy("tests/fixtures/sample_card.json", raw / "cards.json")

    monkeypatch.setattr(chunkmod, "RAW", tmp_path / "raw")
    monkeypatch.setattr(chunkmod, "MANUAL", tmp_path / "manual_does_not_exist")

    chunks = list(chunkmod._entity_chunks())
    assert len(chunks) == 2

    abrasive = next(c for c in chunks if c["id"] == "cards:abrasive")
    assert abrasive["kind"] == "cards"
    assert abrasive["character"] == "silent"
    assert "Gain 1 Dexterity" in abrasive["text"]            # BBCode stripped
    assert "Thorns 4" in abrasive["text"]                    # powers_applied rendered
    assert "Sly" in abrasive["text"]                         # keywords rendered
    assert "[gold]" not in abrasive["text"]                  # markup stripped

    strike = next(c for c in chunks if c["id"] == "cards:strike_necrobinder")
    assert strike["character"] == "necrobinder"
    assert "Damage: 6" in strike["text"]
    assert "Upgrade: Deal 9 damage" in strike["text"]


def test_monster_chunks(tmp_path, monkeypatch):
    raw = tmp_path / "raw" / "eng"
    raw.mkdir(parents=True)
    shutil.copy("tests/fixtures/sample_monster.json", raw / "monsters.json")

    monkeypatch.setattr(chunkmod, "RAW", tmp_path / "raw")
    monkeypatch.setattr(chunkmod, "MANUAL", tmp_path / "manual_does_not_exist")

    chunks = list(chunkmod._entity_chunks())
    assert len(chunks) == 1
    nob = chunks[0]
    assert nob["id"] == "monsters:gremlin_nob"
    assert nob["character"] is None
    assert "HP: 82–86" in nob["text"]
    assert "Bellow" in nob["text"]
    assert "Skull Bash" in nob["text"]
    assert "Attack pattern:" in nob["text"]
    assert "Act 1" in nob["text"]


def test_manual_h2_split(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    manual = tmp_path / "manual"
    manual.mkdir()
    (manual / "notes.md").write_text(
        "intro line\n## Necrobinder draw math\nbody A\n## Block math\nbody B\n"
    )
    monkeypatch.setattr(chunkmod, "RAW", raw)
    monkeypatch.setattr(chunkmod, "MANUAL", manual)

    chunks = list(chunkmod._manual_chunks())
    assert len(chunks) >= 2
    titles = [c["title"] for c in chunks]
    assert "Necrobinder draw math" in titles
    assert "Block math" in titles


def test_bbcode_stripper():
    assert chunkmod.clean("hello [gold]world[/gold]!") == "hello world!"
    assert chunkmod.clean(None) == ""
    assert chunkmod.clean("") == ""
    assert chunkmod.clean("[red]4[/red] [blue]turns[/blue]") == "4 turns"
