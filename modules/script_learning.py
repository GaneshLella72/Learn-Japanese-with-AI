
import streamlit as st

from modules.profile_manager import (
    get_script_progress,
    set_character_learned,
    update_profile_level
)


HIRAGANA = [
    ("あ", "a"), ("い", "i"), ("う", "u"), ("え", "e"), ("お", "o"),
    ("か", "ka"), ("き", "ki"), ("く", "ku"), ("け", "ke"), ("こ", "ko"),
    ("さ", "sa"), ("し", "shi"), ("す", "su"), ("せ", "se"), ("そ", "so"),
    ("た", "ta"), ("ち", "chi"), ("つ", "tsu"), ("て", "te"), ("と", "to"),
    ("な", "na"), ("に", "ni"), ("ぬ", "nu"), ("ね", "ne"), ("の", "no"),
    ("は", "ha"), ("ひ", "hi"), ("ふ", "fu"), ("へ", "he"), ("ほ", "ho"),
    ("ま", "ma"), ("み", "mi"), ("む", "mu"), ("め", "me"), ("も", "mo"),
    ("や", "ya"), ("ゆ", "yu"), ("よ", "yo"),
    ("ら", "ra"), ("り", "ri"), ("る", "ru"), ("れ", "re"), ("ろ", "ro"),
    ("わ", "wa"), ("を", "wo"), ("ん", "n")
]

KATAKANA = [
    ("ア", "a"), ("イ", "i"), ("ウ", "u"), ("エ", "e"), ("オ", "o"),
    ("カ", "ka"), ("キ", "ki"), ("ク", "ku"), ("ケ", "ke"), ("コ", "ko"),
    ("サ", "sa"), ("シ", "shi"), ("ス", "su"), ("セ", "se"), ("ソ", "so"),
    ("タ", "ta"), ("チ", "chi"), ("ツ", "tsu"), ("テ", "te"), ("ト", "to"),
    ("ナ", "na"), ("ニ", "ni"), ("ヌ", "nu"), ("ネ", "ne"), ("ノ", "no"),
    ("ハ", "ha"), ("ヒ", "hi"), ("フ", "fu"), ("ヘ", "he"), ("ホ", "ho"),
    ("マ", "ma"), ("ミ", "mi"), ("ム", "mu"), ("メ", "me"), ("モ", "mo"),
    ("ヤ", "ya"), ("ユ", "yu"), ("ヨ", "yo"),
    ("ラ", "ra"), ("リ", "ri"), ("ル", "ru"), ("レ", "re"), ("ロ", "ro"),
    ("ワ", "wa"), ("ヲ", "wo"), ("ン", "n")
]


def show_script_grid(profile, script_name, characters):

    email = profile["email"]

    learned = get_script_progress(
        email,
        script_name
    )

    st.subheader(script_name)

    st.progress(
        len(learned) / len(characters)
    )

    st.write(
        f"Learned: **{len(learned)} / {len(characters)}**"
    )

    columns = st.columns(5)

    for index, (character, reading) in enumerate(characters):

        with columns[index % 5]:

            key = f"{script_name}_{character}"

            checked = st.checkbox(
                f"{character}  ({reading})",
                value=character in learned,
                key=key
            )

            if checked != (character in learned):

                set_character_learned(
                    email,
                    script_name,
                    character,
                    checked
                )

    return len(
        get_script_progress(email, script_name)
    )


def render_script_learning(profile):

    st.title("🇯🇵 Japanese Script Learning")

    st.write(
        "Learn Hiragana and Katakana before starting N5."
    )

    hiragana_count = show_script_grid(
        profile,
        "Hiragana",
        HIRAGANA
    )

    st.divider()

    katakana_count = show_script_grid(
        profile,
        "Katakana",
        KATAKANA
    )

    total = hiragana_count + katakana_count

    st.divider()

    st.subheader("Your Script Learning Progress")

    st.progress(total / 92)

    st.write(f"**Total learned: {total} / 92 characters**")

    if hiragana_count == 46 and katakana_count == 46:

        st.success(
            "すごい！ You completed Hiragana and Katakana!"
        )

        if st.button(
            "Unlock JLPT N5",
            use_container_width=True
        ):

            updated_profile = update_profile_level(
                profile["email"],
                "N5"
            )

            st.session_state.student_profile = updated_profile

            st.success("N5 unlocked!")

            st.rerun()

    else:

        st.info(
            "Complete all 46 Hiragana and 46 Katakana "
            "characters to unlock N5."
        )
