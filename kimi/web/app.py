"""FastAPI backend for STS2 Interactive KB."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from kb_reader import select_articles
from prompt_builder import build_prompt
from session_manager import read_session, update_session, extract_session_from_response

# Load .env from web/ directory
WEB_DIR = Path(__file__).parent
load_dotenv(WEB_DIR / ".env")

# Lazy import openai to avoid startup crash if not configured
openai_client = None


def get_client():
    global openai_client
    if openai_client is None:
        from openai import AsyncOpenAI
        base_url = os.getenv("BASE_URL", "https://api.moonshot.cn/v1")
        api_key = os.getenv("API_KEY", "")
        openai_client = AsyncOpenAI(base_url=base_url, api_key=api_key)
    return openai_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(title="STS2 KB", lifespan=lifespan)

# CORS for local frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files (index.html)
app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
async def root():
    return FileResponse(str(WEB_DIR / "index.html"))


@app.get("/api/session")
async def get_session():
    """Return current session.md content."""
    return {"session": read_session()}


class AdviceRequest(BaseModel):
    character: str = "Ironclad"
    screen: str = "Map"
    floor: str = "0"
    act: str = "1"
    bossSeen: str = ""
    hp: str = "80 / 80"
    gold: str = "99"
    potions: str = ""
    relics: str = ""
    deck: str = ""
    cardCount: str = "10"
    upgrades: str = ""
    enchantments: str = ""
    quest: str = ""
    visElites: str = ""
    visShops: str = ""
    visCampfires: str = ""
    visEvents: str = ""
    enemies: str = ""
    intents: str = ""
    turn: str = ""
    energy: str = ""
    hand: str = ""
    block: str = ""
    piles: str = ""
    buffs: str = ""
    charResources: dict = {}
    question: str = "What should I do?"
    model: str = ""  # optional override


@app.post("/api/advice")
async def get_advice(req: AdviceRequest):
    """Generate advice using the KB + LLM."""
    state = req.model_dump()
    session_text = read_session()

    # 1. Select relevant KB articles
    articles = select_articles(state)

    # 2. Build prompt
    prompt = build_prompt(articles, state, session_text)

    # 3. Call LLM
    client = get_client()
    model = req.model or os.getenv("MODEL", "kimi-latest")
    api_key = os.getenv("API_KEY", "")

    if not api_key:
        return JSONResponse(
            status_code=400,
            content={"error": "No API_KEY configured. Create web/.env with your API key."}
        )

    try:
        kwargs = {
            "model": model,
            "messages": [
                {"role": "system", "content": "You are the STS2 Interactive KB consultant."},
                {"role": "user", "content": prompt}
            ],
            "max_tokens": 4000,
        }
        # kimi-k2.5 only supports temperature=1
        if "kimi-k2" in model or "kimi-k2." in model:
            kwargs["temperature"] = 1
        else:
            kwargs["temperature"] = 0.3
        response = await client.chat.completions.create(**kwargs)
        advice = response.choices[0].message.content

        # 4. Try to extract updated session.md
        new_session = extract_session_from_response(advice)
        if new_session:
            update_session(new_session)

        return {
            "advice": advice,
            "session_updated": new_session is not None,
            "articles_used": len(articles),
        }
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )


@app.post("/api/session/update")
async def update_session_endpoint(body: dict):
    """Manually update session.md."""
    content = body.get("content", "")
    update_session(content)
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8765)
