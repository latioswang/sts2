"""Screenshot -> partial RunState delta.

Two entry points:
  from_path(path)  — drag-and-drop case (terminal pasted a filesystem path)
  from_clipboard() — user said "read clipboard" and we pull from the macOS
                     pasteboard (PNG bytes only)

Both produce a delta dict in the same shape the EXTRACTOR tool emits, so the
caller can merge them with merge_delta() exactly the same way.
"""
from __future__ import annotations

import base64
import io
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import anthropic

from .prompts import UPDATE_RUN_STATE_TOOL, VISION_SYSTEM


def from_path(path: str | Path) -> tuple[dict[str, Any], str]:
    """Return (state_delta, context). Both may be empty if vision found nothing."""
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"no such image: {p}")
    data = p.read_bytes()
    return _read_image(data, _media_type_for(p))


def from_clipboard() -> tuple[dict[str, Any], str]:
    """Return (state_delta, context). Both may be empty if vision found nothing."""
    data = _grab_clipboard_png()
    return _read_image(data, "image/png")


# --- internals -----------------------------------------------------------


def _media_type_for(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    if ext == ".webp":
        return "image/webp"
    if ext == ".gif":
        return "image/gif"
    return "image/png"


def _grab_clipboard_png() -> bytes:
    """Pull a PNG from the macOS clipboard, preferring pngpaste."""
    if shutil.which("pngpaste"):
        # pngpaste outputs raw PNG to stdout
        r = subprocess.run(["pngpaste", "-"], capture_output=True, check=False)
        if r.returncode == 0 and r.stdout:
            return r.stdout

    # Fallback: Pillow ImageGrab (only works on macOS 10.15+ if Pillow is
    # built with the right pieces; install pngpaste for reliability).
    try:
        from PIL import ImageGrab

        img = ImageGrab.grabclipboard()
    except Exception as e:
        raise RuntimeError(
            "Could not read clipboard. Install pngpaste (`brew install pngpaste`) "
            "or copy the screenshot again."
        ) from e

    if img is None:
        raise RuntimeError("Clipboard does not contain an image.")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _read_image(data: bytes, media_type: str) -> tuple[dict[str, Any], str]:
    model = os.environ.get("STS2_VISION_MODEL", "claude-sonnet-4-6")
    client = anthropic.Anthropic()

    b64 = base64.standard_b64encode(data).decode("ascii")
    resp = client.messages.create(
        model=model,
        max_tokens=2048,
        system=VISION_SYSTEM,
        tools=[UPDATE_RUN_STATE_TOOL],
        tool_choice={"type": "tool", "name": "update_run_state"},
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": media_type, "data": b64},
                    },
                    {"type": "text", "text": "Read this STS2 screenshot."},
                ],
            }
        ],
    )

    for block in resp.content:
        if block.type == "tool_use" and block.name == "update_run_state":
            payload = dict(block.input)
            payload.pop("question", None)        # vision never asks
            payload.pop("image_hint", None)
            context = (payload.pop("context", "") or "").strip()
            return payload, context
    return {}, ""
