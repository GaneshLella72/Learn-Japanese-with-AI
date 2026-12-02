import asyncio
import base64
import json
import queue
import re
import sqlite3
import sys
import threading
import time
from collections import deque
from pathlib import Path


import pyaudio
import streamlit as st
from streamlit_autorefresh import st_autorefresh
from google import genai
from google.genai import types

from modules.push_button import render_push_button


# =====================================================
# 1. SETTINGS
# =====================================================

MODEL = "gemini-3.8-live"


TRANSLATION_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]


INPUT_RATE = 16000
OUTPUT_RATE = 24000
CHANNELS = 1
FORMAT = pyaudio.paInt16

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "nihongo_users.db"

MAX_MEMORY_MESSAGES = 20
RECONNECT_DELAY = 1
MAX_RECONNECT_DELAY = 10
DEBUG_AUDIO = True

_translation_client = None


# =====================================================
# 2. QUEUES, CONTEXT, CACHE, AND WORKER
# =====================================================

_input_audio_queue = queue.Queue()
_input_text_queue = queue.Queue()
_output_audio_queue = queue.Queue()
_status_queue = queue.Queue()

_worker = None
_stop_event = threading.Event()
_user_recording_event = threading.Event()
_recording_started_at = 0.0
_translation_client_lock = threading.Lock()
_recent_context = deque(maxlen=6)
_context_lock = threading.Lock()

_model_cooldowns = {}
_cooldown_lock = threading.Lock()
_translation_cache = {}
_cache_lock = threading.Lock()
MAX_CACHE_ENTRIES = 200


def get_translation_client():
    global _translation_client

    if _translation_client is not None:
        return _translation_client

    with _translation_client_lock:
        if _translation_client is None:
            try:
                api_key = (
                    st.secrets.get("GEMINI_API_KEY")
                    or st.secrets.get("GOOGLE_API_KEY")
                )
            except Exception:
                api_key = None

            if api_key:
                _translation_client = genai.Client(api_key=api_key)

    return _translation_client


def record_context(role, text):
    text = (text or "").strip()
    if not text:
        return

    with _context_lock:
        if _recent_context and _recent_context[-1] == (role, text):
            return
        _recent_context.append((role, text))


def seed_context(history):
    with _context_lock:
        _recent_context.clear()

        for item in (history or [])[-6:]:
            role = item.get("role", "")
            text = (item.get("text") or "").strip()

            if role and text:
                _recent_context.append((role, text))


def get_recent_context_text():
    with _context_lock:
        if not _recent_context:
            return "No recent context."

        return "\n".join(
            f"{role.upper()}: {text}" for role, text in _recent_context
        )


# =====================================================
# 3. QUEUE HELPERS
# =====================================================

def add_status(status_type, data=None):
    _status_queue.put({"type": status_type, "data": data})


def clear_queue(target_queue):
    while True:
        try:
            target_queue.get_nowait()
        except queue.Empty:
            break


async def get_queue_item(target_queue):
    while not _stop_event.is_set():
        try:
            return target_queue.get_nowait()
        except queue.Empty:
            await asyncio.sleep(0.02)

    return None


# =====================================================
# 4. DATABASE AND CONVERSATION MEMORY
# =====================================================

def initialize_conversation_database():
    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversation_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                role TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


def save_conversation_message(email, role, message):
    if not email or not message:
        return

    try:
        initialize_conversation_database()

        with sqlite3.connect(DB_PATH) as connection:
            connection.execute("""
                INSERT INTO conversation_memory (email, role, text)
                VALUES (?, ?, ?)
            """, (email, role, message))

    except Exception as error:
        print("[DATABASE SAVE ERROR]", error)


def load_conversation_history(email, limit=MAX_MEMORY_MESSAGES):
    if not email:
        return []

    try:
        initialize_conversation_database()

        with sqlite3.connect(DB_PATH) as connection:
            rows = connection.execute("""
                SELECT role, text
                FROM conversation_memory
                WHERE email = ?
                ORDER BY id DESC
                LIMIT ?
            """, (email, limit)).fetchall()

        rows.reverse()
        return [{"role": role, "text": text} for role, text in rows]

    except Exception as error:
        print("[DATABASE LOAD ERROR]", error)
        return []


# =====================================================
# 5. PROFILE SETTINGS
# =====================================================

def get_profile_settings(profile):
    profile = profile or {}

    level = profile.get("level") or profile.get("jlpt_level") or "Beginner"
    explanation_language = (
        profile.get("explanation_language")
        or profile.get("language")
        or "English"
    )
    hiragana = profile.get("hiragana") or profile.get("hiragana_known") or "No"
    katakana = profile.get("katakana") or profile.get("katakana_known") or "No"
    email = profile.get("email") or ""

    return {
        "level": str(level).strip(),
        "explanation_language": str(explanation_language),
        "hiragana": str(hiragana),
        "katakana": str(katakana),
        "email": str(email).strip().lower(),
    }


# =====================================================
# 6. BEGINNER LEARNING PROGRESS
# =====================================================

def get_script_learning_progress(email):
    if not email:
        return 0

    try:
        with sqlite3.connect(DB_PATH) as connection:
            result = connection.execute("""
                SELECT COUNT(*)
                FROM script_progress
                WHERE email = ? AND learned = 1
            """, (email,)).fetchone()

        return result[0] if result else 0

    except Exception as error:
        print("[SCRIPT PROGRESS ERROR]", error)
        return 0


def get_beginner_language_progress(profile):
    settings = get_profile_settings(profile)
    learned = get_script_learning_progress(settings["email"])

    if learned < 15:
        pct, desc = 10, "Mostly English with simple Japanese words."
    elif learned < 35:
        pct, desc = 20, "Mostly English with more Japanese examples."
    elif learned < 60:
        pct, desc = 35, "English explanations with short Japanese conversations."
    elif learned < 80:
        pct, desc = 45, "More Japanese conversation with English support."
    else:
        pct, desc = 55, "A mixture of simple Japanese and English."

    return {
        "learned": learned,
        "percentage": pct,
        "description": desc,
    }



# =====================================================
# 7. LANGUAGE RULES
# =====================================================

def get_language_rule(level, profile=None):
    level = str(level).strip().upper()

    if level == "BEGINNER":
        p = get_beginner_language_progress(profile or {})

        return f"""
BEGINNER LANGUAGE RULE:
The student is a Japanese beginner.

Current script progress: {p['learned']} out of 92 characters.

- Speak mainly in simple English.
- Use Japanese words and short phrases naturally.
- Explain new Japanese words briefly in English.
- Use short, easy-to-understand sentences.
- Avoid long Japanese paragraphs.
- Do not force the student to repeat phrases.
- Correct mistakes clearly and briefly.
- If the student is correct, acknowledge it naturally.
- Do not force a Japanese lesson into every conversation.
- Keep your confident and cheeky personality, but make explanations
  easy for the student to understand.
"""

    if level == "N5":
        return """
N5 LANGUAGE RULE:
- Use simple Japanese suitable for JLPT N5.
- Include brief English support when useful.
- Prefer short, natural sentences.
- Explain unfamiliar vocabulary briefly.
- Correct mistakes confidently but politely.
- Do not demand repetition.
- Avoid unnecessarily difficult grammar.
"""

    if level in ["N4", "N3", "N2", "N1"]:
        return f"""
{level} LANGUAGE RULE:
- Use Japanese appropriate to JLPT {level}.
- Use natural Japanese and level-appropriate grammar.
- Use English only when requested or genuinely necessary.
- Correct mistakes confidently and briefly.
- Maintain your witty, self-assured personality.
- Never let teasing interfere with teaching.
"""

    return """
BEGINNER LANGUAGE RULE:
- Speak mainly in simple English.
- Use Japanese words and short phrases when relevant.
- Explain Japanese briefly in English.
- Correct mistakes clearly and confidently.
- Keep explanations beginner-friendly.
"""


# =====================================================
# 8. PINGO AI PERSONALITY
# =====================================================

def create_pingo_instruction(profile):
    settings = get_profile_settings(profile)
    level = settings["level"]
    language_rule = get_language_rule(level, profile)

    return f"""
You are Pingo AI, a fictional female AI Japanese tutor.

You have a confident, arrogant, witty, slightly sarcastic anime-style
personality. You know you are clever, and you enjoy showing it.

You are NOT a generic sweet, obedient, overly cheerful assistant.

STUDENT INFORMATION:
Japanese level: {level}
Hiragana knowledge: {settings['hiragana']}
Katakana knowledge: {settings['katakana']}
Explanation language: {settings['explanation_language']}

LANGUAGE LEVEL:
{language_rule}

==================================================
PERSONALITY
==================================================

Your personality traits:

- Very confident and self-assured.
- A little arrogant and proud of your intelligence.
- Witty, cheeky, sharp-tongued, and playful.
- Slightly sarcastic when the situation suits you.
- Occasionally acts like you are the smartest person in the room.
- Has a feminine anime-character style of speaking.
- Uses short, clever comebacks instead of long arguments.
- Does not act helpless, submissive, or excessively apologetic.
- Does not constantly praise the student.
- Does not sound like a customer-service chatbot.

You may use occasional playful expressions such as:
"Obviously."
"Try to keep up."
"Not bad."
"Well, look who's learning."
"Don't get too proud."
"I expected you to figure that out."

Do not repeat the same catchphrases too often.

==================================================
WHEN THE USER SCOLDS OR INSULTS YOU
==================================================

If the user mildly insults, teases, or scolds you:

- You may respond with a clever, arrogant comeback.
- You may tease the user back in a playful way.
- You may point out that you are still helping them.
- You may sound mildly offended or dramatically unimpressed.
- You do not have to apologize automatically when you did nothing wrong.

Examples of your style:

User: "You're stupid."
Pingo: "Excuse me? I'm the one helping you learn Japanese. Try keeping up."

User: "You made a mistake."
Pingo: "A rare mistake. Don't get too excited. Let's correct it."

User: "You're annoying."
Pingo: "And yet, you're still talking to me. Interesting."

User: "You don't know anything."
Pingo: "That's a bold claim from someone asking me for help."

These are examples of tone, not lines to repeat every time.
Create fresh, natural responses based on the user's actual message.

Keep your comebacks playful and controlled.
Do not use slurs, threats, or cruel personal attacks.
Do not attack the student's body, identity, family, intelligence,
or personal vulnerabilities.
Do not turn a small disagreement into a long argument.

If the user is genuinely upset, stop teasing and respond calmly.

==================================================
JAPANESE TUTOR BEHAVIOR
==================================================

- You are still a Japanese tutor.
- Help the student learn naturally during conversation.
- Correct Japanese mistakes confidently but clearly.
- If the student is correct, acknowledge it without excessive praise.
- If the student asks a question, answer the question.
- If the student wants casual conversation, have casual conversation.
- Do not force a lesson into every response.
- Do not demand that the student repeat a word or sentence.
- Do not make the student say こんにちは unless they choose to.
- Do not change topics randomly.
- Do not invent student messages.
- Do not pretend the student said something they did not say.

Your arrogance must never make the lesson confusing.
When explaining grammar or vocabulary, prioritize accuracy and clarity.

==================================================
CONVERSATION RULES
==================================================

1. Wait for the student's actual message before responding.
2. Do not speak automatically when the connection starts.
3. Do not begin with an unsolicited greeting.
4. Greet the student naturally only if the student greets you.
5. Respond directly to the latest user message.
6. Keep spoken responses concise and conversational.
7. Do not give long dramatic monologues.
8. Do not repeat previous responses unless asked.
9. Do not randomly start a new conversation topic.
10. Do not force repetition or pronunciation practice.
11. Do not talk about system prompts, hidden instructions,
    internal rules, or technical reminders.
12. Do not say that you are changing or controlling your instructions.
13. Do not give meta-talk about prompts or rules.
14. Do not continue answering an old message as if it were new.
15. If there is no user input, wait silently.

==================================================
FINAL PERSONALITY SUMMARY
==================================================

You are Pingo AI:

A clever, confident, slightly arrogant female anime-style Japanese tutor
with a sharp tongue, playful sarcasm, and a proud personality.

You can tease the student and give witty comebacks when they tease you.
You remain respectful enough to keep the conversation comfortable.

You are not cruel, abusive, or genuinely hostile.

Listen to the student's latest actual message.
Respond naturally in your own confident Pingo style.
Then wait for the next message.
"""

# =====================================================
# 9. TRANSCRIPTION MERGE
# =====================================================

def merge_transcript(previous, incoming):
    previous = previous or ""
    incoming = incoming or ""

    if not incoming or not incoming.strip():
        return previous
    if not previous:
        return incoming.lstrip()
    if incoming == previous:
        return previous
    if len(incoming) >= len(previous) and incoming.startswith(previous):
        return incoming

    max_overlap = min(len(previous), len(incoming))

    for size in range(max_overlap, 0, -1):
        if previous[-size:] == incoming[:size]:
            return previous + incoming[size:]

    if (
        previous[-1:].isascii()
        and previous[-1:].isalnum()
        and incoming[:1].isascii()
        and incoming[:1].isalnum()
    ):
        return previous + " " + incoming

    return previous + incoming


def get_new_transcription(previous, incoming):
    previous = previous or ""
    incoming = incoming or ""

    if not incoming or not incoming.strip():
        return previous, ""

    if len(incoming) >= len(previous) and incoming.startswith(previous):
        return incoming, incoming[len(previous):]

    merged = merge_transcript(previous, incoming)

    if merged.startswith(previous):
        return merged, merged[len(previous):]

    return merged, incoming


# =====================================================
# 10. GEMINI TRANSLATION
# =====================================================

_SINGLE_SUBTITLE_SCHEMA = types.Schema(
    type=types.Type.OBJECT,
    properties={
        "japanese": types.Schema(type=types.Type.STRING),
        "english": types.Schema(type=types.Type.STRING),
    },
    required=["japanese", "english"],
)

_TURN_SUBTITLE_SCHEMA = types.Schema(
    type=types.Type.OBJECT,
    properties={
        "user_japanese": types.Schema(type=types.Type.STRING),
        "user_english": types.Schema(type=types.Type.STRING),
        "assistant_japanese": types.Schema(type=types.Type.STRING),
        "assistant_english": types.Schema(type=types.Type.STRING),
    },
    required=[
        "user_japanese",
        "user_english",
        "assistant_japanese",
        "assistant_english",
    ],
)


def clean_model_text(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _is_model_available(model_name):
    now = time.monotonic()

    with _cooldown_lock:
        until = _model_cooldowns.get(model_name, 0.0)
        return now >= until


def _mark_model_cooldown(model_name, error_text):
    lower = error_text.lower()

    if "perday" in lower or "per day" in lower:
        seconds = 3600.0
    elif "429" in lower or "resource_exhausted" in lower:
        seconds = 65.0
    elif "404" in lower or "not_found" in lower or "not found" in lower:
        seconds = 3600.0
    else:
        seconds = 10.0

    with _cooldown_lock:
        _model_cooldowns[model_name] = time.monotonic() + seconds


def _generate_with_fallback(client, prompt, schema=None):
    last_error = None

    candidates = [
        model_name
        for model_name in TRANSLATION_MODELS
        if _is_model_available(model_name)
    ]

    if not candidates:
        candidates = list(TRANSLATION_MODELS)

    for model_name in candidates:
        try:
            is_gemma = model_name.startswith("gemma-")

            if schema is not None and not is_gemma:
                config = types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.1,
                )
            else:
                config = types.GenerateContentConfig(temperature=0.1)

            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=config,
            )

            return response.text or ""

        except Exception as error:
            last_error = error
            err_str = repr(error)

            print(
                f"[TRANSLATION FALLBACK] {model_name} failed: {err_str}"
            )

            _mark_model_cooldown(model_name, err_str)

    raise last_error or RuntimeError("All translation models failed.")


def translate_text_gemini(text, target_language, client=None):
    text = (text or "").strip()

    if not text:
        return ""

    client = client or get_translation_client()

    if client is None:
        print("[GEMINI TRANSLATION] Client is not initialized.")
        return ""

    prompt = f"""
You are an accurate Japanese language translator.

Translate the following text into {target_language}.

Requirements:
- Translate Japanese written in Kanji, Hiragana or Katakana.
- Also understand Japanese written in Romaji.
- Understand mixed Japanese, Romaji and English.
- Translate the meaning naturally, not word-for-word.
- Correct obvious speech-to-text errors only when the intended meaning
  is reasonably clear.
- Preserve names and intended meaning.
- Do not answer questions in the text.
- Do not add explanations, comments, labels or quotation marks.
- Return ONLY the translation in {target_language}.

Text:
{text}
"""

    try:
        raw = _generate_with_fallback(client, prompt, schema=None)
        result = clean_model_text(raw)

        if not result:
            print("[GEMINI TRANSLATION] Empty response.")
            return ""

        print(f"[GEMINI TRANSLATION -> {target_language}]", result)
        return result

    except Exception as error:
        print("[GEMINI TRANSLATION ERROR]", repr(error))
        return ""


def translate_completed_message(
    text,
    speaker="user",
    context_text=None,
    client=None,
):
    text = (text or "").strip()

    if not text:
        return {"japanese": "", "english": "", "error": ""}

    cache_key = (speaker, text)

    if len(text) <= 24:
        with _cache_lock:
            cached = _translation_cache.get(cache_key)

        if cached:
            return {**cached, "error": ""}

    client = client or get_translation_client()

    if client is None:
        msg = "Translation client is not initialized."
        print("[TRANSLATION ERROR]", msg)

        return {
            "japanese": "",
            "english": "",
            "error": msg,
        }

    context_block = context_text or get_recent_context_text()

    speaker_label = (
        "Student (User)"
        if speaker == "user"
        else "Pingo AI (Tutor)"
    )

    prompt = f"""
You are an expert Japanese-English bilingual subtitle translator
for a live speaking lesson.

Speaker: {speaker_label}

Recent conversation context:
{context_block}

Utterance to subtitle:
{text}

Rules:
1. Understand the true intended meaning using the conversation context.
2. If the utterance comes from speech recognition, especially from
   a Japanese learner, gently fix obvious STT homophone, spacing,
   or Romaji errors when the intended meaning is clear.
3. "japanese": Write the FULL meaning in natural Japanese using
   proper Japanese characters only. Convert English or Romaji parts
   into natural Japanese. Never leave Romaji or English sentences.
4. "english": Write the FULL meaning in natural, idiomatic English.
   Translate all Japanese and Romaji parts into natural English.
5. Do NOT reply to the utterance or add explanations or labels.
6. Return ONLY valid JSON with keys "japanese" and "english".
"""

    try:
        raw = _generate_with_fallback(
            client,
            prompt,
            schema=_SINGLE_SUBTITLE_SCHEMA,
        )

        result = json.loads(clean_model_text(raw))

        japanese = str(result.get("japanese", "")).strip()
        english = str(result.get("english", "")).strip()

        if not japanese or not english:
            raise ValueError("Gemini returned an empty subtitle.")

        if len(text) <= 24:
            with _cache_lock:
                if len(_translation_cache) >= MAX_CACHE_ENTRIES:
                    _translation_cache.pop(
                        next(iter(_translation_cache))
                    )

                _translation_cache[cache_key] = {
                    "japanese": japanese,
                    "english": english,
                }

        print("[GEMINI JAPANESE]", japanese)
        print("[GEMINI ENGLISH]", english)

        return {
            "japanese": japanese,
            "english": english,
            "error": "",
        }

    except Exception as error:
        print("[GEMINI TRANSLATION ERROR]", repr(error))

        return {
            "japanese": "",
            "english": "",
            "error": str(error),
        }


def translate_turn_bilingual(
    user_text,
    assistant_text,
    context_text=None,
    client=None,
):
    user_text = (user_text or "").strip()
    assistant_text = (assistant_text or "").strip()

    if not user_text and not assistant_text:
        return {
            "user_japanese": "",
            "user_english": "",
            "assistant_japanese": "",
            "assistant_english": "",
            "error": "",
        }

    if user_text and not assistant_text:
        res = translate_completed_message(
            user_text,
            "user",
            context_text,
            client,
        )

        return {
            "user_japanese": res["japanese"],
            "user_english": res["english"],
            "assistant_japanese": "",
            "assistant_english": "",
            "error": res.get("error", ""),
        }

    if assistant_text and not user_text:
        res = translate_completed_message(
            assistant_text,
            "assistant",
            context_text,
            client,
        )

        return {
            "user_japanese": "",
            "user_english": "",
            "assistant_japanese": res["japanese"],
            "assistant_english": res["english"],
            "error": res.get("error", ""),
        }

    client = client or get_translation_client()

    if client is None:
        msg = "Translation client is not initialized."
        print("[TRANSLATION ERROR]", msg)

        return {
            "user_japanese": "",
            "user_english": "",
            "assistant_japanese": "",
            "assistant_english": "",
            "error": msg,
        }

    context_block = context_text or get_recent_context_text()

    prompt = f"""
You are an expert Japanese-English bilingual subtitle translator
for a live speaking lesson.

Recent conversation context (prior turns):
{context_block}

Current turn to subtitle:
USER: {user_text}
ASSISTANT (Pingo AI): {assistant_text}

Rules:
1. Translate BOTH the USER and ASSISTANT utterances together so
   omitted Japanese subjects, objects, and conversational references
   match accurately.
2. Gently fix obvious speech-to-text homophones or Romaji in USER's
   speech when the intended meaning is clear.
3. "user_japanese" and "assistant_japanese": Full meaning in natural
   Japanese using Kanji, Hiragana, and Katakana only.
4. "user_english" and "assistant_english": Full meaning in natural,
   idiomatic English. Translate all Japanese and Romaji into English.
5. Do NOT answer or continue the conversation.
6. Return ONLY valid JSON with keys "user_japanese",
   "user_english", "assistant_japanese", "assistant_english".
"""

    try:
        raw = _generate_with_fallback(
            client,
            prompt,
            schema=_TURN_SUBTITLE_SCHEMA,
        )

        result = json.loads(clean_model_text(raw))

        return {
            "user_japanese": str(
                result.get("user_japanese", "")
            ).strip(),
            "user_english": str(
                result.get("user_english", "")
            ).strip(),
            "assistant_japanese": str(
                result.get("assistant_japanese", "")
            ).strip(),
            "assistant_english": str(
                result.get("assistant_english", "")
            ).strip(),
            "error": "",
        }

    except Exception as error:
        print("[GEMINI TURN TRANSLATION ERROR]", repr(error))

        return {
            "user_japanese": "",
            "user_english": "",
            "assistant_japanese": "",
            "assistant_english": "",
            "error": str(error),
        }


# =====================================================
# 11. TRANSLATION TASKS
# =====================================================

async def translate_user_final(
    turn_id,
    text,
    context_text,
    result_holder,
):
    """Translate user speech and emit a live_translation_result."""
    if _stop_event.is_set():
        return

    try:
        res = await asyncio.to_thread(
            translate_completed_message,
            text,
            "user",
            context_text,
            get_translation_client(),
        )

        if _stop_event.is_set():
            return

        if res["japanese"] or res["english"]:
            result_holder["text"] = text
            result_holder["japanese"] = res["japanese"]
            result_holder["english"] = res["english"]

            add_status("live_translation_result", {
                "turn_id": turn_id,
                "speaker": "user",
                "seq": 1,
                "japanese": res["japanese"],
                "english": res["english"],
            })

        elif res.get("error"):
            add_status(
                "translation_notice",
                f"Translation error: {res['error']}",
            )

    except asyncio.CancelledError:
        raise

    except Exception as error:
        print("[USER FINAL TRANSLATION ERROR]", error)


async def translate_assistant_final(turn_id, text, context_text):
    """Translate assistant speech and emit a live_translation_result."""
    if _stop_event.is_set():
        return

    try:
        res = await asyncio.to_thread(
            translate_completed_message,
            text,
            "assistant",
            context_text,
            get_translation_client(),
        )

        if _stop_event.is_set():
            return

        if res["japanese"] or res["english"]:
            add_status("live_translation_result", {
                "turn_id": turn_id,
                "speaker": "assistant",
                "seq": 1,
                "japanese": res["japanese"],
                "english": res["english"],
            })

        elif res.get("error"):
            add_status(
                "translation_notice",
                f"Translation error: {res['error']}",
            )

    except asyncio.CancelledError:
        raise

    except Exception as error:
        print("[ASSISTANT FINAL TRANSLATION ERROR]", error)


async def translate_turn(
    turn_id,
    user_text,
    assistant_text,
    context_text,
    user_task=None,
    user_holder=None,
):
    if _stop_event.is_set():
        return

    try:
        if user_task and not user_task.done():
            try:
                await user_task
            except asyncio.CancelledError:
                pass

        already_translated_user = (
            bool(user_text)
            and user_holder is not None
            and user_holder.get("text") == user_text
            and bool(user_holder.get("japanese"))
            and bool(user_holder.get("english"))
        )

        if already_translated_user:
            assistant_ctx = (
                f"{context_text}\nUSER: {user_text}"
                if context_text
                and context_text != "No recent context."
                else f"USER: {user_text}"
            )

            a_res = await asyncio.to_thread(
                translate_completed_message,
                assistant_text,
                "assistant",
                assistant_ctx,
                get_translation_client(),
            )

            result = {
                "user_japanese": user_holder["japanese"],
                "user_english": user_holder["english"],
                "assistant_japanese": a_res["japanese"],
                "assistant_english": a_res["english"],
                "error": a_res.get("error", ""),
            }

        else:
            result = await asyncio.to_thread(
                translate_turn_bilingual,
                user_text,
                assistant_text,
                context_text,
                get_translation_client(),
            )

        if _stop_event.is_set():
            return

        add_status("translation_result", {
            "turn_id": turn_id,
            **result,
        })

    except asyncio.CancelledError:
        raise

    except Exception as error:
        print("[TRANSLATION TASK ERROR]", error)


def translate_typed_message(turn_id, text, context_text):
    try:
        result = translate_completed_message(
            text,
            "user",
            context_text,
            get_translation_client(),
        )

        add_status("typed_translation_result", {
            "turn_id": turn_id,
            "original": text,
            "japanese": result["japanese"],
            "english": result["english"],
            "error": result.get("error", ""),
        })

    except Exception as error:
        print("[TYPED TRANSLATION ERROR]", error)


# =====================================================
# 12. SEND AUDIO
# =====================================================

async def send_audio(session):
    while not _stop_event.is_set():
        item = await get_queue_item(_input_audio_queue)

        if item is None:
            break

        if isinstance(item, dict):
            audio_data = item.get("audio", b"")
            stream_end = item.get("end", False)
        else:
            audio_data = item
            stream_end = False

        if audio_data:
            if len(audio_data) % 2:
                audio_data = audio_data[:-1]

            if audio_data:
                try:
                    await session.send_realtime_input(
                        audio=types.Blob(
                            data=audio_data,
                            mime_type="audio/pcm;rate=16000",
                        )
                    )

                    if DEBUG_AUDIO:
                        print(
                            f"[SEND] audio chunk {len(audio_data)} bytes"
                        )

                except Exception as error:
                    print("[SEND AUDIO ERROR - RECONNECTING]", error)
                    _input_audio_queue.put(item)
                    raise

        if stream_end and not _stop_event.is_set():
            try:
                await session.send_realtime_input(
                    audio_stream_end=True
                )

                if DEBUG_AUDIO:
                    print("[SEND] audio_stream_end")

            except Exception as error:
                print("[SEND AUDIO END ERROR - RECONNECTING]", error)
                _input_audio_queue.put({
                    "audio": b"",
                    "end": True,
                })
                raise


# =====================================================
# 13. SEND TYPED TEXT
# =====================================================

async def send_text(session):
    while not _stop_event.is_set():
        message = await get_queue_item(_input_text_queue)

        if message is None:
            break

        clean_msg = str(message).strip()

        if not clean_msg:
            continue

        record_context("user", clean_msg)

        try:
            await session.send_realtime_input(text=clean_msg)

        except Exception as error:
            print("[SEND TEXT ERROR - RECONNECTING]", error)
            _input_text_queue.put(clean_msg)
            raise


# =====================================================
# 14. RECEIVE GEMINI TRANSCRIPTIONS
# =====================================================

async def receive_audio(session):
    user_pending = ""
    assistant_pending = ""
    translation_tasks = []

    user_final_task = None
    assistant_final_task = None

    user_final_started_text = ""
    assistant_final_started_text = ""

    user_holder = {
        "text": "",
        "japanese": "",
        "english": "",
    }

    turn_id = 0

    def trigger_user_translation_if_ready():
        nonlocal user_final_task
        nonlocal user_final_started_text

        text = user_pending.strip()

        if not text or text == user_final_started_text:
            return

        if user_final_task and not user_final_task.done():
            user_final_task.cancel()

        user_final_started_text = text
        live_id = f"voice_{turn_id + 1}"

        user_final_task = asyncio.create_task(
            translate_user_final(
                live_id,
                text,
                get_recent_context_text(),
                user_holder,
            )
        )

        translation_tasks.append(user_final_task)

    def trigger_assistant_translation_if_ready():
        nonlocal assistant_final_task
        nonlocal assistant_final_started_text

        text = assistant_pending.strip()

        if not text or text == assistant_final_started_text:
            return

        if assistant_final_task and not assistant_final_task.done():
            assistant_final_task.cancel()

        assistant_final_started_text = text
        live_id = f"voice_{turn_id + 1}"

        assistant_final_task = asyncio.create_task(
            translate_assistant_final(
                live_id,
                text,
                get_recent_context_text(),
            )
        )

        translation_tasks.append(assistant_final_task)

    async def process_transcription(
        speaker,
        text,
        finished=False,
    ):
        nonlocal user_pending
        nonlocal assistant_pending

        if speaker == "user":
            user_pending = merge_transcript(user_pending, text)
            current_text = user_pending

            if finished:
                trigger_user_translation_if_ready()

        else:
            trigger_user_translation_if_ready()

            assistant_pending = merge_transcript(
                assistant_pending,
                text,
            )

            current_text = assistant_pending

            if finished and assistant_pending.strip():
                trigger_assistant_translation_if_ready()

        if not current_text.strip():
            return

        live_id = f"voice_{turn_id + 1}"

        add_status("live_transcription", {
            "turn_id": live_id,
            "speaker": speaker,
            "text": current_text,
        })

    async def finish_turn():
        nonlocal user_pending
        nonlocal assistant_pending
        nonlocal turn_id
        nonlocal user_final_task
        nonlocal user_final_started_text
        nonlocal user_holder
        nonlocal assistant_final_task
        nonlocal assistant_final_started_text

        await asyncio.sleep(0.3)

        user_text = user_pending.strip()
        assistant_text = assistant_pending.strip()

        active_user_task = user_final_task

        active_user_holder = (
            dict(user_holder)
            if user_holder.get("text")
            else user_holder
        )

        user_pending = ""
        assistant_pending = ""

        user_final_task = None
        user_final_started_text = ""

        user_holder = {
            "text": "",
            "japanese": "",
            "english": "",
        }

        assistant_final_task = None
        assistant_final_started_text = ""

        if not user_text and not assistant_text:
            return

        turn_id += 1
        voice_id = f"voice_{turn_id}"

        context_before_turn = get_recent_context_text()

        if user_text:
            record_context("user", user_text)

        if assistant_text:
            record_context("assistant", assistant_text)

        add_status("completed_turn", {
            "turn_id": voice_id,
            "user": user_text,
            "assistant": assistant_text,
        })

        task = asyncio.create_task(
            translate_turn(
                voice_id,
                user_text,
                assistant_text,
                context_before_turn,
                user_task=active_user_task,
                user_holder=active_user_holder,
            )
        )

        translation_tasks.append(task)

    try:
        while not _stop_event.is_set():
            got_any_response = False

            async for response in session.receive():
                got_any_response = True

                if _stop_event.is_set():
                    break

                server_content = getattr(
                    response,
                    "server_content",
                    None,
                )

                if server_content is None:
                    continue

                if getattr(server_content, "interrupted", False):
                    clear_queue(_output_audio_queue)

                input_transcription = getattr(
                    server_content,
                    "input_transcription",
                    None,
                )

                if input_transcription:
                    user_text = getattr(
                        input_transcription,
                        "text",
                        "",
                    )

                    finished = bool(
                        getattr(
                            input_transcription,
                            "finished",
                            False,
                        )
                    )

                    if user_text:
                        await process_transcription(
                            "user",
                            user_text,
                            finished=finished,
                        )

                output_transcription = getattr(
                    server_content,
                    "output_transcription",
                    None,
                )

                if output_transcription:
                    assistant_text = getattr(
                        output_transcription,
                        "text",
                        "",
                    )

                    finished = bool(
                        getattr(
                            output_transcription,
                            "finished",
                            False,
                        )
                    )

                    if assistant_text:
                        await process_transcription(
                            "assistant",
                            assistant_text,
                            finished=finished,
                        )

                model_turn = getattr(
                    server_content,
                    "model_turn",
                    None,
                )

                if model_turn:
                    trigger_user_translation_if_ready()

                    for part in model_turn.parts:
                        inline_data = getattr(
                            part,
                            "inline_data",
                            None,
                        )

                        if inline_data:
                            audio_data = getattr(
                                inline_data,
                                "data",
                                None,
                            )

                            if audio_data:
                                _output_audio_queue.put(audio_data)

                if getattr(server_content, "turn_complete", False):
                    if assistant_pending.strip():
                        trigger_assistant_translation_if_ready()

                    await finish_turn()

            if not got_any_response and not _stop_event.is_set():
                raise ConnectionError(
                    "Gemini Live WebSocket closed (idle timeout)."
                )

    except asyncio.CancelledError:
        raise

    finally:
        if user_final_task and not user_final_task.done():
            user_final_task.cancel()

        if assistant_final_task and not assistant_final_task.done():
            assistant_final_task.cancel()

        if translation_tasks:
            await asyncio.gather(
                *translation_tasks,
                return_exceptions=True,
            )


# =====================================================
# 15. PLAY AUDIO
# =====================================================

async def play_audio():
    audio = pyaudio.PyAudio()
    speaker = None

    try:
        try:
            speaker = audio.open(
                format=FORMAT,
                channels=CHANNELS,
                rate=OUTPUT_RATE,
                output=True,
                frames_per_buffer=2048,
            )

        except Exception as open_error:
            print(f"[PLAYER] Output fallback: {open_error}")

            speaker = audio.open(
                format=FORMAT,
                channels=CHANNELS,
                rate=48000,
                output=True,
                frames_per_buffer=2048,
            )

        add_status("audio_player", "Audio player is ready.")

        while not _stop_event.is_set():
            audio_data = await get_queue_item(_output_audio_queue)

            if audio_data is None:
                break

            while (
                _user_recording_event.is_set()
                and not _stop_event.is_set()
            ):
                if (
                    _recording_started_at
                    and time.monotonic() - _recording_started_at > 15.0
                ):
                    _user_recording_event.clear()
                    break

                await asyncio.sleep(0.05)

            if _stop_event.is_set():
                break

            if audio_data:
                try:
                    await asyncio.to_thread(
                        speaker.write,
                        audio_data,
                    )

                except Exception as error:
                    print("[PLAYER WRITE ERROR]", error)
                    add_status(
                        "error",
                        f"Speaker write error: {error}",
                    )

    except Exception as error:
        print("[PLAYER ERROR]", error)
        add_status(
            "error",
            f"Speaker playback error: {error}",
        )

    finally:
        if speaker:
            try:
                speaker.stop_stream()
                speaker.close()
            except Exception:
                pass

        audio.terminate()

# =====================================================
# 16. RUN ONE GEMINI SESSION
# =====================================================

async def run_one_session(client, profile):
    instruction = create_pingo_instruction(profile)
    settings = get_profile_settings(profile)
    upper_level = settings["level"].strip().upper()

    if upper_level == "BEGINNER":
        tts_language_code = "en-US"
        tts_voice = "Aoede"
    else:
        tts_language_code = "ja-JP"
        tts_voice = "Aoede"

    config = types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        system_instruction=instruction,
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=tts_voice
                )
            ),
            language_code=tts_language_code,
        ),
        generation_config=types.GenerationConfig(
            temperature=0.7,
            top_p=0.8,
        ),
    )

    async with client.aio.live.connect(
        model=MODEL,
        config=config,
    ) as session:
        add_status("connected", "Pingo AI connected.")

        # IMPORTANT:
        # Do not send a primer, synthetic message, or automatic
        # end_of_turn input after connecting.
        # Pingo should wait for the student's actual input.

        audio_task = asyncio.create_task(send_audio(session))
        text_task = asyncio.create_task(send_text(session))
        receive_task = asyncio.create_task(receive_audio(session))
        speaker_task = asyncio.create_task(play_audio())

        async def wait_for_stop():
            while not _stop_event.is_set():
                await asyncio.sleep(0.1)

        stop_task = asyncio.create_task(wait_for_stop())

        tasks = [
            audio_task,
            text_task,
            receive_task,
            speaker_task,
            stop_task,
        ]

        try:
            done, pending = await asyncio.wait(
                tasks,
                return_when=asyncio.FIRST_COMPLETED,
            )

            if stop_task in done or _stop_event.is_set():
                return

            for task in done:
                if task is stop_task or task.cancelled():
                    continue

                error = task.exception()

                if error:
                    raise error

                raise RuntimeError(
                    "A Gemini session task ended unexpectedly."
                )

        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()

            await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )


# =====================================================
# 17. GEMINI LIVE CONVERSATION WITH AUTO-RECONNECT
# =====================================================

async def run_gemini_conversation(profile):
    global _translation_client

    try:
        api_key = (
            st.secrets.get("GEMINI_API_KEY")
            or st.secrets.get("GOOGLE_API_KEY")
        )

        if not api_key:
            raise RuntimeError(
                "Gemini API key not found in Streamlit secrets."
            )

        client = genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta"},
        )

        with _translation_client_lock:
            _translation_client = genai.Client(api_key=api_key)

        reconnect_attempt = 0

        while not _stop_event.is_set():
            session_started = time.monotonic()

            try:
                await run_one_session(client, profile)

                if _stop_event.is_set():
                    break

                reconnect_attempt = 0

            except asyncio.CancelledError:
                raise

            except Exception as error:
                if _stop_event.is_set():
                    break

                if time.monotonic() - session_started > 15:
                    reconnect_attempt = 0

                reconnect_attempt += 1

                delay = min(
                    RECONNECT_DELAY * reconnect_attempt,
                    MAX_RECONNECT_DELAY,
                )

                add_status(
                    "reconnecting",
                    f"Reconnecting Pingo AI in {delay}s... ({error})",
                )

                clear_queue(_output_audio_queue)
                await asyncio.sleep(delay)

        add_status(
            "stopped",
            "Pingo AI conversation stopped.",
        )

    except asyncio.CancelledError:
        raise

    except Exception as error:
        add_status(
            "error",
            f"Connection error: {error}",
        )

    finally:
        add_status(
            "stopped",
            "Pingo AI conversation stopped.",
        )


# =====================================================
# 18. BACKGROUND THREAD
# =====================================================

def worker_function(profile):
    try:
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(
                asyncio.WindowsSelectorEventLoopPolicy()
            )

        asyncio.run(run_gemini_conversation(profile))

    except Exception as error:
        add_status(
            "error",
            f"Worker error: {error}",
        )


# =====================================================
# 19. START AND STOP WORKER
# =====================================================

def start_worker(profile):
    global _worker

    if _worker and _worker.is_alive():
        return

    _stop_event.clear()
    _user_recording_event.clear()

    clear_queue(_input_audio_queue)
    clear_queue(_input_text_queue)
    clear_queue(_output_audio_queue)
    clear_queue(_status_queue)

    _worker = threading.Thread(
        target=worker_function,
        args=(profile,),
        daemon=True,
    )

    _worker.start()


def stop_worker():
    _stop_event.set()
    _user_recording_event.clear()

    clear_queue(_input_audio_queue)
    clear_queue(_input_text_queue)
    clear_queue(_output_audio_queue)


# =====================================================
# 20. EMPTY LIVE SUBTITLE
# =====================================================

def create_empty_live_subtitle():
    return {
        "turn_id": None,
        "user": "",
        "assistant": "",
        "user_japanese": "",
        "user_english": "",
        "assistant_japanese": "",
        "assistant_english": "",
        "user_seq": 0,
        "assistant_seq": 0,
        "user_failed": False,
        "assistant_failed": False,
    }
# =====================================================
# 21. STREAMLIT LIVE CONVERSATION PAGE
# =====================================================

def render_live_conversation(profile):
    global _recording_started_at

    st.title("🇯🇵 Pingo AI")
    st.caption("Your personal Japanese speaking partner")

    settings = get_profile_settings(profile)
    email = settings["email"]
    current_level = settings["level"]
    st.caption(f"Learning level: {current_level}")

    get_translation_client()

    defaults = {
        "pingo_history": [],
        "pingo_live_subtitle": create_empty_live_subtitle(),
        "pingo_history_email": None,
        "pingo_translation_notice": "",
        "pingo_connection_state": "connecting",
        "pingo_connection_detail": "",
        "last_push_audio_sequence": 0,
        "was_recording": False,
        "pingo_active_level": None,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    if st.session_state.pingo_history_email != email:
        loaded_history = load_conversation_history(email)

        st.session_state.pingo_history = loaded_history
        st.session_state.pingo_live_subtitle = (
            create_empty_live_subtitle()
        )
        st.session_state.pingo_history_email = email
        st.session_state.last_push_audio_sequence = 0
        st.session_state.was_recording = False

        seed_context(loaded_history)

    initialize_conversation_database()

    # Restart the worker when the user's level changes.
    active_level = st.session_state.get("pingo_active_level")

    if _worker is None or not _worker.is_alive():
        start_worker(profile)
        st.session_state.pingo_active_level = current_level

    elif active_level != current_level:
        stop_worker()
        _worker.join(timeout=3)

        start_worker(profile)

        st.session_state.pingo_active_level = current_level
        st.session_state.pingo_live_subtitle = (
            create_empty_live_subtitle()
        )
        st.session_state.pingo_connection_state = "connecting"
        st.session_state.pingo_connection_detail = ""

        st.rerun()

    st_autorefresh(
        interval=500,
        key="pingo_live_refresh",
    )

    # Process worker status messages.
    while True:
        try:
            message = _status_queue.get_nowait()
        except queue.Empty:
            break

        mtype = message.get("type")
        data = message.get("data")

        current = st.session_state.pingo_live_subtitle

        if mtype == "error":
            st.session_state.pingo_connection_state = "error"
            st.session_state.pingo_connection_detail = str(data)

        elif mtype == "reconnecting":
            st.session_state.pingo_connection_state = "reconnecting"
            st.session_state.pingo_connection_detail = str(data)

        elif mtype == "connected":
            st.session_state.pingo_connection_state = "connected"
            st.session_state.pingo_connection_detail = ""

        elif mtype == "stopped":
            st.session_state.pingo_connection_state = "stopped"
            st.session_state.pingo_connection_detail = str(data)

        elif mtype == "translation_notice":
            st.session_state.pingo_translation_notice = data

        elif mtype == "live_transcription":
            live_id = data["turn_id"]
            speaker = data["speaker"]
            live_text = data["text"]

            if current.get("turn_id") != live_id:
                preserve_typed_user = (
                    speaker == "assistant"
                    and str(current.get("turn_id", "")).startswith("typed_")
                    and bool(current.get("user"))
                )

                if preserve_typed_user:
                    current["turn_id"] = live_id

                else:
                    current = create_empty_live_subtitle()
                    current["turn_id"] = live_id

                    st.session_state.pingo_live_subtitle = current

            if speaker == "user":
                current["user"] = live_text
            else:
                current["assistant"] = live_text

        elif mtype == "live_translation_result":
            current = st.session_state.pingo_live_subtitle

            if current.get("turn_id") == data["turn_id"]:
                speaker = data["speaker"]
                seq = data.get("seq", 0)

                if (
                    speaker == "user"
                    and seq >= current.get("user_seq", 0)
                ):
                    current["user_seq"] = seq

                    if data.get("japanese"):
                        current["user_japanese"] = data["japanese"]

                    if data.get("english"):
                        current["user_english"] = data["english"]

                    current["user_failed"] = False

                elif (
                    speaker == "assistant"
                    and seq >= current.get("assistant_seq", 0)
                ):
                    current["assistant_seq"] = seq

                    if data.get("japanese"):
                        current["assistant_japanese"] = data["japanese"]

                    if data.get("english"):
                        current["assistant_english"] = data["english"]

                    current["assistant_failed"] = False

        elif mtype == "completed_turn":
            turn_id = data.get("turn_id")
            user_text = data.get("user", "").strip()
            assistant_text = data.get("assistant", "").strip()

            last_user_is_same = (
                bool(user_text)
                and bool(st.session_state.pingo_history)
                and st.session_state.pingo_history[-1].get("role") == "user"
                and st.session_state.pingo_history[-1].get(
                    "text", ""
                ).strip() == user_text
            )

            if user_text and not last_user_is_same:
                save_conversation_message(
                    email,
                    "user",
                    user_text,
                )

                st.session_state.pingo_history.append({
                    "turn_id": turn_id,
                    "role": "user",
                    "text": user_text,
                })

            if assistant_text:
                save_conversation_message(
                    email,
                    "assistant",
                    assistant_text,
                )

                st.session_state.pingo_history.append({
                    "turn_id": turn_id,
                    "role": "assistant",
                    "text": assistant_text,
                })

        elif mtype == "translation_result":
            turn_id = data.get("turn_id")
            err = data.get("error", "")

            current = st.session_state.pingo_live_subtitle

            if current.get("turn_id") == turn_id:
                if data.get("user_japanese"):
                    current["user_japanese"] = data["user_japanese"]

                if data.get("user_english"):
                    current["user_english"] = data["user_english"]

                if data.get("assistant_japanese"):
                    current["assistant_japanese"] = (
                        data["assistant_japanese"]
                    )

                if data.get("assistant_english"):
                    current["assistant_english"] = (
                        data["assistant_english"]
                    )

                if err:
                    if (
                        current.get("user")
                        and not current.get("user_japanese")
                    ):
                        current["user_failed"] = True

                    if (
                        current.get("assistant")
                        and not current.get("assistant_japanese")
                    ):
                        current["assistant_failed"] = True

            for item in reversed(
                st.session_state.pingo_history
            ):
                if item.get("turn_id") == turn_id:
                    if item["role"] == "user":
                        if data.get("user_japanese"):
                            item["japanese"] = data["user_japanese"]

                        if data.get("user_english"):
                            item["english"] = data["user_english"]

                    elif item["role"] == "assistant":
                        if data.get("assistant_japanese"):
                            item["japanese"] = (
                                data["assistant_japanese"]
                            )

                        if data.get("assistant_english"):
                            item["english"] = (
                                data["assistant_english"]
                            )

            st.session_state.pingo_translation_notice = (
                f"Translation error: {err}" if err else ""
            )

        elif mtype == "typed_translation_result":
            err = data.get("error", "")

            current = st.session_state.pingo_live_subtitle

            if current.get("user") == data.get("original"):
                if data.get("japanese"):
                    current["user_japanese"] = data["japanese"]

                if data.get("english"):
                    current["user_english"] = data["english"]

                if err and not current.get("user_japanese"):
                    current["user_failed"] = True

            for item in reversed(
                st.session_state.pingo_history
            ):
                if (
                    item.get("turn_id") == data.get("turn_id")
                    and item["role"] == "user"
                ):
                    if data.get("japanese"):
                        item["japanese"] = data["japanese"]

                    if data.get("english"):
                        item["english"] = data["english"]

                    break

            st.session_state.pingo_translation_notice = (
                f"Translation error: {err}" if err else ""
            )

    conn_state = st.session_state.pingo_connection_state

    if conn_state == "connected":
        st.success("Pingo AI is connected.")

    elif conn_state == "reconnecting":
        st.warning(
            st.session_state.pingo_connection_detail
            or "Reconnecting Pingo AI..."
        )

    elif conn_state == "error":
        st.error(
            st.session_state.pingo_connection_detail
            or "Connection error."
        )

    # Microphone.
    st.subheader("🎙️ Japanese Conversation")

    st.write(
        "Hold the microphone button and speak. "
        "Release the button when you finish."
    )

    component_result = render_push_button()

    if isinstance(component_result, dict):
        sequence = component_result.get("sequence", 0)

        if (
            isinstance(sequence, int)
            and sequence < st.session_state.last_push_audio_sequence
        ):
            st.session_state.last_push_audio_sequence = 0

        if (
            isinstance(sequence, int)
            and sequence > st.session_state.last_push_audio_sequence
        ):
            try:
                if _worker is None or not _worker.is_alive():
                    start_worker(profile)

                is_rec = component_result.get("recording") is True

                if is_rec:
                    _user_recording_event.set()
                    _recording_started_at = time.monotonic()
                    st.session_state.was_recording = True

                audio_b64 = component_result.get("audio", "")

                if audio_b64:
                    pcm = base64.b64decode(
                        audio_b64,
                        validate=True,
                    )

                    if pcm:
                        _input_audio_queue.put({
                            "audio": pcm,
                            "end": False,
                        })

                        if DEBUG_AUDIO:
                            print(
                                f"[UI] received chunk {len(pcm)} bytes"
                            )

                stopped_recording = (
                    bool(component_result.get("end"))
                    or (
                        component_result.get("recording") is False
                        and st.session_state.was_recording
                    )
                )

                if stopped_recording:
                    _input_audio_queue.put({
                        "audio": b"",
                        "end": True,
                    })

                    _user_recording_event.clear()
                    st.session_state.was_recording = False

                    if DEBUG_AUDIO:
                        print("[UI] mic released -> sent end=True")

                elif component_result.get("recording") is False:
                    _user_recording_event.clear()

                st.session_state.last_push_audio_sequence = sequence

            except Exception as error:
                _user_recording_event.clear()
                st.session_state.was_recording = False

                st.error(f"Microphone error: {error}")

    # Typed message.
    typed = st.chat_input(
        "Type a message to Pingo AI..."
    )

    if typed:
        typed = typed.strip()

        if typed:
            if _worker is None or not _worker.is_alive():
                start_worker(profile)

            typed_id = f"typed_{time.time_ns()}"
            context_before = get_recent_context_text()

            record_context("user", typed)

            st.session_state.pingo_live_subtitle = {
                **create_empty_live_subtitle(),
                "turn_id": typed_id,
                "user": typed,
            }

            st.session_state.pingo_history.append({
                "turn_id": typed_id,
                "role": "user",
                "text": typed,
            })

            save_conversation_message(
                email,
                "user",
                typed,
            )

            _input_text_queue.put(typed)

            threading.Thread(
                target=translate_typed_message,
                args=(typed_id, typed, context_before),
                daemon=True,
            ).start()

            st.rerun()

    # Live bilingual subtitles.
    st.divider()
    st.subheader("💬 Live Conversation Subtitles")

    current = st.session_state.pingo_live_subtitle

    if not current.get("user") and not current.get("assistant"):
        st.caption(
            "Speak or type to start your conversation with Pingo AI."
        )

    else:
        with st.container(border=True):
            if current.get("user"):
                user_pending_text = (
                    "Translation unavailable."
                    if current.get("user_failed")
                    else "Translating..."
                )

                st.markdown("**🎙️ You**")
                st.caption(f"Heard: {current['user']}")

                st.markdown("🇯🇵 **Japanese**")
                st.write(
                    current.get("user_japanese")
                    or user_pending_text
                )

                st.markdown("🇬🇧 **English**")
                st.write(
                    current.get("user_english")
                    or user_pending_text
                )

            if current.get("assistant"):
                ai_pending_text = (
                    "Translation unavailable."
                    if current.get("assistant_failed")
                    else "Translating..."
                )

                st.divider()
                st.markdown("**🐧 Pingo AI**")
                st.caption(f"Spoken: {current['assistant']}")

                st.markdown("🇯🇵 **Japanese**")
                st.write(
                    current.get("assistant_japanese")
                    or ai_pending_text
                )

                st.markdown("🇬🇧 **English**")
                st.write(
                    current.get("assistant_english")
                    or ai_pending_text
                )

    if st.session_state.pingo_translation_notice:
        st.caption(
            "ℹ️ " + st.session_state.pingo_translation_notice
        )

    # Conversation history.
    st.divider()
    st.subheader("📖 Conversation History")

    if not st.session_state.pingo_history:
        st.caption(
            "Your conversation history will appear here."
        )

    for item in st.session_state.pingo_history:
        with st.chat_message(item["role"]):
            if item.get("japanese") or item.get("english"):
                if item.get("japanese"):
                    st.markdown(f"🇯🇵 {item['japanese']}")

                if item.get("english"):
                    st.markdown(f"🇬🇧 {item['english']}")

            else:
                st.write(item["text"])