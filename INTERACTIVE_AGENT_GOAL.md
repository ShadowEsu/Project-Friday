# Friday → Interactive Agent Goal Plan (Jarvis-style)

## 0. The goal (what “done” looks like)

You want a **fully interactive, voice-first agent** that feels like a local “system” you can talk to.

**Core experience**
- Speak naturally and **interrupt/overlap** TTS (you can talk over it).
- “Shortcut words” (open/launch/show/search/tell me/do it/try X) are recognized reliably.
- The agent has a **high conversation rate**: fast acknowledgements, short answers by default, quick follow-ups when needed.

**Power actions**
- Opens and navigates everything easily:
  - local **folders & files**
  - **online searches** on specific topics
  - **your apps** on the laptop
  - common websites (Google, Wikipedia, GitHub, StackOverflow, YouTube, docs, etc.)
- Can open specific searches like:
  - “search web for `…` about `…`”
  - “open GitHub search for `…`”
  - “open Wikipedia on `…`”
- Can open “everything in a routine”:
  - one spoken routine command triggers a set of opens/searches/timers/tasks.

**Automation**
- Runs in the background as its own system process (launchd-style).
- Can optionally **type by itself** (fill forms / paste drafts) in a safe “assist mode.”
- “Changes to what I tell it”:
  - user speaks corrections (“no, open the other thing”, “redo that query”, “make it shorter”)
  - assistant updates the current plan/session rather than starting over.

**Code constraints**
- Keep the code **easy to read** and mostly Python.
- Prefer adding **small, focused modules** only when readability requires it.
- Avoid giant frameworks; keep the action router/tool layer clean.

---

## 1. Product components (architecture map)

Implement as small layers:

### 1.1 Voice loop (low latency + interruptible)
- The voice pipeline runs continuously while “armed.”
- Separate concerns:
  - STT capture (microphone → text)
  - intent routing (shortcut rules + AI fallback)
  - TTS playback (assistant speech)
  - tool execution (open/search/type/timers)
- Add **interruptibility**:
  - TTS runs in its own thread/process handle.
  - If new speech is detected while speaking, stop/cancel current TTS and switch back to STT.

### 1.2 Command router (deterministic first, AI fallback second)
Use a two-stage resolver:
1. **Rule/shortcut matcher** (fast):
   - pattern-based for “open/search/launch/show”
   - app names & website shortcuts
   - search phrases (“search …”)
2. **AI tool chooser** (only when needed):
   - AI returns a structured JSON “plan”:
     - what tool to run
     - parameters
     - optional “confirm” message if ambiguous

This keeps responsiveness high and makes behavior predictable.

### 1.3 Tool layer (actions the agent can take)
Create a single tool registry (a dictionary) mapping tool names → Python functions:
- `open_app(app_name)`
- `open_url(url)`
- `open_in_chrome(url)`
- `google_search(query)`
- `site_search(site, query)` (Wikipedia/GitHub/StackOverflow/etc.)
- `open_folder(path_or_alias)`
- `open_file_search(query)` (Downloads/Documents/Desktop)
- `open_recent(label)` (optional, once “recent_opens” exists)
- `run_routine(routine_name)` (sequence of above)
- `start_timer(duration, label)`
- `type_text(text, mode)` (optional assist mode)

Every tool returns:
- success boolean
- user-facing status text
- optional “result” object (URL opened, file found, etc.)

### 1.4 Memory + session state
Split memory into:
- **Personal memory** (long-term preferences)
- **Task memory** (unfinished work, follow-ups)
- **Short-term context** (current topic, last action, “what you were doing”)

Store in SQLite for long-term durability.

For speed:
- only include a **trimmed memory snapshot** in the model prompt
- include only **the last N relevant items** for the current request

### 1.5 UI/dashboard (not “pretty,” but usable)
The HTML UI can be ugly at first; what matters:
- show current mode: listening/processing/speaking
- show the last user transcript + assistant reply
- show current “routine plan” and “selected target” (when ambiguous)
- eventually show reminders/tasks (Today/Upcoming/Overdue)

---

## 2. Interaction design (what to say, how to listen)

### 2.1 Shortcut words / triggers
Support multiple phrasings for the same intent:
- open / launch / show → open something
- search / search for / google search → open a search
- “find” can map to file search or web search depending on context
- “routine” triggers a pre-defined set of actions

Examples:
- “open whatsapp”
- “launch spotify”
- “open chatgpt”
- “search best laptop for coding”
- “open github search for sqlite migration”

### 2.2 Conversation rules (default tone and length)
- Default response style: short and helpful.
- For simple questions: 1 sentence or short directive.
- If ambiguous:
  - ask one clarifying question
  - do not execute tools until resolved

### 2.3 Talking over the assistant
Define behavior:
- When the assistant is speaking and you say something:
  - stop/cancel speech
  - treat your new words as the new command

This is critical to “feels interactive.”

---

## 3. Implementation roadmap (step-by-step)

### Phase 1 — Latency + interruptibility (the “feel”)
1. Move TTS to a cancellable thread/process (store PID/handle).
2. Detect speech while speaking; cancel TTS; resume STT immediately.
3. Add generation speed knobs:
   - lower max tokens
   - trim memory prompt
   - use a faster Gemini model id (configurable)
4. Ensure memory extraction does not block chat replies:
   - run memory update in background thread

Deliverable: agent responds faster and can be interrupted mid-sentence.

### Phase 2 — Expand tool coverage (open + search + shortcuts)
1. Extend website shortcuts (Wikipedia/GitHub/StackOverflow/etc.).
2. Add “site_search(site, query)” with consistent URL encoding.
3. Add app launching for more apps on your Mac.
4. Create `routine` command:
   - “routine start coding” opens the set you define
   - allow “cancel routine” / “rerun routine with X”

Deliverable: one sentence can open what you need.

### Phase 3 — Background service + typed input/assist mode (optional but planned)
1. Run as background service:
   - macOS launchd plist
   - start/stop endpoints still work
2. Add “type by itself” assist mode:
   - safe modes only:
     - copy-to-clipboard + paste (no random key spam)
     - or AppleScript to paste into focused app
   - require an explicit command like “type this” or “draft and type”

Deliverable: assistant can fill drafts with explicit consent.

### Phase 4 — Proactive reminders + dashboard (from spec)
1. SQLite reminders tables + scheduler loop.
2. Dashboard UI sections (Today/Upcoming/Overdue).
3. Proactive voice:
   - at reminder time, speak and optionally focus the next step.

Deliverable: reminders that actually get you to finish.

### Phase 5 — “Smart agent planning” (AI tool chooser)
1. Replace the ad-hoc “resolve_open_intent” with a generalized “plan” schema:
   - AI returns a list of tool actions
   - tools execute sequentially
2. Add “confirmation” when low confidence.
3. Keep tool execution deterministic and logged.

Deliverable: agent can navigate multi-step tasks reliably.

---

## 4. “No too many files” rule

Prefer:
- keep the router/tool registry in `app.py` initially
- add a small `db.py` if needed

Only add extra Python files if:
- the code becomes unreadable
- a file is large enough that you keep losing the mental model

---

## 5. Agent prompt you can use (copy/paste)

You can paste this into a coding agent to implement the goal.

### 5.1 Agent role
You are a coding agent building an interactive voice assistant for a Mac developer.

### 5.2 Objective
- Implement a Jarvis-style interactive agent based on the plan in `INTERACTIVE_AGENT_GOAL.md`.
- Focus on: interruptibility, low-latency responses, and robust shortcuts for opening/searching apps + websites.
- Keep code easy to read and mostly within Python; avoid adding too many files.

### 5.3 Hard constraints
- Do not add secrets to source code.
- Keep behavior deterministic when shortcuts match.
- When AI is used, make it return structured JSON that maps to tool calls.
- Ensure tools are cancellable/interruptible where relevant (especially TTS).

### 5.4 Implementation order (required)
1. Interruptible TTS + faster STT end-of-utterance (latency feel).
2. Shortcut router improvements + tool registry for open/search/app actions.
3. Routine command support.
4. Optional: type-by-itself assist mode (safe only).
5. Only after 1–4, proceed to proactive reminders/dashboard.

### 5.5 Output requirements
- After each change: explain what you changed and how to test it manually.
- Keep code readable; use small helper functions and clear names.

### 5.6 Test plan (manual)
- Speak: “open whatsapp” → should launch quickly.
- Speak: “search for <query>” → should open Google in Chrome quickly.
- While it’s speaking, say “no open something else” → assistant should stop talking and act on the new command.
- Try “routine <name>” → opens all expected targets in order.

