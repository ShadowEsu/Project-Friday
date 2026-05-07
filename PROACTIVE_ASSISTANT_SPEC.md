# Friday – Proactive assistant spec

**Pitch:** An AI student–developer copilot that talks to you, remembers your work, and reminds you to actually finish things.

This doc is the feature list, UI layout, and backend logic for reminders, memory layers, and voice-first follow-up conversation. Implement after the foundation in `PLAN.md` (env, Docker, SQLite, backup).

**Foundation status:** Phase A items 1–5 in `PLAN.md` are implemented in the repo (env + dotenv, health/version, Docker, `db.py` + SQLite memory/messages, backup/restore API). Next up: Phase A §6 (smarter AI) and then this spec’s MVP (reminders, dashboard, proactive TTS).

---

## 1. Feature list (MVP)

### Voice
- [x] Voice input (existing).
- [x] Voice reply / TTS (existing).
- [ ] **Proactive voice:** assistant can speak without user speaking first (e.g. at reminder time).

### Reminders
- [ ] **One-off:** “Remind me my physics homework is due Tuesday 11:59.”
- [ ] **Time-based:** “At 7 PM tell me to finish the login page.”
- [ ] **Conditional / follow-up:** “If I haven’t pushed to GitHub by tonight, remind me.”
- [ ] **Relative:** “In 30 minutes tell me to get off YouTube and start studying.”
- [ ] **Context:** “Tomorrow morning remind me what bugs I was fixing.”
- [ ] **Recurring:** “Every weekday at 9 AM ask what my top 3 tasks are.”
- [ ] **Natural delivery:** reminder is spoken as a short sentence (e.g. “You wanted to finish the auth flow tonight — want to work on that now?”) not “Reminder triggered.”

### Memory (3 layers)
- [ ] **Short-term:** current conversation topic and last few exchanges (for “remind me about the project” → “Which project?”).
- [ ] **Task memory:** reminders, deadlines, unfinished work, “remind me later” items.
- [ ] **Personal memory:** preferences, habits, classes, projects (existing memory table, keep and extend).

### Conversation behavior
- [ ] **Clarifying follow-up:** if user is vague (“remind me about the project”), AI asks one short question (“Which project?”) and continues from the answer.
- [ ] **Morning check-in (optional):** “What are your top 3 tasks today?” (triggered by time or command).
- [ ] **Focus coach (optional):** “You’ve been switching a lot — want to lock in for 25 minutes?”
- [ ] **Deadline warning:** “That assignment is due tomorrow. Want me to break it into steps?”
- [ ] **Progress follow-up:** “Did you finish the API route, or should I remind you later?”
- [ ] **Memory recall:** “Last time you said the bug was in auth middleware.”

### Quick actions (optional for MVP)
- [ ] Open file / repo (existing “open” behavior).
- [ ] Start timer (e.g. 25 min focus).
- [ ] Create note (store in task memory or DB).

### Dashboard (web UI)
- [ ] **Today:** reminders and tasks due today.
- [ ] **Upcoming:** next 7 days (or configurable window).
- [ ] **Overdue:** past-due items.
- [ ] Optional: list of recent reminders and “snooze” / “done.”

---

## 2. UI layout

### Current layout (keep)
- Center: orb (tap to start/stop listening).
- Right: chat panel (user + AI messages).

### Add: reminder / task dashboard

**Placement options (pick one for MVP):**

- **A. Left panel (Jarvis-style):** Collapsible or always-visible panel on the left with:
  - **Today** – list of reminders/tasks for today; time + short label; optional “Snooze” / “Done.”
  - **Upcoming** – next few days, same format.
  - **Overdue** – past-due, highlighted (e.g. red or bold).
- **B. Below chat:** Same three sections as horizontal or vertical blocks under the chat.
- **C. Separate tab/page:** “Chat” vs “Reminders” with a simple tab or link.

**Recommended for MVP:** A (left panel) so the orb stays center and chat right; reminders are visible without leaving the main view.

### Dashboard content (per item)
- **Time** (e.g. “7:00 PM” or “In 30 min” / “Tue 11:59 PM”).
- **Label** (e.g. “Finish login page”, “Physics homework due”).
- **Type** (optional badge: “Deadline”, “Reminder”, “Recurring”).
- **Actions:** “Snooze” (e.g. +15 min, +1 hour), “Done” (mark complete, remove from list).

### Proactive voice
- When a reminder fires, play TTS in the same way as current AI replies (reuse `speak()`).
- Optionally show the reminder text in the chat panel as an “AI” message so the user sees what was said.
- No need for a separate “alarm” UI for MVP; voice + chat is enough.

### Clarifying follow-up in chat
- No layout change: AI reply is a question (“Which project?”). User answers by voice (or text if you add it). Next turn uses short-term memory so the AI knows “the project” = “portfolio” (or whatever was said).

---

## 3. Backend logic

### 3.1 Data model (SQLite)

**Existing (from PLAN.md):**
- `memory` – key/value (personal memory).
- `conversations` – session.
- `messages` – chat history.

**New tables:**

**`reminders`**
- `id` (INTEGER PK).
- `session_id` (TEXT, optional; for multi-user later).
- `label` (TEXT) – e.g. “Finish login page”, “Physics homework due”.
- `remind_at` (TEXT ISO or INTEGER Unix) – when to fire.
- `kind` (TEXT) – `one_off` | `recurring` | `conditional` | `context`.
- `recurrence` (TEXT, nullable) – e.g. `weekdays`, `daily`, `weekly`; or JSON for “weekdays 9 AM”.
- `condition` (TEXT, nullable) – for conditional: e.g. “if not pushed to GitHub”; store as short string or JSON.
- `context_ref` (TEXT, nullable) – e.g. “what bugs I was fixing” or link to a message_id.
- `created_at`, `updated_at`.
- `status` (TEXT) – `pending` | `fired` | `snoozed` | `cancelled`.
- `snoozed_until` (TEXT/INTEGER, nullable).

**`task_memory`** (or extend `memory` with a type)
- For “unfinished work”, “remind me later”, “top 3 tasks”.
- Either: new table `task_memory` with `key`, `value`, `category` (e.g. `deadline`, `todo`, `follow_up`), `due_at`, `created_at`.
- Or: use `memory` with keys like `task:deadline:physics` and store JSON value `{ "due": "...", "label": "..." }`. Pick one and stick to it.

**`short_term_context`** (optional; or derive from `messages`)
- Option A: Last N rows of `messages` for current conversation = short-term.
- Option B: Separate table with a single “current topic” and “last_intent” row per session, updated each turn. Prefer A for MVP.

### 3.2 Reminder lifecycle

**Create reminder (from voice or text):**
1. User says: “Remind me to finish my portfolio tonight.”
2. **NLU / AI:** Extract intent: create_reminder, label = “finish my portfolio”, time = “tonight” (vague).
3. **Clarifying follow-up:** AI replies: “What time tonight?” (store in short-term that we’re in “reminder creation” and the label is “finish my portfolio”).
4. User says: “8.”
5. **Resolve time:** “8” + “tonight” → 8:00 PM today (or tomorrow if “tonight” is past). Store in `reminders` with `remind_at`, `label`, `kind=one_off`, `status=pending`.
6. **Confirm:** AI says: “I’ll remind you at 8 PM to finish your portfolio.”

**Fire reminder (background job):**
1. A **scheduler** (see below) runs every minute (or 30 s). Query: `reminders WHERE status = 'pending' AND remind_at <= NOW()`.
2. For each row: build a natural sentence (template or small AI call): “You planned to finish your portfolio. Want to start a 25-minute focus session?”
3. Call `speak()` with that sentence (and optionally append to chat).
4. Update `status` to `fired` (or `snoozed` if user snoozes). If recurring, compute next `remind_at` and insert new row or update.

**Snooze / Done (API):**
- `POST /api/reminders/<id>/snooze` – body `{ "minutes": 15 }` → set `snoozed_until`, `status = snoozed`.
- `POST /api/reminders/<id>/done` → set `status = fired` or `cancelled` so it won’t fire again.

### 3.3 Scheduler (how reminders actually run)

**Option A – In-process loop (simplest for MVP):**
- One background thread started with the app (or with the first user session). Loop: every 60 s, query pending reminders, fire those due, speak, update DB. No extra process.

**Option B – APScheduler:**
- Use `flask-apscheduler` or `apscheduler`: add a cron/job that runs every minute and does the same: query, fire, speak, update. Fits Flask app lifecycle.

**Option C – Separate worker (later):**
- Celery or a small script that reads from DB and calls an internal HTTP endpoint to “fire” a reminder (app then does TTS). Overkill for MVP.

**Recommendation:** A or B. Same process as Flask so `speak()` and Socket.IO are available; no extra infra.

**Proactive voice detail:** When the scheduler fires a reminder, it must call the same TTS path the chat uses. If the user has the browser open, you can also emit a Socket.IO event (e.g. `reminder_fired`, payload `{ id, label, message }`) so the UI can show it in chat and/or highlight the dashboard.

### 3.4 Natural language → reminder (NLU)

**Option 1 – AI parses everything:**
- User: “Remind me my physics homework is due Tuesday at 11:59.”
- Send to Groq (or a small prompt): “Extract reminder. Return JSON: { \"label\": \"...\", \"due\": \"...\", \"kind\": \"deadline\" }.” Then resolve “Tuesday 11:59” to a datetime (use a library or heuristics). Insert into `reminders`.

**Option 2 – Hybrid:**
- Keywords: “remind me”, “at 7 PM”, “in 30 minutes”, “every weekday 9 AM”. Use regex or simple rules to detect type; AI only for the rest (label, “which project?”).
- Time parsing: use `dateparser` or similar to get `remind_at` from “Tuesday 11:59”, “7 PM”, “in 30 minutes”.

**Recurring:**
- Store `recurrence` (e.g. `weekdays`, `9:00`) and on each run of the scheduler, if `kind=recurring` and “next” occurrence is due, fire and then set next `remind_at`.

**Conditional (“if I haven’t pushed by tonight”):**
- Store as reminder with `condition` text and `remind_at` = end of “tonight”. When it fires, you can optionally check something (e.g. “has user pushed?”) via a simple heuristic or API; if not, speak the reminder. Full implementation can be “remind at 11 PM” and the message says “If you still haven’t pushed to GitHub, now’s the time.” MVP can skip real “check if pushed.”

### 3.5 Three memory layers in code

**Short-term:**
- Last N `messages` (e.g. 10) for the current `conversation_id`. When building the next AI request, include these so the model sees “User said: remind me about the project” → “AI: Which project?” → “User: the portfolio” and can resolve “the project” = “the portfolio”.

**Task memory:**
- `reminders` table + optional `task_memory` (or key prefix in `memory`). When generating reminder text or doing follow-up (“Did you finish the API route?”), read tasks/due items and inject into system or context.

**Personal memory:**
- Existing `memory` table: name, classes, projects, preferences. Already passed to the model; keep doing that.

**Flow example:**
- User: “Remind me to finish my portfolio tonight.”
- System message (or context) includes: personal memory + last 5 messages (short-term) + “You are helping create a reminder; if time is vague, ask one short question.”
- Model replies: “What time tonight?”
- User: “8.”
- Short-term now has “reminder label = finish my portfolio” and “user said 8”. Resolve “8” + “tonight” → 20:00 today; insert `reminders`; reply: “I’ll remind you at 8 PM to finish your portfolio.”

### 3.6 Clarifying follow-up (vague input)

- If user says “remind me about the project” and there are multiple projects in memory or recent messages, the model should reply with one question: “Which project?” 
- Implementation: in the system prompt, add a line like “If the user’s request is ambiguous (e.g. ‘remind me about the project’), ask exactly one short clarifying question; do not guess.”
- Rely on short-term memory so the next message (“the portfolio”) is interpreted in context.

### 3.7 Talk patterns (morning check-in, focus coach, etc.)

**Morning check-in:**
- Either a recurring reminder “Every day at 9 AM” with label “Morning check-in” and a canned or AI-generated prompt: “What are your top 3 tasks today?” Or a dedicated “type” that the scheduler treats specially and speaks that sentence.
- Response from user can be stored in task_memory (“top 3 tasks: 1. … 2. … 3. …”) and used later for “Progress follow-up” or “Did you finish …?”

**Focus coach:**
- Heuristic: track recent “open” or “message” events; if many in short time, could trigger a reminder “You’ve been switching a lot — want to lock in for 25 minutes?” (or a manual “Start focus session” command that starts a 25 min timer and speaks at the end).

**Deadline warning:**
- When a reminder’s `label` or linked task looks like a deadline (e.g. “physics homework due Tuesday”), the day before you can fire an extra reminder: “That assignment is due tomorrow. Want me to break it into steps?” (optional; can be a second reminder row or a “day before” rule).

**Progress follow-up:**
- From task_memory or reminders: “Did you finish the API route?” – can be a one-off reminder created when user said “remind me to finish the API route by tonight”; at fire time, the spoken message is that question.

Implementation: store enough in `reminders.label` or task_memory so the scheduler (or a small template) can build that sentence, or call the model once to generate it from context.

### 3.8 API endpoints (summary)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/reminders` | List reminders (query: `?status=pending&from=...&to=...` for Today/Upcoming/Overdue). |
| POST | `/api/reminders` | Create reminder (body: label, remind_at, kind, recurrence, etc.). |
| PATCH | `/api/reminders/<id>` | Update (e.g. snoozed_until, status). |
| POST | `/api/reminders/<id>/snooze` | Snooze (body: minutes or until time). |
| POST | `/api/reminders/<id>/done` | Mark done/cancelled. |

Dashboard and “proactive” voice both use these; the scheduler reads from DB and updates status after firing.

---

## 4. Implementation order (suggested)

1. **SQLite reminder tables** – Add `reminders` (and optional `task_memory`) in `db.py`; migrations.
2. **Create reminder from voice** – In `run_assistant`, detect “remind me …” (or use AI intent); parse time; if vague, one clarifying turn; then insert and confirm.
3. **Scheduler** – In-process or APScheduler; every 1 min query pending, fire due reminders (TTS + optional Socket.IO), update status.
4. **Dashboard UI** – Today / Upcoming / Overdue lists; Snooze / Done buttons calling the API.
5. **Short-term memory** – Pass last N messages into the model for every turn; add “ask one clarifying question if vague” to system prompt.
6. **Task memory** – Store “remind me later”, “top 3 tasks”, unfinished items; feed into context when generating reminder text or follow-up.
7. **Recurring reminders** – Implement next-occurrence computation and reschedule.
8. **Conditional / context reminders** – “If not pushed by tonight”, “remind me what bugs” (store context_ref, at fire time optionally fetch and include in message).
9. **Morning check-in, focus coach, deadline warning** – Use existing reminder + task memory + templates or one AI call at fire time.

---

## 5. MVP scope (publishable)

**In scope for first public version:**
- Voice in + voice out (existing).
- Create one-off and time-based reminders by natural language.
- Clarifying question when time or target is vague.
- Dashboard: Today, Upcoming, Overdue; Snooze, Done.
- Proactive TTS when reminder fires.
- Three layers: short-term (last N messages), task (reminders + optional todos), personal (existing memory).

**Defer to v2:**
- Recurring and conditional reminders (can design DB now, implement later).
- “Check if pushed to GitHub” and similar integrations.
- Full focus timer with 25 min block (can add “start 25 min timer” as a quick action later).

This keeps the pitch: “An AI student–developer copilot that talks to you, remembers your work, and reminds you to actually finish things,” without scope creep.

Use this spec together with `PLAN.md`: PLAN = infra and storage foundation; this doc = proactive behavior, reminders, and dashboard. Implement PLAN first, then this.
