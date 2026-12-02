
import io
from gtts import gTTS


def generate_speech(text):
    """
    Convert Japanese text into speech.
    Returns MP3 audio bytes.
    """

    try:
        audio_buffer = io.BytesIO()

        tts = gTTS(
            text=text,
            lang="ja",
            slow=False
        )

        tts.write_to_fp(audio_buffer)

        audio_buffer.seek(0)

        return audio_buffer.getvalue()

    except Exception as error:
        print("Text-to-speech error:", error)
        return None

