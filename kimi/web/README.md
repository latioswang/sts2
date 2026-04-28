# STS2 Interactive KB — Web Backend

A FastAPI backend that connects the HTML frontend to an LLM (Kimi, OpenAI, or local), using the prebuilt markdown KB to generate contextual advice.

## How It Works

1. You fill the form with your run state
2. Backend reads the local KB (`wiki/`) and picks relevant articles
3. Backend constructs a prompt with KB context + your state
4. Backend calls the LLM API
5. You get advice + auto-updated `session.md`

## Setup

### 1. Create .env

```bash
cd /Users/shuojie/Projects/sts2/kimi/web
cp .env.example .env
```

Edit `.env` and add your API key:

```env
API_KEY=your-kimi-api-key
BASE_URL=https://api.moonshot.cn/v1
MODEL=kimi-latest
```

### 2. Activate virtual environment

```bash
source .venv/bin/activate
```

If `.venv` doesn't exist:

```bash
cd /Users/shuojie/Projects/sts2
python3 -m venv kimi/web/.venv
source kimi/web/.venv/bin/activate
pip install fastapi uvicorn openai python-dotenv aiofiles
```

### 3. Run the server

```bash
python app.py
```

Server starts at **http://localhost:8765**

### 4. Open the UI

```bash
open http://localhost:8765
```

Or just visit that URL in your browser.

## Usage

1. Fill the form with your current run state
2. Type your question (e.g. "Which card should I pick?")
3. Click **🚀 Get Advice**
4. Wait ~5–10 seconds for the LLM to respond
5. The advice appears below. `session.md` is auto-updated.

## Switching LLM Providers

Edit `.env`:

| Provider | BASE_URL | MODEL |
|---|---|---|
| **Kimi (default)** | `https://api.moonshot.cn/v1` | `kimi-latest` |
| **OpenAI** | `https://api.openai.com/v1` | `gpt-4o` |
| **Local (Ollama)** | `http://localhost:11434/v1` | `llama3` |

You can also override the model per-request in the UI's "Model override" field.

## Architecture

| File | Role |
|---|---|
| `app.py` | FastAPI app, API endpoints, LLM client |
| `kb_reader.py` | Selects relevant KB articles based on run state |
| `prompt_builder.py` | Constructs the prompt from articles + state |
| `session_manager.py` | Reads/writes `session.md` |
| `index.html` | Frontend form |

## Troubleshooting

**"Error: No API_KEY configured"**
→ Create `web/.env` with your API key.

**"Connection refused"**
→ Make sure the backend is running (`python app.py`).

**Slow responses**
→ Try a faster model like `kimi-k2` or `gpt-4o-mini`.
