
import streamlit as st

from modules.sentence_practice import (
    get_random_sentence,
    get_sentence_count
)

from modules.text_to_speech import generate_speech


def render_sentence_practice():

    st.header("日本語 Sentence Practice")
    st.caption("Learn Japanese through real-world sentences.")

    # Initialize session state
    if "practice_sentence" not in st.session_state:
        st.session_state.practice_sentence = get_random_sentence()

    if "show_translation" not in st.session_state:
        st.session_state.show_translation = False

    sentence = st.session_state.practice_sentence

    st.info(f"Available practice sentences: {get_sentence_count()}")

    st.subheader("Translate this sentence")

    st.markdown(
        f"<div style='font-size:28px; text-align:center; "
        f"padding:25px; background-color:#eeeeee; "
        f"border-radius:12px; color:#222222;'>"
        f"{sentence['japanese']}</div>",
        unsafe_allow_html=True
    )

    st.write("")

    col1, col2 = st.columns(2)

    with col1:
        if st.button("🔊 Listen", use_container_width=True):
            with st.spinner("Generating Japanese audio..."):
                audio = generate_speech(sentence["japanese"])

            if audio:
                st.audio(audio, format="audio/mp3")
            else:
                st.warning("Audio generation failed. Check your internet connection.")

    with col2:
        if st.button("🌐 Show Translation", use_container_width=True):
            st.session_state.show_translation = (
                not st.session_state.show_translation
            )

    if st.session_state.show_translation:
        st.success(sentence["english"])

    st.divider()

    if st.button("➡️ Next Sentence", use_container_width=True):
        st.session_state.practice_sentence = get_random_sentence()
        st.session_state.show_translation = False
        st.rerun()
