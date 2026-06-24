# Email Triage Agent

A **100% free** inbox triage assistant. Reads Gmail, summarizes emails, flags urgency, drafts replies using a **local AI model (Ollama)**, and learns your response style over time. Nothing sends without your approval.

## Cost breakdown

| Component | Cost |
|-----------|------|
| Gmail API | Free |
| Ollama (local LLM) | Free |
| Flask server | Free |
| JSON memory file | Free |
| **Total** | **$0** |

No OpenAI, no Claude, no API keys to pay for.

## What it does

1. **Fetches unread Gmail** via the free Gmail API
2. **Summarizes + classifies urgency** using Ollama running on your machine
3. **Checks memory** for how you've replied to similar emails before
4. **Drafts a reply** in your style
5. **Shows everything in a web UI** — you edit, then click **Approve & Send**
6. **Saves approved replies** to `memory/patterns.json` for future style-matching

## Quick start

### 1. Install Ollama (free local AI)

```bash
# macOS
brew install ollama

# Or download from https://ollama.com
```

Pull a model (pick one — all free):

```bash
ollama pull llama3.2        # recommended, ~2GB
# or: ollama pull mistral    # lighter alternative
```

Keep Ollama running (it starts automatically on macOS after install).

### 2. Set up Gmail API (free)

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project → enable **Gmail API**
3. Create **OAuth 2.0 credentials** (Desktop app)
4. Download as `credentials.json` in this project folder

### 3. Run the app

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env — set USER_EMAIL and OLLAMA_MODEL if needed

python main.py
```

Open **http://127.0.0.1:5000** → click **Refresh inbox**.

First Gmail run opens a browser for OAuth; the token is saved to `token.json`.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `USER_EMAIL` | — | Your Gmail address |
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | `llama3.2` | Model name (must be pulled first) |
| `INBOX_LIMIT` | `20` | Max unread emails per refresh |
| `MEMORY_FILE` | `memory/patterns.json` | Learned reply patterns |
| `FLASK_PORT` | `5000` | Web UI port |

## Flow

```
Refresh inbox
    → Gmail API fetches unread emails (read-only)
    → Ollama summarizes each + flags urgency + drafts reply
    → Memory checked for similar past replies
    → UI shows list with summary, urgency tag, editable draft

Approve & Send
    → Gmail API sends reply
    → Email marked read
    → Reply saved to memory/patterns.json
```

## Memory format

`memory/patterns.json` stores patterns by email category:

```json
{
  "patterns": {
    "meeting_request": [
      {
        "sender": "colleague@company.com",
        "subject": "Quick sync tomorrow?",
        "reply": "Sure, I'm free at 2pm. Send an invite!",
        "was_edited": true,
        "saved_at": "2025-06-23T..."
      }
    ]
  }
}
```

The more you approve and edit, the better future drafts match your style.

## Project structure

```
email-triage-agent/
├── main.py                         # Start Flask app
├── triage_agent/
│   ├── app.py                      # API routes + UI
│   ├── templates/index.html        # Single-page UI
│   ├── email/gmail_client.py       # Gmail read/send
│   ├── triage/engine.py            # Ollama triage
│   └── memory/store.py             # JSON pattern memory
├── memory/patterns.json            # Created at runtime
├── credentials.json                # You provide (gitignored)
└── token.json                      # OAuth token (gitignored)
```

## Troubleshooting

**"Ollama is not running"**
→ Run `ollama serve` or open the Ollama app, then `ollama pull llama3.2`

**"Model not found"**
→ `ollama pull llama3.2` (or whatever `OLLAMA_MODEL` is set to)

**Slow triage**
→ Normal with local AI. Each email takes ~5–15 seconds depending on your hardware. Smaller models like `mistral` are faster.

**Gmail OAuth errors**
→ Delete `token.json` and re-authenticate. Ensure Gmail API is enabled in Cloud Console.

## Safety

- Drafts are **never** sent automatically
- Gmail is read-only until you click **Approve & Send**
- Credentials and memory are gitignored
