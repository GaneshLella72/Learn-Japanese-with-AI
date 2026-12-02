
import streamlit as st
import random


VOCABULARY = {

    "Beginner": [
        {
            "word": "こんにちは",
            "reading": "Konnichiwa",
            "meaning": "Hello",
            "example": "こんにちは！",
            "example_meaning": "Hello!"
        },
        {
            "word": "ありがとう",
            "reading": "Arigatou",
            "meaning": "Thank you",
            "example": "ありがとう！",
            "example_meaning": "Thank you!"
        },
        {
            "word": "学生",
            "reading": "Gakusei",
            "meaning": "Student",
            "example": "私は学生です。",
            "example_meaning": "I am a student."
        },
        {
            "word": "先生",
            "reading": "Sensei",
            "meaning": "Teacher",
            "example": "先生は優しいです。",
            "example_meaning": "The teacher is kind."
        }
    ],

    "N5": [
        {
            "word": "食べる",
            "reading": "たべる",
            "romaji": "Taberu",
            "meaning": "To eat",
            "example": "私はりんごを食べます。",
            "example_meaning": "I eat an apple."
        },
        {
            "word": "飲む",
            "reading": "のむ",
            "romaji": "Nomu",
            "meaning": "To drink",
            "example": "水を飲みます。",
            "example_meaning": "I drink water."
        },
        {
            "word": "学校",
            "reading": "がっこう",
            "romaji": "Gakkou",
            "meaning": "School",
            "example": "学校へ行きます。",
            "example_meaning": "I go to school."
        },
        {
            "word": "友達",
            "reading": "ともだち",
            "romaji": "Tomodachi",
            "meaning": "Friend",
            "example": "友達と話します。",
            "example_meaning": "I talk with my friend."
        }
    ],

    "N4": [
        {
            "word": "必要",
            "reading": "ひつよう",
            "romaji": "Hitsuyou",
            "meaning": "Necessary",
            "example": "これは必要です。",
            "example_meaning": "This is necessary."
        },
        {
            "word": "経験",
            "reading": "けいけん",
            "romaji": "Keiken",
            "meaning": "Experience",
            "example": "いい経験でした。",
            "example_meaning": "It was a good experience."
        },
        {
            "word": "準備",
            "reading": "じゅんび",
            "romaji": "Junbi",
            "meaning": "Preparation",
            "example": "旅行の準備をします。",
            "example_meaning": "I prepare for a trip."
        }
    ],

    "N3": [
        {
            "word": "環境",
            "reading": "かんきょう",
            "romaji": "Kankyou",
            "meaning": "周囲の自然や社会の状態",
            "example": "環境を守ることが大切です。",
            "example_meaning": "環境についての文です。"
        },
        {
            "word": "影響",
            "reading": "えいきょう",
            "romaji": "Eikyou",
            "meaning": "ある物事が他に及ぼす作用",
            "example": "天気は気分に影響します。",
            "example_meaning": "影響の使い方を示す文です。"
        }
    ],

    "N2": [
        {
            "word": "維持",
            "reading": "いじ",
            "romaji": "Iji",
            "meaning": "ある状態を保ち続けること",
            "example": "健康を維持することが重要です。",
            "example_meaning": "維持の使い方を示す文です。"
        },
        {
            "word": "傾向",
            "reading": "けいこう",
            "romaji": "Keikou",
            "meaning": "物事がある方向へ向かう性質",
            "example": "最近、物価が上がる傾向があります。",
            "example_meaning": "傾向の使い方を示す文です。"
        }
    ],

    "N1": [
        {
            "word": "促進",
            "reading": "そくしん",
            "romaji": "Sokushin",
            "meaning": "物事の進行を速めること",
            "example": "地域の発展を促進する。",
            "example_meaning": "促進の使い方を示す文です。"
        },
        {
            "word": "顕著",
            "reading": "けんちょ",
            "romaji": "Kencho",
            "meaning": "はっきりと目立っている様子",
            "example": "今年は大きな変化が顕著に見られる。",
            "example_meaning": "顕著の使い方を示す文です。"
        }
    ]
}


def get_language(level):

    if level == "Beginner":
        return "English"

    if level in ["N5", "N4"]:
        return "Both"

    return "Japanese"


def render_vocabulary(profile):

    level = profile.get("level", "Beginner")
    language = get_language(level)

    st.title("📚 Vocabulary Learning")

    st.caption(f"Your current vocabulary level: {level}")

    words = VOCABULARY.get(level, VOCABULARY["Beginner"])

    search = st.text_input(
        "🔍 Search vocabulary",
        placeholder="Search Japanese words..."
    )

    filtered = [
        item for item in words
        if search.lower() in (
            item["word"] + item["reading"] + item["meaning"]
        ).lower()
    ]

    st.write(f"Words available: {len(filtered)}")

    for index, item in enumerate(filtered):

        with st.container(border=True):

            st.subheader(item["word"])

            st.write("**Reading:**", item["reading"])

            if item.get("romaji"):
                st.write("**Romaji:**", item["romaji"])

            st.write("**Meaning:**", item["meaning"])

            st.write("**Example:**", item["example"])

            if language in ["English", "Both"]:
                st.write("**English:**", item["example_meaning"])

    st.divider()

    st.subheader("🧠 Vocabulary Quiz")

    if not words:
        st.info("No vocabulary available.")
        return

    quiz_word = st.selectbox(
        "Choose a word to practise",
        words,
        format_func=lambda item: item["word"],
        key="vocabulary_quiz_word"
    )

    if language == "Japanese":

        st.write("**Meaning:**", quiz_word["meaning"])

    else:

        st.write("**What does this word mean?**")
        st.write(quiz_word["word"])

    options = list({
        item["meaning"] for item in words
    })

    if quiz_word["meaning"] not in options:
        options.append(quiz_word["meaning"])

    selected = st.radio(
        "Select the correct meaning",
        options,
        key="vocabulary_quiz_answer"
    )

    if st.button("Check Answer", key="vocabulary_check"):

        if selected == quiz_word["meaning"]:
            st.success("Correct! すごい！")
        else:
            st.error("Not quite. Try again!")
