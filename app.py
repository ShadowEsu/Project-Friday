# =============================================================================
# FRIDAY - Voice AI Assistant
# =============================================================================
# Structure:
#   1. Imports & Config     - Libraries and settings
#   2. Open/File Helpers    - open_url, open_in_chrome, open_mac_app, open_path, search_and_open_file, try_google_search, try_open_app_or_web_shortcut
#   3. Site Search Config   - Add new "open X and search Y" sites here
#   4. AI Helpers           - resolve_open_intent, update_memory
#   5. Voice Helpers        - listen, speak
#   6. Main Loop            - run_assistant
#   7. Flask Routes         - HTTP endpoints
# =============================================================================

# Run: python app.py  
# output GEMINI_API_KEY="AIzaSyBkrFBSuLdcKfMUANjT1r4ldFP1eZcTybw"
#cd /Users/prestonjaysusanto/Desktop/Project-Friday
#source .venv/bin/activate
#python app.py
import json
import os
import re
import subprocess
import threading
import traceback
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from typing import Optional

import speech_recognition as sr
import db as friday_db
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request
from flask_socketio import SocketIO
from google import genai
from google.genai import types

load_dotenv()

# -----------------------------------------------------------------------------
# 1. IMPORTS & CONFIG
# -----------------------------------------------------------------------------

VERSION = "0.1.0"
FRIDAY_HOST = os.environ.get("FRIDAY_HOST", "0.0.0.0")
FRIDAY_PORT = int(os.environ.get("FRIDAY_PORT", "5001"))
FRIDAY_DEBUG = os.environ.get("FRIDAY_DEBUG", "true").lower() in ("1", "true", "yes")

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

# Allow requests from any origin (needed if using Live Server or different port)
@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    return response

# Gemini (Google AI Studio): set GEMINI_API_KEY before first chat. Optional: GEMINI_MODEL (default below).
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
_gemini_client: Optional[genai.Client] = None


def _get_gemini_client() -> genai.Client:
    global _gemini_client
    if _gemini_client is None:
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Add it to your environment or .env file (see .env.example)."
            )
        _gemini_client = genai.Client(api_key=key)
    return _gemini_client


def _float_env(key: str, default: float) -> float:
    try:
        return float(os.environ.get(key, str(default)))
    except (TypeError, ValueError):
        return default


def _int_env(key: str, default: int) -> int:
    try:
        return int(os.environ.get(key, str(default)))
    except (TypeError, ValueError):
        return default


# Latency tuning (see .env.example). Lower pause = faster “end of sentence” detection; may clip pauses.
ear = sr.Recognizer()
ear.pause_threshold = _float_env("FRIDAY_PAUSE_THRESHOLD", 0.5)
ear.energy_threshold = _int_env("FRIDAY_ENERGY_THRESHOLD", 300)
ear.dynamic_energy_threshold = True

# Prompt / generation size (smaller → fewer tokens → faster API)
MEMORY_PROMPT_CHARS = _int_env("FRIDAY_MEMORY_PROMPT_CHARS", 4500)
CHAT_MAX_OUTPUT_TOKENS = _int_env("FRIDAY_CHAT_MAX_TOKENS", 160)

# Mic listen phase (shorter ambient sample + timeouts = snappier capture)
FRIDAY_AMBIENT_SEC = _float_env("FRIDAY_AMBIENT_SEC", 0.08)
FRIDAY_LISTEN_TIMEOUT = _int_env("FRIDAY_LISTEN_TIMEOUT", 4)
FRIDAY_PHRASE_TIME_LIMIT = _int_env("FRIDAY_PHRASE_TIME_LIMIT", 12)

# Global state
listening = False
speaking = False
_tts_process: Optional[subprocess.Popen] = None
MEMORY_FILE = os.environ.get("FRIDAY_MEMORY_PATH", "memory.json")
friday_db.get_conn()
memory = friday_db.load_memory_dict(friday_db.get_conn())
_memory_lock = threading.Lock()
_conversation_id: Optional[int] = None


def _get_conversation_id() -> int:
    global _conversation_id
    if _conversation_id is None:
        _conversation_id = friday_db.get_or_create_default_conversation(friday_db.get_conn())
    return _conversation_id


# -----------------------------------------------------------------------------
# 2. TOOL REGISTRY & HELPERS
# -----------------------------------------------------------------------------

def open_url(url: str) -> bool:
    """Open a URL in the default browser. Returns True if successful."""
    if not url.startswith(("http://", "https://")):
        return False
    return webbrowser.open_new_tab(url)


def open_in_chrome(url: str) -> bool:
    """Open a URL in Google Chrome (macOS). Falls back to the default browser if Chrome is unavailable."""
    if not url.startswith(("http://", "https://")):
        return False
    try:
        subprocess.Popen(["open", "-a", "Google Chrome", url])
        return True
    except Exception as e:
        print(f"[open_in_chrome error] {e}")
        return webbrowser.open_new_tab(url)


def open_path(path: str) -> bool:
    """Open a file or folder on macOS (uses 'open' command)."""
    try:
        subprocess.Popen(["open", path])
        return True
    except Exception as e:
        print(f"[open_path error] {e}")
        return False


def open_mac_app(app_name: str) -> bool:
    """Launch a macOS application by name (as shown in /Applications or Spotlight)."""
    try:
        subprocess.Popen(["open", "-a", app_name])
        return True
    except Exception as e:
        print(f"[open_mac_app error] {e}")
        return False


def open_folder(path_or_alias: str) -> bool:
    """Open a folder by path or common alias."""
    HOME = os.path.expanduser("~")
    FOLDER_ALIASES = {
        "downloads": f"{HOME}/Downloads",
        "download": f"{HOME}/Downloads",
        "project friday": f"{HOME}/Downloads/Project Friday",
        "documents": f"{HOME}/Documents",
        "desktop": f"{HOME}/Desktop",
    }
    path = FOLDER_ALIASES.get(path_or_alias.lower(), path_or_alias)
    if os.path.isdir(path):
        return open_path(path)
    return False


def google_search(query: str) -> bool:
    """Open google.com search for the query."""
    url = f"https://www.google.com/search?q={urllib.parse.quote_plus(query)}"
    return open_in_chrome(url)


def site_search(site: str, query: str) -> bool:
    """Search a specific site (youtube, github, etc.) for a query."""
    for s in SITE_SEARCHES:
        if s["keyword"] == site.lower():
            url = s["url_template"].format(q=urllib.parse.quote_plus(query))
            return open_url(url)
    return False


def type_text(text: str, execute: bool = False) -> bool:
    """Type text using AppleScript (macOS). If execute=True, presses Enter."""
    safe_text = text.replace('"', '\\"')
    script = f'tell application "System Events" to keystroke "{safe_text}"'
    if execute:
        script += '\ntell application "System Events" to key code 36' # 36 is Enter

    try:
        subprocess.run(["osascript", "-e", script], check=True)
        return True
    except Exception as e:
        print(f"[type_text error] {e}")
        return False


def create_reminder(label: str, remind_at_iso: str, kind: str = "one_off") -> bool:
    """Create a new reminder in the database."""
    try:
        conn = friday_db.get_conn()
        friday_db.add_reminder(conn, label, remind_at_iso, kind)
        socketio.emit("reminders_update")
        return True
    except Exception as e:
        print(f"[create_reminder error] {e}")
        return False


def start_timer(duration_str: str, label: str = "Timer") -> bool:
    """Start a timer for a given duration (e.g., '25 minutes')."""
    # Simple parser for "N minutes" or "N seconds"
    m = re.search(r"(\d+)\s*(minute|min|second|sec)", duration_str.lower())
    if not m:
        return False

    amount = int(m.group(1))
    unit = m.group(2)

    seconds = amount * 60 if unit.startswith("min") else amount

    def _timer():
        import time
        time.sleep(seconds)
        msg = f"Timer '{label}' finished!"
        print(msg)
        socketio.emit("message", {"who": "ai", "text": msg})
        speak(msg)

    threading.Thread(target=_timer, daemon=True).start()
    return True


def run_routine(routine_name: str) -> tuple[bool, str]:
    """Execute a sequence of tool calls defined for a routine."""
    # Pre-defined routines for MVP. Later these could be in DB.
    ROUTINES = {
        "start coding": [
            {"tool": "open_mac_app", "args": ["Visual Studio Code"]},
            {"tool": "open_url", "args": ["https://github.com"]},
            {"tool": "open_url", "args": ["https://claude.ai"]},
        ],
        "morning": [
            {"tool": "open_url", "args": ["https://calendar.google.com"]},
            {"tool": "open_url", "args": ["https://mail.google.com"]},
        ]
    }

    steps = ROUTINES.get(routine_name.lower())
    if not steps:
        return False, f"I don't know the routine '{routine_name}'."

    results = []
    for step in steps:
        tool_name = step.get("tool")
        args = step.get("args", [])
        if tool_name in TOOL_REGISTRY:
            ok = TOOL_REGISTRY[tool_name](*args)
            results.append(ok)

    return any(results), f"I started your {routine_name} routine."


def search_and_open_file(query: str) -> tuple[bool, str]:
    """
    Search Downloads, Documents, Desktop for files matching the query.
    Returns (success, message) - e.g. (True, "Opened report.pdf") or (False, "I couldn't find...").
    """
    HOME = os.path.expanduser("~")
    folders = [
        (f"{HOME}/Downloads", "Downloads"),
        (f"{HOME}/Documents", "Documents"),
        (f"{HOME}/Desktop", "Desktop"),
    ]
    terms = [t for t in query.lower().split() if len(t) > 1]
    if not terms:
        return False, "No search terms."

    matches = []
    for folder_path, _ in folders:
        if not os.path.isdir(folder_path):
            continue
        try:
            for name in os.listdir(folder_path):
                path = os.path.join(folder_path, name)
                name_lower = name.lower()
                if os.path.isfile(path) or os.path.isdir(path):
                    if any(t in name_lower for t in terms):
                        matches.append((path, name))
        except PermissionError:
            continue

    if not matches:
        return False, f"I couldn't find anything matching '{query}' in Downloads, Documents, or Desktop."
    path, name = matches[0]
    return (True, f"Opened {name}.") if open_path(path) else (False, "Could not open that file.")


TOOL_REGISTRY = {
    "open_url": open_url,
    "open_in_chrome": open_in_chrome,
    "open_mac_app": open_mac_app,
    "open_path": open_path,
    "open_folder": open_folder,
    "google_search": google_search,
    "site_search": site_search,
    "run_routine": run_routine,
    "search_and_open_file": search_and_open_file,
    "start_timer": start_timer,
    "type_text": type_text,
    "create_reminder": create_reminder,
}


# -----------------------------------------------------------------------------
# 3. SITE SEARCH CONFIG
# -----------------------------------------------------------------------------
# Add new "open X and search Y" sites here. Each entry:
#   - keyword: word that must appear in the user's phrase (e.g. "youtube")
#   - url_template: use {q} for the search query (will be URL-encoded)
#   - reply_name: short name for the reply message
#
# Example: "open youtube and search cats" -> opens YouTube search for "cats"

SITE_SEARCHES = [
    {
        "keyword": "youtube",
        "url_template": "https://www.youtube.com/results?search_query={q}",
        "reply_name": "YouTube",
    },
    {
        "keyword": "github",
        "url_template": "https://github.com/search?q={q}",
        "reply_name": "GitHub",
    },
    {
        "keyword": "linkedin",
        "url_template": "https://www.linkedin.com/search/results/people/?keywords={q}",
        "reply_name": "LinkedIn",
    },
    {
        "keyword": "google",
        "url_template": "https://www.google.com/search?q={q}",
        "reply_name": "Google",
    },
    {
        "keyword": "new york times",
        "url_template": "https://www.nytimes.com/search?query={q}",
        "reply_name": "New York Times",
    },
]


def try_site_search(phrase: str) -> tuple[bool, str]:
    """
    Check if phrase matches "open [site] and search [query]".
    Returns (handled, reply). If handled, caller should speak reply and continue.
    """
    low = phrase.lower()
    if "search" not in low:
        return False, ""

    # Extract query: "search X" or "youtube and search X" -> X
    m = re.search(r"search\s+(.+?)(?:\s+on\s+\w+|$)", low, re.I)
    if not m:
        m = re.search(r"\w+\s+(?:and\s+)?search\s+(.+)", low, re.I)
    query = m.group(1).strip() if m else ""
    if not query:
        return False, ""

    # Find matching site and open
    for site in SITE_SEARCHES:
        if site["keyword"] in low:
            url = site["url_template"].format(q=urllib.parse.quote_plus(query))
            ok = open_url(url)
            return True, f"I opened {site['reply_name']} and searched for '{query}'." if ok else "I couldn't open that."
    return False, ""


def try_google_search(user_input: str) -> tuple[bool, str]:
    """
    Open google.com search in Chrome when the user says:
    'search …', 'search for …', or 'google search …'.
    """
    raw = user_input.strip()
    low = raw.lower()
    query = None
    if low.startswith("search for "):
        query = raw[len("search for ") :].strip()
    elif low.startswith("google search "):
        query = raw[len("google search ") :].strip()
    elif low.startswith("search "):
        query = raw[len("search ") :].strip()
    if not query:
        return False, ""
    url = f"https://www.google.com/search?q={urllib.parse.quote_plus(query)}"
    ok = open_in_chrome(url)
    msg = (
        f"I opened Google in Chrome and searched for '{query}'."
        if ok
        else "I couldn't open Chrome; try installing Google Chrome or set your default browser."
    )
    return True, msg


# Voice: "open whatsapp", "launch spotify", "show claude" — phrase is the part after open/launch/show.
# kind "app" uses macOS `open -a` (name must match the app in /Applications).
# kind "chrome_url" opens the link in Google Chrome (falls back in open_in_chrome).
APP_AND_WEB_SHORTCUTS: list[dict] = [
    {
        "needles": ("whatsapp", "whats app"),
        "reply_name": "WhatsApp",
        "kind": "app",
        "target": "WhatsApp",
    },
    {
        "needles": ("sortify",),
        "reply_name": "Sortify",
        "kind": "app",
        "target": "Sortify",
    },
    {
        "needles": ("spotify",),
        "reply_name": "Spotify",
        "kind": "app",
        "target": "Spotify",
    },
    {
        "needles": ("chatgpt", "chat gpt"),
        "reply_name": "ChatGPT",
        "kind": "chrome_url",
        "target": "https://chatgpt.com",
    },
    {
        "needles": ("perplexity",),
        "reply_name": "Perplexity",
        "kind": "chrome_url",
        "target": "https://www.perplexity.ai",
    },
    {
        "needles": ("claude",),
        "reply_name": "Claude",
        "kind": "chrome_url",
        "target": "https://claude.ai",
    },
]


def try_open_app_or_web_shortcut(phrase: str) -> tuple[bool, str]:
    """Match named apps (macOS) or AI sites (Chrome) after open/launch/show."""
    if not phrase:
        return False, ""
    low = phrase.lower().strip()
    for entry in APP_AND_WEB_SHORTCUTS:
        if not any(n.lower() in low for n in entry["needles"]):
            continue
        reply_name = entry["reply_name"]
        if entry["kind"] == "app":
            ok = open_mac_app(entry["target"])
        else:
            ok = open_in_chrome(entry["target"])
        if ok:
            return True, f"I opened {reply_name}."
        return True, f"I couldn't open {reply_name}. If it's an app, check the exact name in /Applications or edit APP_AND_WEB_SHORTCUTS in app.py."
    return False, ""


# -----------------------------------------------------------------------------
# 4. AI HELPERS
# -----------------------------------------------------------------------------

def memory_json_for_prompt(mem: dict, budget: Optional[int] = None) -> str:
    """Shrink serialized memory to fit a char budget so Gemini gets less input (faster, cheaper)."""
    b = budget if budget is not None else MEMORY_PROMPT_CHARS
    if not mem:
        return "{}"
    raw = json.dumps(mem, ensure_ascii=False)
    if len(raw) <= b:
        return raw
    slim: dict = {}
    for k in sorted(mem.keys()):
        trial = json.dumps({**slim, k: mem[k]}, ensure_ascii=False)
        if len(trial) <= b:
            slim[k] = mem[k]
    if slim:
        return json.dumps(slim, ensure_ascii=False)
    k = sorted(mem.keys())[0]
    v = mem[k]
    if isinstance(v, str):
        overhead = len(json.dumps({k: "x"}, ensure_ascii=False)) - 1
        room = max(32, b - overhead - 2)
        return json.dumps({k: (v[:room] + ("…" if len(v) > room else ""))}, ensure_ascii=False)
    return json.dumps({k: v}, ensure_ascii=False)


def gemini_generate(
    system_instruction: str,
    user_text: str,
    max_output_tokens: Optional[int] = None,
    temperature: Optional[float] = None,
) -> str:
    """Call Gemini with a system instruction and user text; return plain text."""
    cfg_kwargs: dict = {"system_instruction": system_instruction}
    if max_output_tokens is not None:
        cfg_kwargs["max_output_tokens"] = max_output_tokens
    if temperature is not None:
        cfg_kwargs["temperature"] = temperature
    response = _get_gemini_client().models.generate_content(
        model=GEMINI_MODEL,
        contents=user_text,
        config=types.GenerateContentConfig(**cfg_kwargs),
    )
    return (response.text or "").strip()


def get_assistant_plan(user_input: str, history: Optional[str] = None) -> dict:
    """
    Use AI to resolve user intent into a 'plan' (list of tool calls) and a 'reply'.
    Returns: {"plan": [{"tool": "name", "args": [...]}], "reply": "..."}
    """
    tools_desc = """
    - open_url(url: str): Opens a website.
    - open_in_chrome(url: str): Opens a website in Chrome.
    - open_mac_app(app_name: str): Launches a macOS app (e.g., 'WhatsApp', 'Spotify', 'Visual Studio Code').
    - open_folder(path_or_alias: str): Opens a folder (e.g., 'downloads', 'desktop').
    - google_search(query: str): Searches Google.
    - site_search(site: str, query: str): Searches a site (youtube, github, linkedin, google, new york times).
    - run_routine(routine_name: str): Runs a routine ('start coding', 'morning').
    - search_and_open_file(query: str): Searches and opens a file.
    - start_timer(duration_str: str, label: str): Starts a timer (e.g., '5 minutes').
    - type_text(text: str, execute: bool): Types text into the focused app. Set execute=True to press Enter.
    - create_reminder(label: str, remind_at_iso: str, kind: str): Creates a reminder. 'remind_at_iso' must be ISO 8601 string.
    """

    system_instr = (
        "You are Friday, a helpful and proactive AI assistant for a developer. Your goal is to understand the user's INTENT rather than just keywords.\n"
        f"Available tools:\n{tools_desc}\n"
        "Instructions:\n"
        "1. Map varied phrasing to the correct tool. E.g., 'can you open linkedin for me', 'launch linkedin', and 'open linkedin please' all map to site_search('linkedin', '').\n"
        "2. If the user asks to search for something on a site, use site_search with the query. E.g., 'search python on github' -> site_search('github', 'python').\n"
        "3. If the user says something general like 'I want to code', consider running the 'start coding' routine.\n"
        "4. Return ONLY valid JSON with this schema:\n"
        "{\"plan\": [{\"tool\": \"tool_name\", \"args\": [\"arg1\", ...]}], \"reply\": \"short conversational response\"}\n"
        "5. If no tool is needed, 'plan' should be []. If ambiguous, ask EXACTLY ONE short clarifying question.\n"
        f"Memory: {memory_json_for_prompt(memory)}\n"
        f"Context: {history or 'No recent history.'}\n"
        f"Current Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )

    try:
        raw = gemini_generate(
            system_instr,
            user_input,
            max_output_tokens=400,
            temperature=0,
        )
        if not raw:
            return {"plan": [], "reply": "I didn't receive a response from the AI."}

        # Cleanup markdown if present
        cleaned = raw.strip()
        if "```" in cleaned:
            # Try to extract content between ```json and ```
            m = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL)
            if m:
                cleaned = m.group(1)
            else:
                cleaned = cleaned.removeprefix("```json").removeprefix("```").removesuffix("```")

        return json.loads(cleaned.strip())
    except Exception as e:
        print(f"[get_assistant_plan error] {e}")
        traceback.print_exc()
        return {"plan": [], "reply": "I'm sorry, I encountered an error processing your request."}


def save_memory():
    """Persist memory to SQLite and notify connected clients."""
    friday_db.persist_memory(friday_db.get_conn(), memory)
    socketio.emit("memory_update", memory)


def update_memory(user_input: str):
    """Ask AI to update memory based on user's message (e.g. 'my name is Preston')."""
    with _memory_lock:
        raw = gemini_generate(
            (
                "You manage a memory store. Given the message and current memory, return ONLY JSON: "
                "{\"operations\": [{\"op\":\"add\"|\"update\"|\"delete\", \"key\":\"...\", \"value\":\"...\"}]}\n"
                "Example: user says 'my name is Preston' -> {\"operations\":[{\"op\":\"add\",\"key\":\"name\",\"value\":\"Preston\"}]}\n"
                "If nothing to store, return {\"operations\":[]}\n"
                f"Current memory: {memory_json_for_prompt(memory, budget=min(MEMORY_PROMPT_CHARS, 3200))}"
            ),
            user_input,
            max_output_tokens=256,
            temperature=0,
        )
        try:
            raw = raw.strip()
            raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            for op in json.loads(raw).get("operations", []):
                key = op.get("key")
                if not key:
                    continue
                if op.get("op") in ("add", "update"):
                    memory[key] = op.get("value", "")
                elif op.get("op") == "delete" and key in memory:
                    del memory[key]
            save_memory()
        except Exception as e:
            print(f"[memory error] {e}")


def schedule_memory_update(user_input: str) -> None:
    """Run memory extraction in the background so the chat reply is not blocked."""
    text = user_input.strip()
    if not text:
        return
    low = text.lower()
    trivial = {
        "hi",
        "hey",
        "hello",
        "ok",
        "okay",
        "yeah",
        "yep",
        "no",
        "nope",
        "thanks",
        "thank you",
        "bye",
        "goodbye",
        "stop",
        "cool",
    }
    if low in trivial:
        return
    threading.Thread(target=update_memory, args=(user_input,), daemon=True).start()


# -----------------------------------------------------------------------------
# 5. VOICE HELPERS
# -----------------------------------------------------------------------------

def listen() -> str:
    """Listen to microphone, return transcribed text (uses Google's free API)."""
    with sr.Microphone() as mic:
        ear.adjust_for_ambient_noise(mic, duration=FRIDAY_AMBIENT_SEC)
        audio = ear.listen(
            mic,
            timeout=FRIDAY_LISTEN_TIMEOUT,
            phrase_time_limit=FRIDAY_PHRASE_TIME_LIMIT,
        )
        return ear.recognize_google(audio)


def stop_speech():
    """Stop the current TTS process if it's running."""
    global _tts_process, speaking
    if _tts_process and _tts_process.poll() is None:
        _tts_process.terminate()
        _tts_process.wait()  # Ensure it's fully cleaned up
    _tts_process = None
    speaking = False


def speak(text: str):
    """Speak text using macOS 'say' command. Non-blocking and cancellable."""
    global speaking, _tts_process
    stop_speech()

    speaking = True
    _tts_process = subprocess.Popen(["say", "-r", "240", text])

    def _wait():
        global speaking
        if _tts_process:
            _tts_process.wait()
        speaking = False

    threading.Thread(target=_wait, daemon=True).start()


# -----------------------------------------------------------------------------
# 6. SCHEDULER & BACKGROUND TASKS
# -----------------------------------------------------------------------------

def reminder_scheduler():
    """Background thread to check for due reminders."""
    import time
    while True:
        try:
            conn = friday_db.get_conn()
            now = datetime.now(timezone.utc).isoformat()
            reminders = friday_db.list_reminders(conn, status="pending")
            for r in reminders:
                if r["remind_at"] <= now:
                    msg = f"Reminder: {r['label']}"
                    print(f"[SCHEDULER] Firing: {msg}")
                    socketio.emit("message", {"who": "ai", "text": msg})
                    socketio.emit("reminder_fired", r)
                    speak(msg)
                    friday_db.update_reminder_status(conn, r["id"], "fired")
                    socketio.emit("reminders_update")
        except Exception as e:
            print(f"[scheduler error] {e}")
        time.sleep(30)


threading.Thread(target=reminder_scheduler, daemon=True).start()


# -----------------------------------------------------------------------------
# 7. MAIN LOOP - Voice assistant logic
# -----------------------------------------------------------------------------

def emit_ai_reply(reply: str):
    """Send AI message to chat and speak it. Reduces duplication."""
    print(f"AI: {reply}")
    socketio.emit("message", {"who": "ai", "text": reply})
    speak(reply)


def run_assistant():
    """Main loop: listen -> handle command or chat -> respond."""
    global listening

    while listening:
        try:
            print("Listening...")
            socketio.emit("status", {"state": "listening"})
            user_input = listen()

            if speaking:
                stop_speech()
                print("Interrupted!")

            text = user_input.lower().strip()
            if not text:
                continue

            # Always show what the user said in the chat
            socketio.emit("message", {"who": "you", "text": user_input})

            # --- HANDLER 1: Goodbye
            if "goodbye" in text:
                emit_ai_reply("Goodbye!")
                listening = False
                socketio.emit("status", {"state": "idle"})
                break

            # --- HANDLER 2: AI Plan & Resolve
            schedule_memory_update(user_input)
            socketio.emit("status", {"state": "thinking"})

            # Load last few messages for context
            conn = friday_db.get_conn()
            cid = _get_conversation_id()
            history_rows = friday_db.list_messages_for_export(conn)[-6:]
            history_str = "\n".join([f"{r['role']}: {r['content']}" for r in history_rows])

            result = get_assistant_plan(user_input, history_str)
            plan = result.get("plan", [])
            reply = result.get("reply", "Done.")

            # Execute plan
            for step in plan:
                tool_name = step.get("tool")
                args = step.get("args", [])
                if tool_name in TOOL_REGISTRY:
                    print(f"Executing tool: {tool_name}({args})")
                    TOOL_REGISTRY[tool_name](*args)

            socketio.emit("status", {"state": "speaking"})
            emit_ai_reply(reply)

            friday_db.add_message(conn, cid, "user", user_input)
            friday_db.add_message(conn, cid, "ai", reply)

        except sr.WaitTimeoutError:
            print("No speech detected, retrying...")
        except sr.UnknownValueError:
            print("Couldn't understand audio, retrying...")
        except Exception as e:
            print(f"[ERROR] {e}")


# -----------------------------------------------------------------------------
# 8. FLASK ROUTES
# -----------------------------------------------------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/api/version")
@app.route("/version")
def api_version():
    return jsonify({"name": "Friday", "version": VERSION})


@app.route("/api/backup", methods=["GET"])
def api_backup():
    conn = friday_db.get_conn()
    mem = friday_db.load_memory_dict(conn)
    payload = {
        "name": "Friday",
        "version": VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "memory": mem,
        "messages": friday_db.list_messages_for_export(conn),
    }
    body = json.dumps(payload, indent=2, ensure_ascii=False)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return Response(
        body,
        mimetype="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="friday-backup-{stamp}.json"',
        },
    )


@app.route("/api/restore", methods=["POST"])
def api_restore():
    global memory
    confirm = request.headers.get("X-Friday-Confirm", "").lower()
    if confirm not in ("true", "yes", "1"):
        return (
            jsonify(
                {
                    "error": "Refused: send header X-Friday-Confirm: true to restore from backup.",
                }
            ),
            400,
        )
    data = request.get_json(force=True, silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected JSON body"}), 400
    conn = friday_db.get_conn()
    global memory
    mem = data.get("memory")
    if isinstance(mem, dict):
        friday_db.replace_memory_from_backup(conn, mem)
        memory.clear()
        memory.update(mem)
    msgs = data.get("messages")
    messages_imported = 0
    if isinstance(msgs, list) and msgs:
        cid = friday_db.get_or_create_default_conversation(conn)
        friday_db.append_messages_from_backup(conn, cid, msgs)
        messages_imported = len(msgs)
    socketio.emit("memory_update", memory)
    return jsonify(
        {"ok": True, "memory_keys": len(memory), "messages_imported": messages_imported}
    )


@app.route("/toggle", methods=["POST"])
def toggle():
    """Start or stop the voice assistant (called when user taps the orb)."""
    global listening
    listening = not listening
    if listening:
        threading.Thread(target=run_assistant, daemon=True).start()
    return jsonify({"listening": listening})


@app.route("/memory", methods=["GET"])
def get_memory():
    return jsonify(memory)


@app.route("/memory", methods=["POST"])
def set_memory():
    data = request.get_json()
    if data.get("key"):
        memory[data["key"]] = data.get("value", "")
        save_memory()
    return jsonify(memory)


@app.route("/memory/<key>", methods=["DELETE"])
def delete_memory(key):
    if key in memory:
        del memory[key]
        save_memory()
    return jsonify(memory)


@app.route("/api/reminders", methods=["GET"])
def get_reminders():
    status = request.args.get("status")
    reminders = friday_db.list_reminders(friday_db.get_conn(), status=status)
    return jsonify(reminders)


@app.route("/api/reminders/<int:rid>/done", methods=["POST"])
def reminder_done(rid):
    friday_db.update_reminder_status(friday_db.get_conn(), rid, "fired")
    socketio.emit("reminders_update")
    return jsonify({"ok": True})


@app.route("/api/reminders/<int:rid>/snooze", methods=["POST"])
def reminder_snooze(rid):
    # For MVP, snooze = +15 minutes
    import datetime as dt
    conn = friday_db.get_conn()
    new_time = (datetime.now(timezone.utc) + dt.timedelta(minutes=15)).isoformat()
    # We update status to pending and set new remind_at
    with friday_db._lock:
        conn.execute("UPDATE reminders SET remind_at = ?, status = 'pending' WHERE id = ?", (new_time, rid))
        conn.commit()
    socketio.emit("reminders_update")
    return jsonify({"ok": True})


# -----------------------------------------------------------------------------
# START SERVER
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    # FRIDAY_HOST / FRIDAY_PORT / FRIDAY_DEBUG from environment (see .env.example)
    socketio.run(
        app,
        debug=FRIDAY_DEBUG,
        host=FRIDAY_HOST,
        port=FRIDAY_PORT,
        allow_unsafe_werkzeug=True,
    )
