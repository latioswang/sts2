"""FastAPI web UI for the coach.

Run with:  python -m coach.web
Then open: http://127.0.0.1:8765

Reuses every existing module — extract, vision, retrieve, prompts, state.
The browser holds no game-domain logic; it's just a form + an SSE reader
that renders streamed coach output.
"""
from __future__ import annotations

from . import _env  # noqa: F401  -- load .env

import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

import anthropic
from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from . import history, retrieve, vision
from .extract import extract
from .prompts import COACH_SYSTEM, COACH_USER_TEMPLATE
from .state import RunState, STATE_PATH, describe_delta, load, merge_delta, save


STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="sts2-coach")


# --- helpers -------------------------------------------------------------


def _state_from_payload(blob: str | None) -> RunState:
    if not blob:
        return RunState()
    raw = json.loads(blob)
    hp_cur = raw.get("hp_current")
    hp_max = raw.get("hp_max")
    hp = (int(hp_cur), int(hp_max)) if hp_cur not in (None, "") and hp_max not in (None, "") else None

    def _opt_int(v: Any) -> int | None:
        if v in (None, ""):
            return None
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    def _str_or_none(v: Any) -> str | None:
        return None if v in (None, "") else str(v)

    def _list(v: Any) -> tuple[str, ...]:
        if not v:
            return ()
        if isinstance(v, str):
            items = [s.strip() for s in v.split(",")]
        else:
            items = [str(s).strip() for s in v]
        return tuple(s for s in items if s)

    return RunState(
        character=_str_or_none(raw.get("character")),
        act=_opt_int(raw.get("act")),
        floor=_opt_int(raw.get("floor")),
        hp=hp,
        gold=_opt_int(raw.get("gold")),
        relics=_list(raw.get("relics")),
        deck=_list(raw.get("deck")),
        potions=_list(raw.get("potions")),
        notes=str(raw.get("notes") or ""),
    )


def _compose_deltas(*deltas: dict) -> dict:
    out: dict[str, dict] = {"set": {}, "add": {}, "remove": {}}
    for d in deltas:
        if not d:
            continue
        for k, v in (d.get("set") or {}).items():
            out["set"][k] = v
        for k, items in (d.get("add") or {}).items():
            out["add"].setdefault(k, []).extend(items or [])
        for k, items in (d.get("remove") or {}).items():
            out["remove"].setdefault(k, []).extend(items or [])
    return {k: v for k, v in out.items() if v}


def _sse(payload: dict) -> bytes:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")


# --- endpoints -----------------------------------------------------------


@app.get("/")
def root() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/state")
def get_state() -> JSONResponse:
    state = load()
    d = state.to_dict()
    if state.hp:
        d["hp_current"] = state.hp[0]
        d["hp_max"] = state.hp[1]
    return JSONResponse(d)


@app.get("/api/history")
def get_history(limit: int = 50) -> JSONResponse:
    turns = history.read_all()
    if limit and len(turns) > limit:
        turns = turns[-limit:]
    return JSONResponse([t.__dict__ for t in turns])


@app.post("/api/reset")
def reset() -> JSONResponse:
    if STATE_PATH.exists():
        STATE_PATH.unlink()
    history.clear()
    return JSONResponse({"ok": True})


@app.post("/api/turn")
async def turn(
    state: str = Form("{}"),
    message: str = Form(""),
    image: UploadFile | None = File(None),
) -> StreamingResponse:
    """One coach turn. Returns SSE stream:

      data: {"type":"delta", "lines":[...]}                  # state changes echoed
      data: {"type":"state", "state":{...}}                  # merged state
      data: {"type":"sources", "chunks":[...]}               # retrieved
      data: {"type":"text", "text":"..."}                    # coach stream
      data: {"type":"done"}
      data: {"type":"error", "error":"..."}                  # if anything fails
    """
    user_message = (message or "").strip()
    initial_state = _state_from_payload(state)
    save(initial_state)

    image_path: str | None = None
    if image is not None and image.filename:
        # write to a temp file so vision.from_path can read it
        suffix = Path(image.filename).suffix.lower() or ".png"
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        tmp.write(await image.read())
        tmp.flush()
        tmp.close()
        image_path = tmp.name

    async def gen() -> AsyncIterator[bytes]:
        chunk_ids: list[str] = []
        answer_pieces: list[str] = []
        question = ""
        merged_state = initial_state
        text_delta: dict = {}
        contexts: list[str] = []
        try:
            # 1) extractor — chat -> delta + question (+ maybe its own image hint + context)
            if user_message:
                text_delta, question, hint, ctx = extract(initial_state, user_message)
                if ctx:
                    contexts.append(ctx)
                if hint and hint != "clipboard" and not image_path:
                    # message referenced a path; let vision handle it
                    try:
                        vdelta, vctx = vision.from_path(hint)
                        text_delta = _compose_deltas(text_delta, vdelta)
                        if vctx:
                            contexts.append(vctx)
                    except Exception as e:
                        yield _sse({"type": "warn", "warn": f"vision skipped: {e}"})

            # 2) vision on uploaded image (paste-from-clipboard or file pick)
            if image_path:
                try:
                    vdelta, vctx = vision.from_path(image_path)
                    text_delta = _compose_deltas(text_delta, vdelta)
                    if vctx:
                        contexts.append(vctx)
                    if not vdelta and not vctx:
                        yield _sse({"type": "warn", "warn": "vision returned nothing — screenshot unreadable?"})
                except Exception as e:
                    yield _sse({"type": "warn", "warn": f"vision skipped: {e}"})

            # 3) merge + persist
            merged_state = merge_delta(initial_state, text_delta)
            if merged_state != initial_state:
                save(merged_state)
                lines = describe_delta(text_delta)
                if lines:
                    yield _sse({"type": "delta", "lines": lines})

            turn_context = "\n\n".join(c for c in contexts if c).strip()
            if turn_context:
                yield _sse({"type": "context", "context": turn_context})

            state_dict = merged_state.to_dict()
            if merged_state.hp:
                state_dict["hp_current"] = merged_state.hp[0]
                state_dict["hp_max"] = merged_state.hp[1]
            yield _sse({"type": "state", "state": state_dict})

            # 4) coach call. We invoke the coach if there's a question OR if
            # vision produced turn-context worth reasoning over (e.g. the user
            # uploaded a shop screenshot with no caption — they implicitly want
            # advice on it).
            if not question and turn_context:
                question = "Given the turn context above (shop / reward / event / map), what should I do?"

            if question:
                must = retrieve.state_chunk_ids(merged_state)
                hits = retrieve.top_k(
                    question,
                    k=8,
                    character=merged_state.character,
                    must_include=must,
                )
                chunk_ids = [c.id for c, _ in hits]
                yield _sse(
                    {
                        "type": "sources",
                        "chunks": [
                            {"id": c.id, "title": c.title, "kind": c.kind, "score": s, "pinned": s is None}
                            for c, s in hits
                        ],
                    }
                )

                model = os.environ.get("STS2_COACH_MODEL", "claude-opus-4-7")
                client = anthropic.Anthropic()
                user_text = COACH_USER_TEMPLATE.format(
                    state_json=json.dumps(merged_state.to_dict(), indent=2),
                    n_chunks=len(hits),
                    chunks_block=retrieve.format_chunks_block(hits),
                    context=turn_context or "(none)",
                    question=question,
                )
                with client.messages.stream(
                    model=model,
                    max_tokens=2048,
                    system=COACH_SYSTEM,
                    messages=[{"role": "user", "content": user_text}],
                ) as stream:
                    for text in stream.text_stream:
                        answer_pieces.append(text)
                        yield _sse({"type": "text", "text": text})

            yield _sse({"type": "done"})

        except anthropic.APIError as e:
            yield _sse({"type": "error", "error": f"LLM error: {e}"})
        except Exception as e:
            yield _sse({"type": "error", "error": f"server error: {e}"})
        finally:
            # log the turn (best-effort; don't fail the stream if this fails)
            try:
                history.append(
                    history.Turn(
                        ts=history.now_iso(),
                        user_message=user_message,
                        delta=text_delta if "text_delta" in locals() else {},
                        question=question,
                        answer="".join(answer_pieces),
                        chunk_ids=chunk_ids,
                        image=image_path is not None,
                    )
                )
            except Exception:
                pass
            if image_path:
                try:
                    os.unlink(image_path)
                except OSError:
                    pass

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --- entrypoint ----------------------------------------------------------


def main() -> None:
    import argparse

    import uvicorn

    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
