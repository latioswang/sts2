"""Tests for the deterministic parts of extract.py.

The LLM call itself is not exercised here — those tests would require live
API access. We verify the regex path detector and the fast-path file
detection so drag-drop never silently bypasses vision.
"""
from pathlib import Path

from coach.extract import detect_image_hint


def test_detects_absolute_path():
    msg = "look at this /Users/sj/Desktop/Screenshot.png it's the deck"
    assert detect_image_hint(msg) == "/Users/sj/Desktop/Screenshot.png"


def test_detects_home_path():
    assert detect_image_hint("~/screen.jpeg here") == "~/screen.jpeg"


def test_detects_relative_path():
    assert detect_image_hint("see ./tmp/deck.png?") == "./tmp/deck.png"


def test_detects_clipboard_word():
    assert detect_image_hint("read clipboard please") == "clipboard"
    assert detect_image_hint("CLIPBOARD") == "clipboard"


def test_no_hint_for_plain_chat():
    assert detect_image_hint("offered Cleave / Anger / Pommel — pick?") is None


def test_path_takes_precedence_over_clipboard_word():
    msg = "/tmp/a.png  (also clipboard)"
    # path is found first; clipboard word is fine to ignore in this case
    assert detect_image_hint(msg) == "/tmp/a.png"


def test_real_dropped_file_fast_path(tmp_path: Path):
    """If the message is *just* a path to an existing file, extract() returns
    image_hint set without calling any LLM. This test simulates that by
    importing only the detector — the actual fast-path is in extract()."""
    p = tmp_path / "deck.png"
    p.write_bytes(b"\x89PNG\r\n\x1a\n")  # tiny PNG-ish header
    assert detect_image_hint(str(p)) == str(p)
