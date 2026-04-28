"""Load .env into os.environ exactly once, from the project root.

Imported at the top of every entrypoint (coach REPL + ingest scripts) so the
user only has to fill .env — no shell-sourcing needed.
"""
from __future__ import annotations

from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None  # type: ignore[assignment]


def load() -> None:
    if load_dotenv is None:
        return
    # Walk up from this file's parent dir until we find a .env (or hit root).
    here = Path(__file__).resolve().parent
    for candidate in [here, *here.parents]:
        env = candidate / ".env"
        if env.exists():
            load_dotenv(env, override=False)
            return


load()
