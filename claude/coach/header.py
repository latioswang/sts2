"""Compact state header rendered above each turn."""
from __future__ import annotations

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from .state import RunState


def render(state: RunState, console: Console) -> None:
    """Render the state header. Compact one-liner; auto-expands if needed."""
    if _is_empty(state):
        console.print(
            Panel.fit(
                Text("no run state yet — describe your run to get started", style="dim italic"),
                border_style="dim",
            )
        )
        return

    top = _topline(state)
    deck_line = _deckline(state)
    relic_line = _relicline(state)

    body = Text()
    body.append(top, style="bold")
    if relic_line:
        body.append("\n")
        body.append(relic_line, style="cyan")
    if deck_line:
        body.append("\n")
        body.append(deck_line, style="green")

    console.print(Panel(body, border_style="bright_black", padding=(0, 1)))


def _is_empty(s: RunState) -> bool:
    return (
        s.character is None
        and s.act is None
        and s.floor is None
        and s.hp is None
        and s.gold is None
        and not s.relics
        and not s.deck
        and not s.potions
    )


def _topline(s: RunState) -> str:
    parts: list[str] = []
    if s.character:
        parts.append(s.character)
    if s.act is not None and s.floor is not None:
        parts.append(f"A{s.act}F{s.floor}")
    elif s.act is not None:
        parts.append(f"A{s.act}")
    if s.hp:
        parts.append(f"{s.hp[0]}/{s.hp[1]}hp")
    if s.gold is not None:
        parts.append(f"{s.gold}g")
    parts.append(f"{len(s.relics)} relics")
    parts.append(f"{len(s.deck)} cards")
    if s.potions:
        parts.append(f"{len(s.potions)} potions")
    return " · ".join(parts)


def _relicline(s: RunState) -> str:
    if not s.relics:
        return ""
    return "relics: " + ", ".join(s.relics)


def _deckline(s: RunState) -> str:
    if not s.deck:
        return ""
    # collapse duplicates
    counts: dict[str, int] = {}
    for c in s.deck:
        counts[c] = counts.get(c, 0) + 1
    parts = [f"{n}× {name}" if n > 1 else name for name, n in counts.items()]
    text = ", ".join(parts)
    return "deck: " + text
