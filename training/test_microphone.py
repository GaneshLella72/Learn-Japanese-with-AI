
import streamlit as st
import tempfile
import os

from streamlit_mic_recorder import mic_recorder
from modules.speech_to_text import transcribe_audio

st.set_page_config(
    page_title="Nihongo AI - Voice Test",
    page_icon="🎌",
    layout="centered"
)

# Preserve data across Streamlit reruns
if "recorded_audio" not in st.session_state:
    st.session_state.recorded_audio = None

if "recognized_text" not in st.session_state:
    st.session_state.recognized_text = None

st.title("🎌 Nihongo AI")
st.subheader("Japanese Voice Recognition Test")

st.write("Speak a Japanese sentence using your microphone.")

st.info("Example: こんにちは (Konnichiwa)")

# Microphone
audio = mic_recorder(
    start_prompt="🎤 Start Recording",
    stop_prompt="⏹️ Stop Recording",
    just_once=True,
    use_container_width=True,
    key="japanese_voice_test"
)

# Save recording immediately
if audio and audio.get("bytes"):
    st.session_state.recorded_audio = audio["bytes"]
    st.session_state.recognized_text = None

# Display saved recording
if st.session_state.recorded_audio:

    st.success("Recording captured successfully!")

    st.audio(
        st.session_state.recorded_audio,
        format="audio/wav"
    )

    if st.button("Convert Speech to Japanese Text"):

        temp_path = None

        try:
            with tempfile.NamedTemporaryFile(
                suffix=".wav",
                delete=False
            ) as temp_audio:

                temp_audio.write(
                    st.session_state.recorded_audio
                )

                temp_path = temp_audio.name

            with st.spinner(
                "Whisper is recognizing your Japanese speech..."
            ):

                recognized_text = transcribe_audio(temp_path)

            st.session_state.recognized_text = recognized_text

        except Exception as error:
            st.error(f"Recognition error: {error}")

        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    # Display result
    if st.session_state.recognized_text:

        st.success("Speech recognition completed!")

        st.subheader("Recognized Japanese Text")

        st.title(st.session_state.recognized_text)

    elif st.session_state.recognized_text == "":
        st.warning("No speech was recognized. Please try again.")

else:
    st.info("Click Start Recording to begin.")
