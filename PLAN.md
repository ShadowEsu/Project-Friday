# Friday – Passion project blueprint & implementation plan

**One thesis:** An assistant for students who code that remembers their work, talks to them naturally, and nudges them to actually finish things.

This document is the full blueprint: problems we solve, product vision, roadmap levels, then Docker, env config, polish, SQLite, backup, and smarter AI. Use it as the source of truth; implement in the order given at the end.

**Related doc:** `PROACTIVE_ASSISTANT_SPEC.md` – reminders, proactive voice, dashboard, three memory layers, clarifying follow-up.

---

# Part I – Product vision & roadmap

## 0. Problems we solve

**Why this has legs:**

- **Atlassian 2025 developer research:** ~50% of developers lose 10+ hours/week to non-coding work; ~90% lose 6+ hours. Top pain points: finding information, adapting to new tech, context switching across tools.
- **Wider AI-assistant gap:** People deal with information overload, repetitive admin, decision fatigue, and fragmented workflows. Many tools stay **reactive** (wait for commands) instead of **proactive** (remember, remind, follow up).
- **Student–developer reality:** Juggling classes, deadlines, side projects, and debugging; easy to forget what was in progress, what’s due, and what to do next.

**Research & evidence (paste-ready for README, pitch, or blog):**

- Atlassian’s 2025 developer research found that 50% of developers lose 10 or more hours per week to non-coding inefficiencies, and 90% lose at least 6 hours, showing that the biggest productivity problems often happen outside writing code.
- Research summarized by UC Berkeley from UC Irvine shows that interruptions are costly: workers average only 12 minutes 40 seconds on a task before interruption and may take over 25 minutes to return to the same task.
- This problem also overlaps with student behavior, since the APA reports that 80% to 95% of college students procrastinate and nearly half do so consistently and problematically.
- A 2024 college study snapshot found that 47% of students struggle with procrastination and time management, suggesting that academic productivity tools should focus on follow-through, not just information access.

**Problems Friday can solve:**

| Problem | How Friday helps |
|--------|-------------------|
| Forgetting what you were doing | Memory (projects, bugs, deadlines, ideas) + “remind me what I was fixing” |
| Losing time to searching / re-planning | One place for tasks, reminders, and context; natural-language recall |
| Reactive tools that only respond when asked | Proactive reminders, check-ins, and follow-up questions |
| Fragmented school + coding life | Single “brain”: classes, repos, deadlines, notes in one assistant |
| Command-line feel of most assistants | Voice-first, natural conversation and short follow-ups |
| No accountability or nudge to finish | Reminders, focus coach, “did you finish X?” follow-ups |

---

## 0.1 Product identity (pick one to lean into)

- **Jarvis for student builders**
- **AI copilot for school + coding life**
- **Voice-first second brain for developers**
- **Personal project manager that talks back**

---

## 0.2 Four pillars (what makes it deep, not gimmicky)

1. **Memory** – Remember projects, bugs, deadlines, classes, ideas, and personal preferences (short-term, task, personal – see PROACTIVE_ASSISTANT_SPEC).
2. **Reminders** – Time-based, later location-based, and event-based (“if I haven’t pushed by 10 PM, remind me”).
3. **Conversation** – Short natural follow-ups, check-ins, and spoken coaching instead of one-shot commands; clarifying when vague (“Which project?”).
4. **Action** – Open files, start timers, create notes, draft messages, log progress (build on current “open” + future quick actions).

---

## 0.3 What users actually want (publishable value props)

- **“Never forget what you were doing”** – Context and memory that survive sessions.
- **“Turn voice into tasks and reminders instantly”** – Say it once, get reminded or see it on the dashboard.
- **“Keep my school and coding life in one brain”** – One place for deadlines, projects, and notes.
- **“Talk to me like a real copilot, not a command line”** – Natural back-and-forth, check-ins, and coaching.

Meaningful benefits (from current AI-assistant writing): cross-device sync, natural-language recall, calendar connection, note capture, centralized project/task memory.

---

## 0.4 Bigger ideas (beyond MVP – roadmap fodder)

| Idea | What it is |
|------|------------|
| **Daily standup mode** | Every morning: “What do you need to finish?” Then check back at night. |
| **Study + coding planner** | Balance school deadlines with project work; break big tasks into sessions. |
| **Project memory graph** | Remember what each repo does, what bug you were on, what you planned next. |
| **Debug diary** | After a session: “What failed? What worked?” Store for future recall. |
| **Focus coach** | Notice distraction loops; “You said this was your priority — want a 25-minute sprint?” |
| **Lecture-to-action flow** | Record class thoughts or assignment ideas by voice → turn into tasks. |
| **“Future me” notes** | Leave voice notes for later; assistant surfaces them at the right time. |
| **Social/accountability mode** | Calm coach: small check-ins, nudge to finish. |
| **Resume/project builder** | Track what you built over time → turn work into portfolio bullets. |
| **Personal dashboard** | One place: Today, Next Up, Recently Mentioned, Active Projects, Forgotten Tasks. |

---

## 0.5 Roadmap levels (build like a product)

| Level | Focus | Delivers |
|-------|--------|----------|
| **Level 1** | Voice + reminders + memory | Voice in/out, create reminders by voice, Today/Upcoming/Overdue, 3 memory layers, clarifying follow-up. |
| **Level 2** | Project & workflow awareness | Project memory (repos, bugs, next steps), task memory, “what was I doing?” recall, optional daily standup. |
| **Level 3** | Proactive coaching | Focus coach, deadline warnings, progress follow-up, morning check-in, “future me” notes. |
| **Level 4** | Cross-app actions | Calendar, GitHub, docs, notes, browser control; study/coding planner; resume/project builder. |

MVP for publish = **Level 1** solid (voice, reminders, memory, dashboard, natural talk). Then iterate toward 2 → 3 → 4.

---

## 0.6 Tech stack & schema (summary)

- **Stack:** Flask, Socket.IO, Gemini (`google-genai`), speech recognition, macOS `say` TTS (current). SQLite for storage; optional later: calendar/GitHub/notes APIs.
- **Schema:** See Section 4 below (memory, conversations, messages, recent_opens); reminders and task_memory in PROACTIVE_ASSISTANT_SPEC.
- **Phases:** First complete Part II (env, polish, Docker, SQLite, backup, smarter AI). Then implement PROACTIVE_ASSISTANT_SPEC (reminders, proactive voice, dashboard, 3 memory layers). Then Level 2+ features.

---

# Part II – Implementation plan (foundation)
  
## 1. Env-based config

**Goal:** All environment-dependent values come from environment variables (or a single `.env` file). No secrets or machine-specific paths in code.

**Variables to support:**

| Variable | Purpose | Default | Example |
|----------|---------|---------|---------|
| `GEMINI_API_KEY` | Google AI Studio API key | (none – required for chat) | `AIza...` |
| `GEMINI_MODEL` | Gemini model id | `gemini-2.5-flash` | `gemini-2.5-flash` |
| `FRIDAY_HOST` | Bind address | `0.0.0.0` | `0.0.0.0` |
| `FRIDAY_PORT` | HTTP/Socket port | `5001` | `5001` |
| `FRIDAY_ENV` | Environment | `development` | `development` / `production` |
| `FRIDAY_DEBUG` | Flask debug mode | `true` in dev | `true` / `false` |
| `FRIDAY_DB_PATH` | SQLite file path | `./friday.db` | `./data/friday.db` |
| `FRIDAY_MEMORY_PATH` | Legacy memory JSON (optional) | `./memory.json` | One-time import if DB memory is empty |

**Implementation notes:**

- Use something like `python-dotenv` to load `.env` when present.
- In code: read with `os.environ.get("FRIDAY_PORT", "5001")` (and similar). No hardcoded port/host.
- Document every variable in README under “Configuration” and add a `.env.example` (no real secrets).

**`.env.example` contents (to create):**

```env
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.5-flash
FRIDAY_HOST=0.0.0.0
FRIDAY_PORT=5001
FRIDAY_ENV=development
FRIDAY_DEBUG=true
FRIDAY_DB_PATH=./friday.db
```

---

## 2. Polish: health check and version

**Goal:** Deployment and monitoring can rely on a health endpoint and a version endpoint.

**Endpoints:**

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | Returns 200 if the app is up. No auth. Body can be minimal, e.g. `{"status": "ok"}`. |
| GET | `/api/version` or `/version` | Returns app name and version, e.g. `{"name": "Friday", "version": "0.1.0"}`. |

**Implementation notes:**

- `app.py`: add two small route handlers.
- Version can be a constant at top of file (e.g. `VERSION = "0.1.0"`) or read from a file later.
- README: document both endpoints under “API” or “Deployment”.

---

## 3. Docker

**Goal:** Anyone can run Friday with Docker without installing Python or system deps. One command to start.

**Artifacts to add:**

- `Dockerfile` – build a runnable image.
- `.dockerignore` – exclude `__pycache__`, `.env`, `*.db`, `.git`, `venv`, etc.
- Optional: `docker-compose.yml` for a single service.

**Dockerfile outline (conceptual):**

1. Base image: e.g. `python:3.11-slim`.
2. Set working directory (e.g. `/app`).
3. Copy `requirements.txt` (create if missing); run `pip install --no-cache-dir -r requirements.txt`.
4. Copy application code (e.g. `app.py`, `templates/`, `static/`).
5. Expose the port (same as `FRIDAY_PORT`, e.g. 5001).
6. Default command: e.g. `python app.py` (or `gunicorn` + gevent if you add that later).

**Env in Docker:**

- Use `ENV` in Dockerfile only for non-secrets (e.g. default `FRIDAY_PORT`).
- Secrets (e.g. `GEMINI_API_KEY`) come from `docker run -e` or `docker-compose` `environment` / `env_file: .env`.

**README:** Add a “Run with Docker” section: build image, run with `-p 5001:5001` and `-e GEMINI_API_KEY=...`, or use `docker-compose up` and point to `.env`.

---

## 4. Storage: SQLite

**Goal:** One SQLite database holds memory, conversation history, and (optionally) preferences and recent opens. Design so you can add multi-user later without changing the schema much.

**Database file:** Path from `FRIDAY_DB_PATH` (e.g. `./friday.db`). Create file and directory if needed.

**Suggested schema (to implement when you’re ready):**

**Table: `memory`**  
Replaces or mirrors current `memory.json`.

- `key` (TEXT, PRIMARY KEY) – e.g. `"name"`, `"favorite_site"`.
- `value` (TEXT) – stored value.
- `updated_at` (TEXT or INTEGER) – last update time (ISO or Unix).

**Table: `conversations`**  
One row per “session” if you want sessions; or one global session.

- `id` (INTEGER, PRIMARY KEY).
- `session_id` (TEXT, optional) – for future multi-user; can be `"default"` for now.
- `created_at` (TEXT or INTEGER).

**Table: `messages`**  
One row per user or assistant message.

- `id` (INTEGER, PRIMARY KEY).
- `conversation_id` (INTEGER, FK to `conversations`).
- `role` (TEXT) – `"user"` or `"ai"`.
- `content` (TEXT).
- `created_at` (TEXT or INTEGER).

**Table: `recent_opens` (optional)**  
For “recent opens” / “recent searches” and smarter AI later.

- `id` (INTEGER, PRIMARY KEY).
- `session_id` (TEXT, optional).
- `label` (TEXT) – e.g. URL or “Opened report.pdf”.
- `opened_at` (TEXT or INTEGER).

**Implementation approach:**

- Add a small module (e.g. `db.py`) that: opens SQLite with `FRIDAY_DB_PATH`, runs a “migrate” or “init_schema” that creates tables if they don’t exist.
- Keep `app.py` using this module for: load/save memory, append messages, optional recent_opens.
- You can keep reading/writing `memory.json` in parallel during migration, then switch fully to SQLite and remove JSON.

**Order of work:**

1. Define schema (this doc).
2. Add `db.py` with init and helpers (get memory, set memory, add message, get last N messages).
3. Change `app.py` to use `db` for memory (and optionally for conversation log).
4. Add `recent_opens` table and wire it when you do “open” actions.

---

## 5. Backup: export and import

**Goal:** User can export their data (memory + conversation history) and optionally re-import it.

**Export:**

- Endpoint: e.g. `GET /api/backup` or `GET /api/export`.
- Returns a single JSON file (or downloadable attachment) containing:
  - **memory:** list of `{key, value}` or object `{key: value}`.
  - **messages:** list of `{role, content, created_at}` (and optional `conversation_id`).
  - **version:** same as `/api/version` for compatibility.
  - **exported_at:** ISO timestamp.

**Import:**

- Endpoint: e.g. `POST /api/restore` or `POST /api/import`.
- Accepts JSON body with the same shape as export.
  - **memory:** merge or replace keys in DB (define one strategy: e.g. “replace all” or “merge, new wins”).
  - **messages:** optional – append into a new or existing conversation, or replace; document the choice.

**Safety:**

- Import should be explicit (e.g. “restore from backup” in UI or a dedicated script). Don’t auto-import on startup.
- Optional: require a query param or header like `Confirm: true` for import to avoid accidents.

**Implementation notes:**

- Export: read from SQLite (memory table + messages), build JSON, return with `Content-Disposition: attachment; filename="friday-backup-YYYY-MM-DD.json"`.
- Import: parse JSON, write to SQLite inside a transaction; on error, rollback.

---

## 6. Smarter AI functionality (spec only – no code yet)

These are product/design specs. Implement only after Docker, config, polish, SQLite, and backup are done.

**6.1 Longer context for chat**

- **What:** When calling the Gemini API, include the last N messages (e.g. 10 or 20) in the request so the model can refer to recent turns.
- **Where:** In the “normal chat” path in `run_assistant`, load last N rows from `messages` (or from an in-memory buffer that you sync to DB). Send them as `messages` in the API call (user/assistant alternating).
- **Limits:** Cap total tokens or message count so you don’t exceed model context; optionally trim oldest messages first.

**6.2 Structured memory vs recent context**

- **What:** Split “long-term memory” (name, preferences) from “recent context” (last few opens, last topic).
  - **Long-term:** Already in `memory` table; pass to the model as you do now.
  - **Recent context:** Last 5–10 “open” actions and/or last 3–5 conversation turns summarized in one short paragraph or list; add that to the system message.
- **Why:** Keeps token usage under control while still giving the model “what we just did.”

**6.3 Optional summarization**

- **What:** Periodically (e.g. every 20 messages or once per session) call the model to summarize the conversation so far into a short “context” block (e.g. 2–3 sentences). Store that summary; use it in the next system message instead of sending all old messages.
- **Storage:** New column or table, e.g. `conversation_summary` per conversation/session.

**6.4 More sites and custom shortcuts**

- **What:** Add more entries to `SITE_SEARCHES` (Reddit, Wikipedia, etc.) using the same pattern. Optional: let the user define custom “open X” → URL or path.
- **Storage:** If you add custom shortcuts, store them in DB (e.g. `shortcuts` table: `phrase`, `url_or_path`, `created_at`) and merge with built-in `SITE_SEARCHES` when resolving “open” commands.

**6.5 Follow-up search (“search the same on Google”)**

- **What:** If the user says “search the same thing on Google” (or similar), use the last executed search query and open Google (or another site) with that query.
- **Storage:** Store “last search query” and “last search site” in memory table or a small `session_state` table; read it when handling this phrase.

**6.6 Text input (no voice)**

- **What:** Allow the user to type a message in the UI and send it; process it through the same pipeline as voice (open handlers, memory, chat).
- **Where:** New UI input + endpoint, e.g. `POST /api/chat` with body `{"text": "..."}`. Reuse the same logic as after `listen()` in `run_assistant` (without starting the voice loop).

**6.7 Rate limiting and safety**

- **What:** Optional per-IP or per-session rate limit (e.g. max N requests per minute) so one client can’t burn API quota. Optional content filter (e.g. don’t store or don’t send to model certain patterns).
- **Where:** Middleware or before-request hook in Flask; config via env (e.g. `FRIDAY_RATE_LIMIT=60` per minute).

---

## 7. Implementation order (checklist)

**Phase A – Foundation (Part II of this doc)**  
Do these in order so each step builds on the last.

- [x] **1. Env config** – Done: `.env.example`, `python-dotenv`, `FRIDAY_HOST` / `FRIDAY_PORT` / `FRIDAY_DEBUG`, `FRIDAY_DB_PATH`, `FRIDAY_MEMORY_PATH`, `GEMINI_*`. README + this doc updated for Gemini (replacing legacy Groq-only wording).
- [x] **2. Polish** – Done: `GET /health`, `GET /api/version` and `GET /version`. README documents them.
- [x] **3. Docker** – Done: `Dockerfile`, `.dockerignore`, `docker-compose.yml` with `./data` volume for SQLite. README “Run with Docker.”
- [x] **4. SQLite** – Done: `db.py` with memory, conversations, messages, recent_opens tables; startup init + one-time import from `FRIDAY_MEMORY_PATH` if DB memory empty; `save_memory` / routes use SQLite; chat turns appended to `messages`.
- [x] **5. Backup** – Done: `GET /api/backup` (download JSON), `POST /api/restore` with `X-Friday-Confirm: true`. README documents both.
- [ ] **6. Smarter AI** – Implement 6.1–6.7 in the order you prefer (suggest: 6.1 → 6.2 → 6.6 → 6.4 → 6.5 → 6.3 → 6.7).

**Phase B – Level 1: Voice + reminders + memory (PROACTIVE_ASSISTANT_SPEC.md)**  
After Phase A, implement in the order given in that doc:

- [ ] Reminder tables + scheduler + create-from-voice + clarifying follow-up.
- [ ] Dashboard UI (Today, Upcoming, Overdue) + Snooze/Done.
- [ ] Proactive TTS when reminder fires; short-term + task + personal memory in conversation flow.

**Phase C – Level 2+**  
Project memory, standup mode, focus coach, etc. (see Section 0.4 and 0.5 above and PROACTIVE_ASSISTANT_SPEC).

---

## 8. README updates (summary)

After implementing, README should include:

- **What Friday is** – One-sentence pitch (e.g. “An AI student–developer copilot that remembers your work, talks naturally, and nudges you to finish things”) and link to “Problems we solve” (Section 0 above) or a short list.
- **Quick start** – Install deps, set `GEMINI_API_KEY`, run `python app.py` or `docker compose up`.
- **Configuration** – Table of env vars (same as in section 1).
- **Run with Docker** – Build, run, env vars, port mapping.
- **API** – Health, version, backup/restore (and later reminders) endpoints.
- **Backup** – How to export and import data.
- **Optional:** Database location (`FRIDAY_DB_PATH`), schema overview (link to this plan or a short summary).

Keep this file as the single source of truth; when you implement, tick the checkboxes and add short “Done: …” notes under each section if helpful.
