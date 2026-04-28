"""Chat text -> (state delta, residual question).

This is one Anthropic tool-use call. The tool schema is in prompts.py and
mirrors RunState fields. The extractor also emits an optional `image_hint`
when the player's message contains a screenshot path or the word
"clipboard"; the REPL routes those through coach/vision.py.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import anthropic

from .prompts import EXTRACTOR_SYSTEM, UPDATE_RUN_STATE_TOOL
from .state import RunState


_PATH_RE = re.compile(
    r"""
    (?:^|\s)                       # boundary
    (
      (?:/|~/|\./)                 # absolute / home / relative
      [^\s'"]+
      \.(?:png|jpe?g|webp|gif)
    )
    """,
    re.IGNORECASE | re.VERBOSE,
)


def detect_image_hint(message: str) -> str | None:
    """Cheap pre-check: spot a path or the literal word 'clipboard'.

    Runs before the LLM so we can route obvious image cases without paying for
    a model call when the message is *just* a path drop.
    """
    m = _PATH_RE.search(message)
    if m:
        return m.group(1)
    if re.search(r"\bclipboard\b", message, re.IGNORECASE):
        return "clipboard"
    return None


def extract(state: RunState, message: str) -> tuple[dict[str, Any], str, str | None, str]:
    """Return (delta, question, image_hint, context).

    delta is the dict shape that merge_delta() consumes.
    image_hint is a path or "clipboard" or None.
    context is turn-scoped free-form text (e.g., shop offerings) — empty
    string if none.
    """
    # Fast path: if the message is *just* a path (drag-drop with no other
    # text), skip the LLM entirely. Vision will produce the delta.
    stripped = message.strip().strip("'\"")
    p = Path(stripped).expanduser()
    if p.exists() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        return {}, "", str(p), ""

    model = os.environ.get("STS2_EXTRACTOR_MODEL", "claude-sonnet-4-6")
    client = anthropic.Anthropic()

    user = json.dumps(
        {
            "current_state": state.to_dict(),
            "message": message,
        },
        indent=2,
    )
    resp = client.messages.create(
        model=model,
        max_tokens=1024,
        system=EXTRACTOR_SYSTEM,
        tools=[UPDATE_RUN_STATE_TOOL],
        tool_choice={"type": "tool", "name": "update_run_state"},
        messages=[{"role": "user", "content": user}],
    )

    for block in resp.content:
        if block.type == "tool_use" and block.name == "update_run_state":
            payload = dict(block.input)
            question = (payload.pop("question", "") or "").strip()
            image_hint = payload.pop("image_hint", None)
            context = (payload.pop("context", "") or "").strip()
            # Sanity: prefer regex-detected path if the LLM missed it
            if not image_hint:
                image_hint = detect_image_hint(message)
            return payload, question, image_hint, context

    return {}, message.strip(), detect_image_hint(message), ""
