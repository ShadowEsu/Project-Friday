# Friday

Voice-first assistant for students who code: remembers context, talks naturally, and grows toward reminders and proactive nudges. Product vision and roadmap live in [`PLAN.md`](PLAN.md); reminders and dashboard spec in [`PROACTIVE_ASSISTANT_SPEC.md`](PROACTIVE_ASSISTANT_SPEC.md).

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: set GEMINI_API_KEY (Google AI Studio)
python app.py
```

Open `http://127.0.0.1:5001` (or your `FRIDAY_HOST` / `FRIDAY_PORT`).

## Configuration

| Variable | Purpose | Default |
|----------|---------|---------|
| `GEMINI_API_KEY` | Google AI Studio API key | (required for chat) |
| `GEMINI_MODEL` | Gemini model id | `gemini-2.5-flash` |
| `FRIDAY_HOST` | Bind address | `0.0.0.0` |
| `FRIDAY_PORT` | HTTP / Socket.IO port | `5001` |
| `FRIDAY_DEBUG` | Flask debug | `true` |
| `FRIDAY_DB_PATH` | SQLite database file | `./friday.db` |
| `FRIDAY_MEMORY_PATH` | Legacy JSON for one-time migration into SQLite | `./memory.json` |

Optional: create `.env` from `.env.example` (values load via `python-dotenv` on startup).

## API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | `{"status":"ok"}` |
| GET | `/api/version` or `/version` | App name and version |
| GET | `/api/backup` | Download JSON backup (memory + messages) |
| POST | `/api/restore` | Restore from backup JSON; requires header `X-Friday-Confirm: true` |

## Docker

```bash
docker compose build
docker compose up
```

Set `GEMINI_API_KEY` in `.env` beside `docker-compose.yml`. Database persists under `./data/friday.db` on the host.

## Storage

- **SQLite** (`FRIDAY_DB_PATH`): memory key/values, conversation + message history.
- On first run, if the DB memory table is empty and `FRIDAY_MEMORY_PATH` exists, rows are imported from that JSON once.

## License

Private / passion project unless you add one.
