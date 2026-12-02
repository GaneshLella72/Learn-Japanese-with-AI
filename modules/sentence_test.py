import streamlit as st

from modules.sentence_practice_ui import render_sentence_practice

st.set_page_config(
    page_title="Nihongo AI - Sentence Practice",
    page_icon="🇯🇵"
)

st.title("Nihongo AI")

render_sentence_practice()