import sqlite3
import time
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit_cookies_controller import CookieController
from google import genai

from modules.profile_manager import (
    initialize_database,
    get_profile,
    save_profile
)

from modules.live_conversation import render_live_conversation


# =====================================================
# 1. PAGE CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="Pingo AI",
    page_icon="🇯🇵",
    layout="wide"
)


# =====================================================
# 2. APPLICATION SETTINGS
# =====================================================

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "nihongo_users.db"
DATA_DIR = BASE_DIR / "dataset" / "jlpt_kaggle"

EXPLANATION_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemma-3-27b-it",
]

COOKIE_EMAIL = "nihongo_student_email"
COOKIE_PAGE = "nihongo_last_page"
COOKIE_MAX_AGE = 30 * 24 * 60 * 60

initialize_database()

cookie_controller = CookieController(
    key="nihongo_cookies"
)


# =====================================================
# 3. SESSION STATE INITIALIZATION
# =====================================================
st.session_state.setdefault("force_login_screen", False)
st.session_state.setdefault("student_profile", None)
st.session_state.setdefault("active_email", "")
st.session_state.setdefault("session_token", "")
st.session_state.setdefault("show_registration", False)
st.session_state.setdefault("new_email", "")
st.session_state.setdefault("learning_menu", None)
st.session_state.setdefault("nihongo_browser_cookies", {})
st.session_state.setdefault("last_saved_page", None)
st.session_state.setdefault("pending_cookie_email", None)
st.session_state.setdefault("pending_clear_cookies", False)
st.session_state.setdefault("ai_explanations", {})
st.session_state.setdefault("explanation_model_cooldowns", {})


# =====================================================
# 4. COOKIE & SESSION DATABASE HELPERS
# =====================================================

def initialize_session_database():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS login_sessions (
                token TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


initialize_session_database()


def create_login_session(email):
    email = str(email).strip().lower()
    token = uuid.uuid4().hex
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO login_sessions (token, email) VALUES (?, ?)",
            (token, email)
        )
    return token


def get_email_from_session_token(token):
    if not token:
        return None
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT email FROM login_sessions WHERE token = ?",
            (str(token).strip(),)
        ).fetchone()
    return row[0] if row else None


def delete_login_session(token):
    if not token:
        return
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "DELETE FROM login_sessions WHERE token = ?",
            (str(token).strip(),)
        )


def get_cookie_storage():
    cookies = st.session_state.get("nihongo_browser_cookies")
    if not isinstance(cookies, dict):
        cookies = {}
        st.session_state.nihongo_browser_cookies = cookies
    return cookies


def load_browser_cookies():
    cookies = {}

    try:
        request_cookies = dict(st.context.cookies)
        cookies.update(request_cookies)
    except Exception:
        pass

    try:
        controller_cookies = cookie_controller.getAll()
        if isinstance(controller_cookies, dict):
            cookies.update(controller_cookies)
    except Exception:
        pass

    get_cookie_storage().update(cookies)
    return cookies


def save_login_cookie(email):
    email = str(email).strip().lower()
    try:
        cookie_controller.set(
            COOKIE_EMAIL,
            email,
            max_age=COOKIE_MAX_AGE,
            path="/",
            same_site="lax"
        )
        get_cookie_storage()[COOKIE_EMAIL] = email
    except Exception as error:
        st.error(f"Could not save login cookie: {error}")


def save_page_cookie(page):
    try:
        cookie_controller.set(
            COOKIE_PAGE,
            page,
            max_age=COOKIE_MAX_AGE,
            path="/",
            same_site="lax"
        )
        get_cookie_storage()[COOKIE_PAGE] = page
    except Exception as error:
        st.error(f"Could not save page cookie: {error}")


def clear_login_cookies():
    get_cookie_storage().clear()
    try:
        cookie_controller.remove(COOKIE_EMAIL, path="/")
        cookie_controller.remove(COOKIE_PAGE, path="/")
    except Exception as error:
        print("[COOKIE REMOVE ERROR]", repr(error))


# =====================================================
# 5. JAPANESE SCRIPT DATA
# =====================================================

HIRAGANA = [
    ("あ", "a"), ("い", "i"), ("う", "u"),
    ("え", "e"), ("お", "o"),
    ("か", "ka"), ("き", "ki"), ("く", "ku"),
    ("け", "ke"), ("こ", "ko"),
    ("さ", "sa"), ("し", "shi"), ("す", "su"),
    ("せ", "se"), ("そ", "so"),
    ("た", "ta"), ("ち", "chi"), ("つ", "tsu"),
    ("て", "te"), ("と", "to"),
    ("な", "na"), ("に", "ni"), ("ぬ", "nu"),
    ("ね", "ne"), ("の", "no"),
    ("は", "ha"), ("ひ", "hi"), ("ふ", "fu"),
    ("へ", "he"), ("ほ", "ho"),
    ("ま", "ma"), ("み", "mi"), ("む", "mu"),
    ("め", "me"), ("も", "mo"),
    ("や", "ya"), ("ゆ", "yu"), ("よ", "yo"),
    ("ら", "ra"), ("り", "ri"), ("る", "ru"),
    ("れ", "re"), ("ろ", "ro"),
    ("わ", "wa"), ("を", "wo"), ("ん", "n")
]

KATAKANA = [
    ("ア", "a"), ("イ", "i"), ("ウ", "u"),
    ("エ", "e"), ("オ", "o"),
    ("カ", "ka"), ("キ", "ki"), ("ク", "ku"),
    ("ケ", "ke"), ("コ", "ko"),
    ("サ", "sa"), ("シ", "shi"), ("ス", "su"),
    ("セ", "se"), ("ソ", "so"),
    ("タ", "ta"), ("チ", "chi"), ("ツ", "tsu"),
    ("テ", "te"), ("ト", "to"),
    ("ナ", "na"), ("ニ", "ni"), ("ヌ", "nu"),
    ("ネ", "ne"), ("ノ", "no"),
    ("ハ", "ha"), ("ヒ", "hi"), ("フ", "fu"),
    ("ヘ", "he"), ("ホ", "ho"),
    ("マ", "ma"), ("ミ", "mi"), ("ム", "mu"),
    ("メ", "me"), ("モ", "mo"),
    ("ヤ", "ya"), ("ユ", "yu"), ("ヨ", "yo"),
    ("ラ", "ra"), ("リ", "ri"), ("ル", "ru"),
    ("レ", "re"), ("ロ", "ro"),
    ("ワ", "wa"), ("ヲ", "wo"), ("ン", "n")
]


# =====================================================
# 6. DATASET FILES
# =====================================================

VOCAB_FILES = {
    "N5": "vocab-n5.csv",
    "N4": "vocab-n4.csv",
    "N3": "vocab-n3.csv",
    "N2": "vocab-n2.csv",
    "N1": "vocab-n1.csv"
}

KANJI_FILES = {
    "N5": "kanji-n5.csv",
    "N4": "kanji-n4.csv",
    "N3": "kanji-n3.csv",
    "N2": "kanji-n2.csv",
    "N1": "kanji-n1.csv"
}

GRAMMAR_FILES = {
    "N5": "grammar-n5.csv",
    "N4": "grammar-n4.csv",
    "N3": "grammar-n3.csv",
    "N2": "grammar-n2.csv",
    "N1": "grammar-n1.csv"
}


# =====================================================
# 7. LOAD CSV DATA
# =====================================================

@st.cache_data
def load_csv(filename):
    matching_files = list(DATA_DIR.rglob(filename))

    if not matching_files:
        st.error(f"Dataset not found: {filename}")
        st.write("Searching inside:", str(DATA_DIR))

        available_files = list(DATA_DIR.rglob("*.csv"))

        if available_files:
            st.warning("CSV files found in your dataset:")
            for file in available_files:
                st.write(str(file.relative_to(DATA_DIR)))
        else:
            st.warning("No CSV files were found in the dataset folder.")

        return pd.DataFrame()

    try:
        return pd.read_csv(
            matching_files[0],
            encoding="utf-8-sig"
        ).fillna("")

    except Exception as error:
        st.error(f"Could not read {filename}: {error}")
        return pd.DataFrame()


def get_level_dataset(file_mapping, level):
    filename = file_mapping.get(level)

    if not filename:
        st.error(f"No dataset configured for level {level}.")
        return pd.DataFrame()

    return load_csv(filename)


def display_missing_dataset(filename):
    st.error(f"Dataset not found: {filename}")
    st.info(
        "Check the CSV filename and make sure it exists "
        "inside dataset/jlpt_kaggle."
    )


# =====================================================
# 8. PINGO AI EXPLANATIONS
# =====================================================

def _can_use_explanation_model(model_name):
    cooldowns = st.session_state.get("explanation_model_cooldowns", {})
    return time.monotonic() >= cooldowns.get(model_name, 0.0)


def _cooldown_explanation_model(model_name, error_text):
    lower = error_text.lower()
    if "perday" in lower or "per day" in lower or "404" in lower or "not_found" in lower:
        seconds = 3600.0
    elif "429" in lower or "resource_exhausted" in lower:
        seconds = 65.0
    else:
        seconds = 10.0

    cooldowns = st.session_state.setdefault("explanation_model_cooldowns", {})
    cooldowns[model_name] = time.monotonic() + seconds


def generate_ai_explanation(title, content, level, explanation_language, item_type="general"):
    api_key = (
        st.secrets.get("GEMINI_API_KEY")
        or st.secrets.get("GOOGLE_API_KEY")
    )

    if not api_key:
        return None, "Gemini API key not found in Streamlit secrets."

    client = genai.Client(api_key=api_key)

    lang = (explanation_language or "English").strip()
    language_instruction = (
        f"Explain in {lang} (simple and clear)."
        if lang.lower() != "english"
        else "Explain in simple English."
    )

    focus_map = {
        "vocabulary": "Explain the word's meaning, nuance/politeness level, and how to use it naturally.",
        "kanji": "Explain the kanji's core meaning, On'yomi vs Kun'yomi usage, a simple memory tip, and common compound words.",
        "grammar": "Explain what this grammar pattern means, how to form/attach it step by step, and when to use it.",
    }
    focus_instruction = focus_map.get(item_type, "Explain the meaning and usage clearly.")

    prompt = f"""
You are Pingo AI, a playful and helpful Japanese tutor.

Student JLPT level: {level}

Explain this Japanese {item_type} item:
{title}

Supplied item details:
{content}

Instructions:
1. {language_instruction}
2. {focus_instruction}
3. Give 2 natural Japanese example sentences suitable for {level}.
4. Include Romaji and English meaning for every Japanese example.
5. Point out any common mistakes learners make with this item.
6. Be lively, friendly, and easy to understand.
7. Do not contradict or invent facts about the supplied item.
"""

    candidates = [m for m in EXPLANATION_MODELS if _can_use_explanation_model(m)]
    if not candidates:
        candidates = list(EXPLANATION_MODELS)

    last_error = None
    for model_name in candidates:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt
            )
            if response and response.text:
                return response.text.strip(), None
        except Exception as error:
            last_error = error
            _cooldown_explanation_model(model_name, repr(error))

    return None, f"Could not get an AI explanation: {last_error}"


def render_ai_explanation_box(item_key, title, content, level, language, item_type):
    explanations = st.session_state.setdefault("ai_explanations", {})

    if item_key not in explanations:
        if st.button(
            "🐧 Explain with Pingo AI",
            key=f"btn_explain_{item_key}",
            use_container_width=True
        ):
            with st.spinner("Pingo is preparing your explanation..."):
                text, error = generate_ai_explanation(
                    title, content, level, language, item_type=item_type
                )
            if text:
                explanations[item_key] = text
            elif error:
                st.error(error)

    if item_key in explanations:
        with st.container(border=True):
            st.markdown("### 🐧 Pingo explains")
            st.markdown(explanations[item_key])

            col_regen, col_hide = st.columns(2)
            with col_regen:
                if st.button(
                    "🔄 Explain Again",
                    key=f"btn_regen_{item_key}",
                    use_container_width=True
                ):
                    with st.spinner("Pingo is preparing a fresh explanation..."):
                        text, error = generate_ai_explanation(
                            title, content, level, language, item_type=item_type
                        )
                    if text:
                        explanations[item_key] = text
                        st.rerun()
                    elif error:
                        st.error(error)
            with col_hide:
                if st.button(
                    "✖ Hide Explanation",
                    key=f"btn_hide_{item_key}",
                    use_container_width=True
                ):
                    explanations.pop(item_key, None)
                    st.rerun()


def paginate_dataframe(df, key_prefix, page_size=25):
    total = len(df)
    if total <= page_size:
        return df

    total_pages = (total + page_size - 1) // page_size
    page_num = st.number_input(
        f"Page (1 - {total_pages})",
        min_value=1,
        max_value=total_pages,
        value=1,
        step=1,
        key=f"page_{key_prefix}"
    )
    start = (page_num - 1) * page_size
    end = start + page_size
    st.caption(f"Showing items {start + 1}–{min(end, total)} of {total}")
    return df.iloc[start:end]


# =====================================================
# 9. SCRIPT PROGRESS DATABASE
# =====================================================

def initialize_script_database():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS script_progress (
                email TEXT NOT NULL,
                script TEXT NOT NULL,
                character TEXT NOT NULL,
                learned INTEGER DEFAULT 0,
                PRIMARY KEY (email, script, character)
            )
        """)


initialize_script_database()


def get_learned_characters(email, script):
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("""
            SELECT character
            FROM script_progress
            WHERE email = ?
            AND script = ?
            AND learned = 1
        """, (email, script)).fetchall()

    return {row[0] for row in rows}


def mark_character_learned(email, script, character):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            INSERT INTO script_progress
                (email, script, character, learned)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(email, script, character)
            DO UPDATE SET learned = 1
        """, (email, script, character))


def get_script_progress(email):
    hiragana_done = len(
        get_learned_characters(email, "Hiragana")
    )

    katakana_done = len(
        get_learned_characters(email, "Katakana")
    )

    return hiragana_done, katakana_done


# =====================================================
# 10. BEGINNER SCRIPT LEARNING
# =====================================================

def show_script_learning(profile):
    st.title("あ Hiragana & Katakana Learning")
    st.write("Learn all 46 basic Hiragana and 46 basic Katakana characters.")

    email = profile["email"]

    hiragana_done, katakana_done = get_script_progress(email)
    total_done = hiragana_done + katakana_done

    st.subheader("Your Script Learning Progress")

    col1, col2, col3 = st.columns(3)

    col1.metric("Hiragana", f"{hiragana_done}/46")
    col2.metric("Katakana", f"{katakana_done}/46")
    col3.metric("Total Learned", f"{total_done}/92")

    st.progress(min(total_done / 92, 1.0))
    st.divider()

    tabs = st.tabs(["あ Hiragana", "ア Katakana"])

    for tab, script_name, characters in [
        (tabs[0], "Hiragana", HIRAGANA),
        (tabs[1], "Katakana", KATAKANA)
    ]:
        with tab:
            learned = get_learned_characters(email, script_name)

            st.subheader(f"Learn {script_name}")

            selected_character = st.selectbox(
                f"Choose a {script_name} character",
                characters,
                format_func=lambda item: f"{item[0]} - {item[1]}",
                key=f"select_{script_name}"
            )

            character, romaji = selected_character

            st.markdown(
                f"""
                <div style="text-align:center;font-size:130px;font-weight:bold;">
                    {character}
                </div>
                """,
                unsafe_allow_html=True
            )

            st.markdown(
                f'<h2 style="text-align:center;">{romaji}</h2>',
                unsafe_allow_html=True
            )

            if character in learned:
                st.success("You have learned this character!")
            else:
                if st.button(
                    f"Mark {character} as Learned",
                    key=f"learn_{script_name}_{character}",
                    use_container_width=True
                ):
                    mark_character_learned(email, script_name, character)
                    st.rerun()

            st.divider()
            st.subheader(f"{script_name} Character List")

            columns = st.columns(6)

            for index, (char, reading) in enumerate(characters):
                with columns[index % 6]:
                    if char in learned:
                        st.success(f"{char} - {reading}")
                    else:
                        st.button(
                            f"{char} - {reading}",
                            key=f"view_{script_name}_{char}",
                            disabled=True
                        )

    hiragana_done, katakana_done = get_script_progress(email)

    all_scripts_complete = (
        hiragana_done == 46 and katakana_done == 46
    )

    st.divider()

    if all_scripts_complete:
        st.success("🎉 Excellent! You have learned all 92 basic characters.")
        st.write("You can now unlock JLPT N5 learning.")

        if st.button("🔓 Unlock N5 Level", use_container_width=True):
            updated_profile = dict(profile)
            updated_profile["level"] = "N5"

            save_profile(updated_profile)

            st.session_state.student_profile = updated_profile
            st.session_state.active_email = updated_profile["email"]

            st.success("N5 level unlocked!")
            st.rerun()
    else:
        remaining = 92 - hiragana_done - katakana_done
        st.info(f"Learn {remaining} more characters to unlock N5.")


# =====================================================
# 11. VOCABULARY LEARNING
# =====================================================

def show_vocabulary(profile):
    level = profile.get("level", "N5")
    language = profile.get("explanation_language", "English")

    st.title(f"📚 JLPT {level} Vocabulary")
    st.write(f"Learn Japanese vocabulary for your {level} level.")

    df = get_level_dataset(VOCAB_FILES, level)

    if df.empty:
        display_missing_dataset(VOCAB_FILES[level])
        return

    st.metric("Available Vocabulary", len(df))

    search = st.text_input(
        "Search vocabulary",
        placeholder="Search Japanese, Romaji or English..."
    )

    if search:
        searchable_columns = ["word", "reading", "romaji", "meanings"]
        existing_columns = [c for c in searchable_columns if c in df.columns]

        if existing_columns:
            mask = df[existing_columns].astype(str).apply(
                lambda column: column.str.contains(
                    search,
                    case=False,
                    na=False
                )
            ).any(axis=1)

            df = df[mask]

    st.write(f"Showing {len(df)} vocabulary items.")

    if df.empty:
        st.warning("No matching vocabulary found.")
        return

    page_df = paginate_dataframe(df, f"vocab_{level}")

    for orig_idx, word in page_df.iterrows():
        japanese = str(word.get("word", ""))
        reading = str(word.get("reading", ""))
        romaji = str(word.get("romaji", ""))
        meaning = str(word.get("meanings", ""))
        pos = str(word.get("pos", ""))
        example_ja = str(word.get("example_ja", ""))
        example_en = str(word.get("example_en", ""))

        item_key = f"vocab_{level}_{orig_idx}"
        is_open = item_key in st.session_state.get("ai_explanations", {})

        with st.expander(f"{orig_idx + 1}. {japanese} — {meaning}", expanded=is_open):
            st.markdown(f"## {japanese}")
            st.write("**Reading:**", reading)
            st.write("**Romaji:**", romaji)
            st.write("**Meaning:**", meaning)

            if pos:
                st.write("**Part of Speech:**", pos)

            if example_ja:
                st.divider()
                st.write("**Japanese Example:**")
                st.write(example_ja)

            if example_en:
                st.write("**English Example:**")
                st.write(example_en)

            st.divider()

            content = f"""
Word: {japanese}
Reading: {reading}
Romaji: {romaji}
Meaning: {meaning}
Part of speech: {pos}
Japanese example: {example_ja}
English example: {example_en}
"""
            render_ai_explanation_box(
                item_key=item_key,
                title=japanese,
                content=content,
                level=level,
                language=language,
                item_type="vocabulary",
            )


# =====================================================
# 12. KANJI LEARNING
# =====================================================

def show_kanji_learning(profile):
    level = profile.get("level", "N5")
    language = profile.get("explanation_language", "English")

    st.title(f"漢字 Kanji Learning - JLPT {level}")
    st.write(f"Learn kanji characters from your JLPT {level} dataset.")

    df = get_level_dataset(KANJI_FILES, level)

    if df.empty:
        display_missing_dataset(KANJI_FILES[level])
        return

    st.metric("Available Kanji", len(df))

    search = st.text_input(
        "Search Kanji",
        placeholder="Search kanji, meaning or reading..."
    )

    if search:
        searchable_columns = [
            "character", "meanings", "onyomi", "kunyomi", "words"
        ]

        existing_columns = [c for c in searchable_columns if c in df.columns]

        if existing_columns:
            mask = df[existing_columns].astype(str).apply(
                lambda column: column.str.contains(
                    search,
                    case=False,
                    na=False
                )
            ).any(axis=1)

            df = df[mask]

    st.write(f"Showing {len(df)} kanji characters.")

    if df.empty:
        st.warning("No matching kanji found.")
        return

    page_df = paginate_dataframe(df, f"kanji_{level}")

    for orig_idx, kanji in page_df.iterrows():
        character = str(kanji.get("character", ""))
        meanings = str(kanji.get("meanings", ""))
        onyomi = str(kanji.get("onyomi", ""))
        kunyomi = str(kanji.get("kunyomi", ""))
        strokes = str(kanji.get("strokes", ""))
        radical = str(kanji.get("radical", ""))
        words = str(kanji.get("words", ""))
        supplementary = str(kanji.get("supplementary", ""))

        item_key = f"kanji_{level}_{orig_idx}"
        is_open = item_key in st.session_state.get("ai_explanations", {})

        with st.expander(f"{orig_idx + 1}. {character} — {meanings}", expanded=is_open):
            st.markdown(
                f"""
                <div style="text-align:center;font-size:110px;font-weight:bold;">
                    {character}
                </div>
                """,
                unsafe_allow_html=True
            )

            st.markdown(f"### {meanings}")

            col1, col2 = st.columns(2)

            with col1:
                st.write("**On'yomi:**", onyomi)
                st.write("**Kun'yomi:**", kunyomi)

            with col2:
                st.write("**Strokes:**", strokes)
                st.write("**Radical:**", radical)

            if words:
                st.write("**Related Words:**", words)

            if supplementary:
                st.write("**Additional Information:**", supplementary)

            st.divider()

            content = f"""
Character: {character}
Meanings: {meanings}
On'yomi: {onyomi}
Kun'yomi: {kunyomi}
Strokes: {strokes}
Radical: {radical}
Related words: {words}
Additional information: {supplementary}
"""
            render_ai_explanation_box(
                item_key=item_key,
                title=f"Kanji {character}",
                content=content,
                level=level,
                language=language,
                item_type="kanji",
            )


# =====================================================
# 13. GRAMMAR / SENTENCE PRACTICE
# =====================================================

def show_sentence_practice(profile):
    level = profile.get("level", "N5")
    language = profile.get("explanation_language", "English")

    st.title(f"📝 JLPT {level} Grammar & Sentence Practice")
    st.write("Study grammar patterns and Japanese sentence examples.")

    df = get_level_dataset(GRAMMAR_FILES, level)

    if df.empty:
        display_missing_dataset(GRAMMAR_FILES[level])
        return

    st.metric("Available Grammar Patterns", len(df))

    search = st.text_input(
        "Search grammar",
        placeholder="Search pattern, meaning or Japanese sentence..."
    )

    if search:
        searchable_columns = [
            "pattern", "meaning", "example_ja",
            "example_en", "reading", "romaji"
        ]

        existing_columns = [c for c in searchable_columns if c in df.columns]

        if existing_columns:
            mask = df[existing_columns].astype(str).apply(
                lambda column: column.str.contains(
                    search,
                    case=False,
                    na=False
                )
            ).any(axis=1)

            df = df[mask]

    st.write(f"Showing {len(df)} grammar patterns.")

    if df.empty:
        st.warning("No matching grammar patterns found.")
        return

    page_df = paginate_dataframe(df, f"grammar_{level}")

    for orig_idx, grammar in page_df.iterrows():
        pattern = str(grammar.get("pattern", ""))
        reading = str(grammar.get("reading", ""))
        romaji = str(grammar.get("romaji", ""))
        meaning = str(grammar.get("meaning", ""))
        formation = str(grammar.get("formation", ""))
        example_ja = str(grammar.get("example_ja", ""))
        example_en = str(grammar.get("example_en", ""))
        tags = str(grammar.get("tags", ""))
        notes = str(grammar.get("notes", ""))

        item_key = f"grammar_{level}_{orig_idx}"
        is_open = item_key in st.session_state.get("ai_explanations", {})

        with st.expander(f"{orig_idx + 1}. {pattern} — {meaning}", expanded=is_open):
            st.markdown(f"## {pattern}")
            st.write("**Reading:**", reading)
            st.write("**Romaji:**", romaji)
            st.write("**Meaning:**", meaning)

            if formation:
                st.divider()
                st.write("**Formation:**")
                st.code(formation, language="text")

            if example_ja:
                st.write("**Japanese Example:**")
                st.markdown(f"### {example_ja}")

            if example_en:
                st.write("**English Meaning:**")
                st.write(example_en)

            if tags:
                st.write("**Tags:**", tags)

            if notes:
                st.write("**Notes:**", notes)

            st.divider()

            content = f"""
Grammar pattern: {pattern}
Reading: {reading}
Romaji: {romaji}
Meaning: {meaning}
Formation: {formation}
Japanese example: {example_ja}
English example: {example_en}
Tags: {tags}
Notes: {notes}
"""
            render_ai_explanation_box(
                item_key=item_key,
                title=pattern,
                content=content,
                level=level,
                language=language,
                item_type="grammar",
            )


# =====================================================
# 14. ACCOUNT LOGIN
# =====================================================

def complete_login(profile):
    clean_email = profile["email"].strip().lower()
    token = create_login_session(clean_email)

    st.session_state.student_profile = profile
    st.session_state.active_email = clean_email
    st.session_state.session_token = token
    st.session_state.pending_cookie_email = clean_email
    st.session_state.pending_clear_cookies = False
    st.session_state.learning_menu = None
    st.session_state.last_saved_page = None

    st.query_params["sid"] = token


def show_account_setup():
    if st.session_state.get("pending_clear_cookies"):
        clear_login_cookies()
        st.session_state.pending_clear_cookies = False
        st.session_state.force_login_screen = False

    st.title("🇯🇵 Welcome to Pingo AI")
    st.write("Your personal Japanese learning assistant.")

    st.subheader("Sign In")

    email = st.text_input(
        "Enter your email",
        key="login_email"
    )

    if st.button(
        "Sign In",
        use_container_width=True,
        type="primary"
    ):
        clean_email = email.strip().lower()

        if not clean_email or "@" not in clean_email:
            st.error("Please enter a valid email address.")
            return

        existing = get_profile(clean_email)

        if existing:
            complete_login(existing)
            st.success("Welcome back!")
            st.rerun()

        else:
            st.error("Account not found. Please sign up first.")

    st.divider()

    st.write("Don't have an account?")

    if st.button(
        "📝 Sign Up",
        use_container_width=True
    ):
        st.session_state.show_registration = True
        st.session_state.new_email = ""
        st.rerun()


# =====================================================
# 15. NEW STUDENT REGISTRATION
# =====================================================

def show_registration():
    st.title("🇯🇵 Create Your Pingo AI Account")

    st.write("Enter your details to start learning Japanese.")

    if st.button("← Back to Sign In"):
        st.session_state.show_registration = False
        st.session_state.new_email = ""
        st.rerun()

    with st.form("registration_form"):

        st.subheader("Your Details")

        name = st.text_input("Your Name")

        email = st.text_input("Your Email Address")

        st.divider()

        st.subheader("Japanese Knowledge")

        hiragana = st.radio(
            "Do you know Hiragana?",
            ["Yes", "No"],
            horizontal=True
        )

        katakana = st.radio(
            "Do you know Katakana?",
            ["Yes", "No"],
            horizontal=True
        )

        st.divider()

        st.subheader("Select Your Japanese Level")

        level = st.selectbox(
            "Choose your level",
            [
                "Beginner",
                "N5",
                "N4",
                "N3",
                "N2",
                "N1"
            ]
        )

        submitted = st.form_submit_button(
            "Create Account",
            use_container_width=True,
            type="primary"
        )

    if not submitted:
        return

    clean_email = email.strip().lower()

    if not name.strip():
        st.error("Please enter your name.")
        return

    if not clean_email or "@" not in clean_email:
        st.error("Please enter a valid email address.")
        return

    if get_profile(clean_email):
        st.error("This email is already registered. Please sign in.")
        return

    profile = {
        "email": clean_email,
        "name": name.strip(),
        "hiragana": hiragana,
        "katakana": katakana,
        "level": level,
        "explanation_language": "English"
    }

    save_profile(profile)
    complete_login(profile)

    st.session_state.show_registration = False
    st.session_state.new_email = ""

    st.success("Account created successfully!")
    st.rerun()


def switch_account():
    # Remove the current login session
    delete_login_session(
        st.session_state.get("session_token")
    )

    # Clear URL session information
    st.query_params.clear()

    # Reset current student
    st.session_state.student_profile = None
    st.session_state.active_email = ""
    st.session_state.session_token = ""

    # Reset login state
    st.session_state.show_registration = False
    st.session_state.new_email = ""

    # Reset navigation
    st.session_state.learning_menu = None
    st.session_state.last_saved_page = None

    # Clear cookie on next login screen
    st.session_state.pending_cookie_email = None
    st.session_state.pending_clear_cookies = True

    # Clear account-specific explanations
    st.session_state.ai_explanations = {}
    st.session_state.force_login_screen = True


# =====================================================
# 16. STUDENT DASHBOARD
# =====================================================

def show_dashboard():
    profile = st.session_state.student_profile
    clean_email = profile["email"].strip().lower()
    level = profile.get("level", "Beginner")

    # Persist login cookie here (without st.rerun()) so browser JS executes it.
    pending_email = st.session_state.get("pending_cookie_email")
    if pending_email or get_cookie_storage().get(COOKIE_EMAIL) != clean_email:
        save_login_cookie(pending_email or clean_email)
        st.session_state.pending_cookie_email = None

    # Ensure query param sid is always present in URL for F5 refresh.
    if not st.session_state.get("session_token"):
        token = st.query_params.get("sid")
        if not token or get_email_from_session_token(token) != clean_email:
            token = create_login_session(clean_email)
        st.session_state.session_token = token
    if st.query_params.get("sid") != st.session_state.session_token:
        st.query_params["sid"] = st.session_state.session_token

    st.sidebar.title("🇯🇵 Pingo AI")
    st.sidebar.write(f"Student: {profile.get('name', '')}")
    st.sidebar.write(f"Level: {level}")
    st.sidebar.divider()

    if level == "Beginner":
        menu = [
            "Pingo AI",
            "Script Learning",
            "My Profile"
        ]
    else:
        menu = [
            "Pingo AI",
            "Vocabulary Learning",
            "Kanji Learning",
            "Sentence Practice",
            "My Profile"
        ]

    current_page = st.session_state.get("learning_menu")

    if current_page not in menu:
        url_page = st.query_params.get("page")
        saved_page = get_cookie_storage().get(COOKIE_PAGE)

        if url_page in menu:
            current_page = url_page
        elif saved_page in menu:
            current_page = saved_page
        else:
            current_page = menu[0]

        st.session_state.learning_menu = current_page

    page = st.sidebar.radio(
        "Learning Menu",
        menu,
        key="learning_menu"
    )

    if st.query_params.get("page") != page:
        st.query_params["page"] = page

    if page != st.session_state.get("last_saved_page"):
        st.session_state.last_saved_page = page
        save_page_cookie(page)

    st.sidebar.divider()

    st.sidebar.button(
        "Switch Account",
        use_container_width=True,
        on_click=switch_account
    )

    if page == "Pingo AI":
        render_live_conversation(profile)

    elif page == "Script Learning":
        show_script_learning(profile)

    elif page == "Vocabulary Learning":
        show_vocabulary(profile)

    elif page == "Kanji Learning":
        show_kanji_learning(profile)

    elif page == "Sentence Practice":
        show_sentence_practice(profile)

    elif page == "My Profile":
        st.title("👤 My Profile")
        st.write("View and update your personal information.")

        st.divider()

        # PROFILE DISPLAY
        st.subheader("Personal Information")

        col1, col2 = st.columns(2)

        with col1:
            st.write("**Name:**", profile.get("name", ""))

        with col2:
            st.write("**Email:**", profile.get("email", ""))

        col3, col4 = st.columns(2)

        with col3:
            st.write("**Hiragana:**", profile.get("hiragana", ""))

        with col4:
            st.write("**Katakana:**", profile.get("katakana", ""))

        st.write("**Japanese Level:**", level)

        st.divider()

        # EDIT PROFILE BUTTON
        if st.button("✏️ Edit Profile", use_container_width=True):
            st.session_state["edit_profile"] = True

        # EDIT PROFILE FORM
        if st.session_state.get("edit_profile", False):

            st.subheader("✏️ Edit Your Profile")

            with st.form("edit_profile_form"):

                new_name = st.text_input(
                    "Your Name",
                    value=profile.get("name", "")
                )

                new_email = st.text_input(
                    "Email Address",
                    value=profile.get("email", "")
                )

                level_options = [
                    "Beginner", "N5", "N4", "N3", "N2", "N1"
                ]

                current_level = profile.get("level", "Beginner")

                new_level = st.selectbox(
                    "Japanese Learning Level",
                    level_options,
                    index=(
                        level_options.index(current_level)
                        if current_level in level_options else 0
                    )
                )

                save = st.form_submit_button(
                    "💾 Save Changes",
                    use_container_width=True,
                    type="primary"
                )

                cancel = st.form_submit_button(
                    "Cancel",
                    use_container_width=True
                )

            if cancel:
                st.session_state["edit_profile"] = False
                st.rerun()

            if save:

                clean_name = new_name.strip()
                clean_new_email = new_email.strip().lower()
                old_email = profile["email"].strip().lower()

                if not clean_name:
                    st.error("Please enter your name.")

                elif not clean_new_email or "@" not in clean_new_email:
                    st.error("Please enter a valid email address.")

                elif (
                    clean_new_email != old_email
                    and get_profile(clean_new_email) is not None
                ):
                    st.error("This email is already registered.")

                else:
                    try:
                        # Update profile and preserve script & session progress
                        with sqlite3.connect(DB_PATH) as conn:

                            conn.execute("""
                                UPDATE users
                                SET name = ?, email = ?, level = ?
                                WHERE email = ?
                            """, (
                                clean_name,
                                clean_new_email,
                                new_level,
                                old_email
                            ))

                            if clean_new_email != old_email:
                                conn.execute("""
                                    UPDATE script_progress
                                    SET email = ?
                                    WHERE email = ?
                                """, (clean_new_email, old_email))

                                conn.execute("""
                                    UPDATE login_sessions
                                    SET email = ?
                                    WHERE email = ?
                                """, (clean_new_email, old_email))

                        # Load updated profile
                        updated_profile = get_profile(clean_new_email)

                        if updated_profile:

                            st.session_state.student_profile = updated_profile
                            st.session_state.active_email = clean_new_email
                            st.session_state.pending_cookie_email = clean_new_email
                            st.session_state["edit_profile"] = False

                            st.success("Profile updated successfully!")
                            st.rerun()

                        else:
                            st.error("Could not reload your updated profile.")

                    except sqlite3.IntegrityError:
                        st.error("This email is already being used.")

                    except Exception as error:
                        st.error(f"Profile update failed: {error}")

        # SCRIPT LEARNING PROGRESS
        if level == "Beginner":

            h_done, k_done = get_script_progress(profile["email"])

            st.divider()
            st.subheader("📚 Script Learning Progress")

            st.write(f"Hiragana: {h_done}/46")
            st.write(f"Katakana: {k_done}/46")

            st.progress(min((h_done + k_done) / 92, 1.0))


# =====================================================
# 17. LOGIN RESTORATION
# =====================================================

def restore_student_profile():
    if st.session_state.get("force_login_screen", False):
        return None

    # Always sync browser cookies into session storage
    cookies = load_browser_cookies()
    # Always sync browser cookies into session storage
    cookies = load_browser_cookies()

    current_profile = st.session_state.get("student_profile")
    if isinstance(current_profile, dict) and current_profile.get("email"):
        return current_profile

    active_email = st.session_state.get("active_email", "")
    if active_email:
        profile = get_profile(active_email)
        if profile:
            st.session_state.student_profile = profile
            return profile

    # 1. Restore immediately via URL session token (?sid=...)
    sid = st.query_params.get("sid")
    if sid:
        token_email = get_email_from_session_token(sid)
        if token_email:
            profile = get_profile(token_email)
            if profile:
                st.session_state.student_profile = profile
                st.session_state.active_email = token_email
                st.session_state.session_token = sid
                return profile

    # 2. Fallback: restore from browser cookies (for new tabs without ?sid=)
    saved_email = cookies.get(COOKIE_EMAIL)
    if saved_email:
        saved_email = str(saved_email).strip().lower()
        profile = get_profile(saved_email)
        if profile:
            st.session_state.student_profile = profile
            st.session_state.active_email = saved_email
            return profile

    return None


# =====================================================
# 18. MAIN APPLICATION - LOGIN & PAGE RESTORATION
# =====================================================

profile = restore_student_profile()


# =====================================================
# 19. SHOW LOGIN OR DASHBOARD
# =====================================================

if not isinstance(profile, dict) or not profile.get("email"):

    if st.session_state.show_registration:
        show_registration()
    else:
        show_account_setup()

    st.stop()


st.session_state.student_profile = profile
st.session_state.active_email = profile["email"].strip().lower()

show_dashboard()