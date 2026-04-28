"""Session Manager — reads and updates session.md."""

from pathlib import Path
from typing import Optional

KB_ROOT = Path(__file__).parent.parent  # sts2/kimi/
SESSION_PATH = KB_ROOT / "session.md"


def read_session() -> str:
    """Read current session.md content."""
    if SESSION_PATH.exists():
        return SESSION_PATH.read_text(encoding="utf-8")
    return ""


def update_session(new_content: str) -> None:
    """Overwrite session.md with new content."""
    SESSION_PATH.write_text(new_content, encoding="utf-8")


def extract_session_from_response(response: str) -> Optional[str]:
    """Try to extract an updated session.md block from LLM response."""
    # Look for markdown code block containing session.md style content
    markers = [
        "```markdown",
        "```",
    ]
    lower = response.lower()

    # Find session.md section
    if "updated session.md" in lower or "session.md" in lower:
        # Try to find code block after "session.md" heading
        idx = lower.find("updated session.md")
        if idx == -1:
            idx = lower.find("session.md")
        if idx != -1:
            rest = response[idx:]
            # Find first ```
            code_start = rest.find("```")
            if code_start != -1:
                code_end = rest.find("```", code_start + 3)
                if code_end != -1:
                    return rest[code_start + 3:code_end].strip()

    # Fallback: look for any fenced code block that looks like session state
    import re
    code_blocks = re.findall(r"```(?:markdown)?\n(.*?)\n```", response, re.DOTALL)
    for block in code_blocks:
        if "character:" in block.lower() or "hp:" in block.lower():
            return block.strip()

    return None
