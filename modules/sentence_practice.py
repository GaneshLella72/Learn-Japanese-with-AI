
import streamlit as st


SENTENCES = {

    "Beginner": [
        {
            "title": "Self Introduction",
            "grammar": "私は ___ です。",
            "meaning": "I am a ___.",
            "answer": "学生",
            "example": "私は学生です。",
            "explanation": "Use です to make a polite statement."
        },
        {
            "title": "Greetings",
            "grammar": "おはよう ___ 。",
            "meaning": "Good morning.",
            "answer": "ございます",
            "example": "おはようございます。",
            "explanation": "A polite way to say good morning."
        }
    ],

    "N5": [
        {
            "title": "Particles は",
            "grammar": "私は学生 ___ 。",
            "meaning": "I am a student.",
            "answer": "です",
            "example": "私は学生です。",
            "explanation": "です makes the sentence polite."
        },
        {
            "title": "Past tense",
            "grammar": "昨日、学校へ ___ 。",
            "meaning": "Yesterday, I went to school.",
            "answer": "行きました",
            "example": "昨日、学校へ行きました。",
            "explanation": "行きました is the polite past form of 行きます."
        }
    ],

    "N4": [
        {
            "title": "〜たことがある",
            "grammar": "日本へ行ったことが ___ 。",
            "meaning": "I have been to Japan.",
            "answer": "あります",
            "example": "日本へ行ったことがあります。",
            "explanation": "This pattern describes an experience."
        },
        {
            "title": "〜ながら",
            "grammar": "音楽を聞き ___ 勉強します。",
            "meaning": "I study while listening to music.",
            "answer": "ながら",
            "example": "音楽を聞きながら勉強します。",
            "explanation": "ながら connects two actions happening together."
        }
    ],

    "N3": [
        {
            "title": "〜ようにする",
            "grammar": "毎日日本語を勉強する ___ しています。",
            "meaning": "毎日の習慣として努力する表現です。",
            "answer": "ように",
            "example": "毎日日本語を勉強するようにしています。",
            "explanation": "習慣にするための努力を表します。"
        }
    ],

    "N2": [
        {
            "title": "〜にもかかわらず",
            "grammar": "雨が降っている ___ 、出かけました。",
            "meaning": "予想と反対の結果を表します。",
            "answer": "にもかかわらず",
            "example": "雨が降っているにもかかわらず、出かけました。",
            "explanation": "逆接を表す文型です。"
        }
    ],

    "N1": [
        {
            "title": "〜を余儀なくされる",
            "grammar": "悪天候のため、計画の変更を ___ 。",
            "meaning": "自分の意思ではなく、変更する必要が生じることです。",
            "answer": "余儀なくされた",
            "example": "悪天候のため、計画の変更を余儀なくされた。",
            "explanation": "外部の事情によって避けられない状況を表します。"
        }
    ]
}


def get_language(level):

    if level == "Beginner":
        return "English"

    if level in ["N5", "N4"]:
        return "Both"

    return "Japanese"


def render_sentence_practice(profile):

    level = profile.get("level", "Beginner")
    language = get_language(level)

    st.title("📝 Sentence Practice")

    st.caption(f"Your current grammar level: {level}")

    lessons = SENTENCES.get(
        level,
        SENTENCES["Beginner"]
    )

    for index, lesson in enumerate(lessons):

        with st.expander(
            f"Lesson {index + 1}: {lesson['title']}",
            expanded=(index == 0)
        ):

            st.write("**Complete the sentence:**")
            st.subheader(lesson["grammar"])

            if language in ["English", "Both"]:
                st.write("Meaning:", lesson["meaning"])

            answer = st.text_input(
                "Your answer",
                key=f"sentence_answer_{level}_{index}"
            )

            if st.button(
                "Check",
                key=f"sentence_check_{level}_{index}"
            ):

                if answer.strip() == lesson["answer"]:

                    st.success("Correct! よくできました！")

                    st.write("**Correct sentence:**")
                    st.write(lesson["example"])

                else:

                    st.error("Not correct. Try again!")

                    st.write("Hint: Check the grammar pattern.")

            if language in ["English", "Both"]:

                st.caption(
                    "Explanation: " + lesson["explanation"]
                )

            else:

                st.caption(
                    "文法の説明：" + lesson["explanation"]
                )
