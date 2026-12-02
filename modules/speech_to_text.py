
import whisper
from functools import lru_cache


# ==========================================
# 1. LOAD WHISPER MODEL
# ==========================================

@lru_cache(maxsize=1)
def load_whisper_model():

    print("Loading Whisper Base model...")

    model = whisper.load_model("base")

    print("Whisper Base model loaded successfully!")

    return model


# ==========================================
# 2. JAPANESE SPEECH RECOGNITION
# ==========================================

def transcribe_audio(audio_file):

    try:

        # Load the model
        model = load_whisper_model()

        print("Processing Japanese audio...")

        # Convert speech into Japanese text
        result = model.transcribe(
            audio_file,
            language="ja",
            task="transcribe",
            fp16=False,
            temperature=0,
            condition_on_previous_text=False,
            verbose=False
        )

        # Extract recognized text
        recognized_text = result["text"].strip()

        print("Recognition completed!")
        print("Recognized Japanese:", recognized_text)

        return recognized_text

    except Exception as error:

        print("Speech recognition error:", error)

        return None


# ==========================================
# 3. TEST MODULE
# ==========================================

if __name__ == "__main__":

    print("Nihongo AI - Japanese Speech Recognition")

    model = load_whisper_model()

    print("Model is ready!")
