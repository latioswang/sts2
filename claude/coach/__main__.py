"""Chat REPL — `python -m coach`.

One turn:
  1. Render state header.
  2. Read input (drag-drop / clipboard hint / regular chat).
  3. Extract: chat text -> (delta, question, image_hint).
  4. If image_hint: vision read -> additional delta, merged.
  5. Save state, echo [Δ ...] lines.
  6. If question: retrieve top-K, call coach LLM, stream answer.
"""
from __future__ import annotations

from . import _env  # noqa: F401  -- loads .env into os.environ on import

import json
import os
import sys
from pathlib import Path

import anthropic
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.text import Text

from . import header, retrieve, vision
from .extract import extract
from .prompts import COACH_SYSTEM, COACH_USER_TEMPLATE
from .state import describe_delta, load, merge_delta, save


META = {":quit", ":q", ":exit", ":reset", ":state", ":help"}


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="coach")
    ap.add_argument(
        "--ask",
        metavar="MSG",
        help="One-shot mode: process a single chat turn and exit (no REPL).",
    )
    args = ap.parse_args(argv)

    console = Console()
    state = load()

    if args.ask:
        return _one_shot(args.ask, state, console)

    last_answer: str = ""
    _banner(console)

    while True:
        header.render(state, console)
        try:
            line = console.input("[bold cyan]you›[/bold cyan] ")
        except (EOFError, KeyboardInterrupt):
            console.print()
            return 0

        msg = line.strip()
        if not msg:
            continue

        if msg in META:
            state, last_answer = _handle_meta(msg, state, last_answer, console)
            if msg in (":quit", ":q", ":exit"):
                return 0
            continue

        # 1) extract
        try:
            delta, question, image_hint, ctx = extract(state, msg)
        except anthropic.APIError as e:
            console.print(f"[red]extractor failed:[/red] {e}")
            continue
        contexts: list[str] = [ctx] if ctx else []

        # 2) vision (if any)
        if image_hint:
            try:
                if image_hint == "clipboard":
                    vdelta, vctx = vision.from_clipboard()
                else:
                    vdelta, vctx = vision.from_path(image_hint)
                delta = _compose(delta, vdelta)
                if vctx:
                    contexts.append(vctx)
            except Exception as e:
                console.print(f"[yellow]vision skipped:[/yellow] {e}")

        # 3) apply + echo
        new_state = merge_delta(state, delta)
        if new_state != state:
            state = new_state
            save(state)
            for line in describe_delta(delta):
                console.print(f"[dim]  Δ {line}[/dim]")

        turn_context = "\n\n".join(c for c in contexts if c).strip()
        if turn_context:
            console.print(f"[cyan]  ctx › {turn_context}[/cyan]")

        # 4) coach
        if not question and turn_context:
            question = "Given the turn context above, what should I do?"
        if question:
            last_answer = _coach(state, question, console, last_answer, turn_context)


# --- helpers -------------------------------------------------------------


def _banner(console: Console) -> None:
    console.print(
        Text(
            "STS2 coach — type freely. Drag a screenshot in, or copy one and "
            "say 'read clipboard'. :help for meta commands.",
            style="dim italic",
        )
    )


def _one_shot(message: str, state, console: Console) -> int:
    """Run exactly one chat turn end-to-end and exit. Useful for scripted use."""
    header.render(state, console)

    try:
        delta, question, image_hint, ctx = extract(state, message)
    except anthropic.APIError as e:
        console.print(f"[red]extractor failed:[/red] {e}")
        return 1
    contexts: list[str] = [ctx] if ctx else []

    if image_hint:
        try:
            if image_hint == "clipboard":
                vdelta, vctx = vision.from_clipboard()
            else:
                vdelta, vctx = vision.from_path(image_hint)
            delta = _compose(delta, vdelta)
            if vctx:
                contexts.append(vctx)
        except Exception as e:
            console.print(f"[yellow]vision skipped:[/yellow] {e}")

    new_state = merge_delta(state, delta)
    if new_state != state:
        save(new_state)
        for line in describe_delta(delta):
            console.print(f"[dim]  Δ {line}[/dim]")
        state = new_state

    turn_context = "\n\n".join(c for c in contexts if c).strip()
    if turn_context:
        console.print(f"[cyan]  ctx › {turn_context}[/cyan]")

    if not question and turn_context:
        question = "Given the turn context above, what should I do?"
    if question:
        _coach(state, question, console, "", turn_context)
    return 0


def _handle_meta(cmd: str, state, last_answer, console):
    if cmd == ":state":
        console.print_json(json.dumps(state.to_dict()))
    elif cmd == ":reset":
        from .state import RunState, STATE_PATH

        if STATE_PATH.exists():
            STATE_PATH.unlink()
        state = RunState()
        last_answer = ""
        console.print("[dim]state cleared[/dim]")
    elif cmd == ":help":
        console.print(
            Text(
                ":state — print current run state\n"
                ":reset — clear run state\n"
                ":quit / :q — exit (Ctrl+D also works)",
                style="dim",
            )
        )
    return state, last_answer


def _compose(text_delta: dict, image_delta: dict) -> dict:
    """Merge two deltas (text path + vision path). Image fields take precedence on `set`."""
    out: dict = {"set": {}, "add": {}, "remove": {}}
    for d in (text_delta, image_delta):
        for k, v in (d.get("set") or {}).items():
            out["set"][k] = v
        for k, items in (d.get("add") or {}).items():
            out["add"].setdefault(k, []).extend(items or [])
        for k, items in (d.get("remove") or {}).items():
            out["remove"].setdefault(k, []).extend(items or [])
    # strip empty containers
    return {k: v for k, v in out.items() if v}


def _coach(state, question: str, console: Console, last_answer: str, context: str = "") -> str:
    model = os.environ.get("STS2_COACH_MODEL", "claude-opus-4-7")
    client = anthropic.Anthropic()

    must = retrieve.state_chunk_ids(state)
    hits = retrieve.top_k(question, k=8, character=state.character, must_include=must)
    chunks_block = retrieve.format_chunks_block(hits)

    user_text = COACH_USER_TEMPLATE.format(
        state_json=json.dumps(state.to_dict(), indent=2),
        n_chunks=len(hits),
        chunks_block=chunks_block,
        context=context or "(none)",
        question=question,
    )

    messages = []
    if last_answer:
        messages.append({"role": "assistant", "content": last_answer})
    messages.append({"role": "user", "content": user_text})

    console.print()
    console.print("[bold magenta]coach›[/bold magenta]")

    pieces: list[str] = []
    try:
        with client.messages.stream(
            model=model,
            max_tokens=2048,
            system=COACH_SYSTEM,
            messages=messages,
        ) as stream:
            with Live(Markdown(""), console=console, refresh_per_second=12, vertical_overflow="visible") as live:
                for text in stream.text_stream:
                    pieces.append(text)
                    live.update(Markdown("".join(pieces)))
    except anthropic.APIError as e:
        console.print(f"[red]coach failed:[/red] {e}")
        return last_answer

    console.print()
    return "".join(pieces)


if __name__ == "__main__":
    sys.exit(main())
