
import threading

import av
import numpy as np
import torch
import streamlit as st

from silero_vad import load_silero_vad
from streamlit_webrtc import webrtc_streamer, WebRtcMode


# ==========================================
# CONFIGURATION
# ==========================================

SAMPLE_RATE = 16000
CHUNK_SIZE = 512

# Silero speech probability threshold
VAD_THRESHOLD = 0.65

# Require 2 consecutive speech-positive chunks
REQUIRED_SPEECH_CHUNKS = 2

torch.set_num_threads(1)


# ==========================================
# LOAD SILERO VAD MODEL
# ==========================================

@st.cache_resource
def load_vad_model():
    model = load_silero_vad()
    model.eval()
    return model


vad_model = load_vad_model()


# ==========================================
# AUDIO PROCESSING
# ==========================================

processing_lock = threading.Lock()
stats_lock = threading.Lock()

resampler = av.AudioResampler(
    format="fltp",
    layout="mono",
    rate=SAMPLE_RATE
)

audio_buffer = bytearray()

consecutive_speech_chunks = 0


# ==========================================
# AUDIO STATISTICS
# ==========================================

audio_data = {
    "total_frames": 0,
    "total_chunks": 0,
    "speech_frames": 0,
    "silence_frames": 0,
    "speech_probability": 0.0,
    "current_voice": False,
}


# ==========================================
# SILERO VAD CALLBACK
# ==========================================

def audio_frame_callback(frame):

    global consecutive_speech_chunks

    try:

        with processing_lock:

            # Count incoming microphone frames
            with stats_lock:
                audio_data["total_frames"] += 1

            # Convert browser audio to mono 16 kHz float audio
            converted_frames = resampler.resample(frame)

            for converted_frame in converted_frames:

                samples = converted_frame.to_ndarray().reshape(-1)

                samples = samples.astype(np.float32)

                # Add audio samples to buffer
                audio_buffer.extend(samples.tobytes())

            # Process complete 512-sample chunks
            chunk_bytes = CHUNK_SIZE * 4

            while len(audio_buffer) >= chunk_bytes:

                raw_chunk = bytes(audio_buffer[:chunk_bytes])

                del audio_buffer[:chunk_bytes]

                samples = np.frombuffer(
                    raw_chunk,
                    dtype=np.float32
                ).copy()

                audio_tensor = torch.from_numpy(samples)

                # Predict speech probability
                with torch.inference_mode():

                    probability = vad_model(
                        audio_tensor,
                        SAMPLE_RATE
                    ).item()

                # Speech decision
                if probability >= VAD_THRESHOLD:

                    consecutive_speech_chunks += 1

                else:

                    consecutive_speech_chunks = 0

                is_speech = (
                    consecutive_speech_chunks
                    >= REQUIRED_SPEECH_CHUNKS
                )

                # Update statistics
                with stats_lock:

                    audio_data["total_chunks"] += 1

                    audio_data["speech_probability"] = probability

                    audio_data["current_voice"] = is_speech

                    if is_speech:

                        audio_data["speech_frames"] += 1

                    else:

                        audio_data["silence_frames"] += 1

    except Exception as error:

        print("Silero VAD processing error:", error)

    return frame


# ==========================================
# STREAMLIT USER INTERFACE
# ==========================================

def render_audio_test():

    st.title("Nihongo AI - Silero Voice Detection")

    st.write(
        "Silero VAD detects speech using a neural network."
    )

    st.caption(
        "Keep quiet for 10 seconds with your fan running, "
        "then speak normally."
    )

    ctx = webrtc_streamer(

        key="nihongo-silero-vad-v1",

        mode=WebRtcMode.SENDONLY,

        audio_frame_callback=audio_frame_callback,

        media_stream_constraints={
            "audio": {
                "echoCancellation": True,
                "noiseSuppression": True,
                "autoGainControl": True,
            },
            "video": False,
        },

        rtc_configuration={
            "iceServers": [
                {
                    "urls": [
                        "stun:stun.l.google.com:19302"
                    ]
                }
            ]
        },
    )

    if ctx.state.playing:

        st.success("Microphone connected!")

        # Automatically refresh every second
        @st.fragment(run_every="1s")
        def live_metrics():

            with stats_lock:

                total = audio_data["total_frames"]
                chunks = audio_data["total_chunks"]
                speech = audio_data["speech_frames"]
                silence = audio_data["silence_frames"]

                probability = audio_data["speech_probability"]
                voice = audio_data["current_voice"]

            st.metric(
                "Total microphone frames",
                total
            )

            st.metric(
                "Processed audio chunks",
                chunks
            )

            st.metric(
                "Detected speech chunks",
                speech
            )

            st.metric(
                "Non-speech chunks",
                silence
            )

            st.metric(
                "Speech probability",
                round(probability, 3)
            )

            if voice:

                st.success("Voice activity detected!")

            else:

                st.info("No speech detected.")

        live_metrics()

    else:

        st.info(
            "Press START to activate your microphone."
        )


