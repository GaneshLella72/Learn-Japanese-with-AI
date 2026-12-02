
const button = document.getElementById("micButton");
const statusText = document.getElementById("status");
const hint = document.getElementById("hint");
const voiceBars = document.querySelector(".voice-bars");

let stream = null;
let audioContext = null;
let source = null;
let processor = null;
let silentGain = null;

let recording = false;
let starting = false;
let releaseRequested = false;

let sequence = 0;

const TARGET_SAMPLE_RATE = 16000;

function updateStatus(message) {
    if (statusText) statusText.textContent = message;
}

function updateHint(message) {
    if (hint) hint.textContent = message;
}

function floatToPCM16(floatData) {
    const pcm = new Int16Array(floatData.length);

    for (let i = 0; i < floatData.length; i++) {
        const sample = Math.max(-1, Math.min(1, floatData[i]));

        pcm[i] = sample < 0
            ? sample * 32768
            : sample * 32767;
    }

    return pcm;
}

function resampleAudio(input, inputRate, outputRate) {
    if (inputRate === outputRate) return input;

    const ratio = inputRate / outputRate;
    const outputLength = Math.floor(input.length / ratio);
    const output = new Float32Array(outputLength);

    for (let i = 0; i < outputLength; i++) {
        const position = i * ratio;
        const index = Math.floor(position);
        const fraction = position - index;

        const sample1 = input[index] || 0;
        const sample2 = input[index + 1] || sample1;

        output[i] = sample1 + (sample2 - sample1) * fraction;
    }

    return output;
}

function sendComponentValue(value) {
    window.parent.postMessage(
        {
            isStreamlitMessage: true,
            type: "streamlit:setComponentValue",
            value: value,
            dataType: "json"
        },
        "*"
    );
}

function sendRecordingState(isRecording) {
    sendComponentValue({
        audio: "",
        mime_type: "audio/pcm;rate=16000",
        sequence: ++sequence,
        recording: isRecording,
        end: false
    });
}

function sendAudioChunk(pcm) {
    const bytes = new Uint8Array(pcm.buffer);
    let binary = "";

    const blockSize = 0x8000;

    for (let i = 0; i < bytes.length; i += blockSize) {
        binary += String.fromCharCode(
            ...bytes.subarray(i, i + blockSize)
        );
    }

    sendComponentValue({
        audio: btoa(binary),
        mime_type: "audio/pcm;rate=16000",
        sequence: ++sequence,
        recording: true,
        end: false
    });
}

function sendAudioEnd() {
    sendComponentValue({
        audio: "",
        mime_type: "audio/pcm;rate=16000",
        sequence: ++sequence,
        recording: false,
        end: true
    });
}

function cleanupAudio() {
    if (processor) {
        processor.disconnect();
        processor.onaudioprocess = null;
        processor = null;
    }

    if (source) {
        source.disconnect();
        source = null;
    }

    if (silentGain) {
        silentGain.disconnect();
        silentGain = null;
    }

    if (stream) {
        stream.getTracks().forEach(track => track.stop());
        stream = null;
    }

    if (audioContext && audioContext.state !== "closed") {
        audioContext.close().catch(() => {});
    }

    audioContext = null;
}

async function startRecording() {
    if (recording || starting) return;

    starting = true;
    releaseRequested = false;

    updateStatus("Opening microphone...");
    updateHint("PLEASE WAIT");

    try {
        if (!navigator.mediaDevices?.getUserMedia) {
            throw new Error(
                "Microphone access is not supported. Use Chrome or Edge."
            );
        }

        stream = await navigator.mediaDevices.getUserMedia({
            audio: {
                channelCount: 1,
                echoCancellation: true,
                noiseSuppression: true,
                autoGainControl: true
            }
        });

        if (releaseRequested) {
            cleanupAudio();
            starting = false;
            sendAudioEnd();
            updateStatus("Recording cancelled.");
            updateHint("HOLD TO SPEAK");
            return;
        }

        audioContext = new AudioContext({
            sampleRate: TARGET_SAMPLE_RATE
        });

        await audioContext.resume();

        if (releaseRequested) {
            cleanupAudio();
            starting = false;
            sendAudioEnd();
            updateStatus("Recording cancelled.");
            updateHint("HOLD TO SPEAK");
            return;
        }

        const actualSampleRate = audioContext.sampleRate;

        source = audioContext.createMediaStreamSource(stream);

        processor = audioContext.createScriptProcessor(
            4096,
            1,
            1
        );

        processor.onaudioprocess = event => {
            if (!recording) return;

            const input = event.inputBuffer.getChannelData(0);

            const converted = resampleAudio(
                input,
                actualSampleRate,
                TARGET_SAMPLE_RATE
            );

            const pcm = floatToPCM16(converted);

            if (pcm.length > 0) {
                sendAudioChunk(pcm);
            }
        };

        silentGain = audioContext.createGain();
        silentGain.gain.value = 0;

        source.connect(processor);
        processor.connect(silentGain);
        silentGain.connect(audioContext.destination);

        recording = true;
        starting = false;

        button.classList.add("recording");
        voiceBars.classList.add("active");

        updateStatus("Listening! Speak Japanese or English.");
        updateHint("RELEASE TO SEND");

    } catch (error) {
        starting = false;
        recording = false;

        cleanupAudio();

        sendAudioEnd();

        updateStatus("Microphone error: " + error.message);
        updateHint("CHECK MICROPHONE PERMISSION");
    }
}

function stopRecording() {
    if (starting) {
        releaseRequested = true;
        sendAudioEnd();
        return;
    }

    if (!recording) return;

    recording = false;

    button.classList.remove("recording");
    voiceBars.classList.remove("active");

    cleanupAudio();

    sendAudioEnd();

    updateStatus("Audio sent to Pingo AI.");
    updateHint("READY FOR NEXT MESSAGE");
}

button.addEventListener("pointerdown", event => {
    event.preventDefault();

    try {
        button.setPointerCapture(event.pointerId);
    } catch (error) {}

    // Pause Pingo as soon as the button is pressed.
    sendRecordingState(true);

    startRecording();
});

button.addEventListener("pointerup", event => {
    event.preventDefault();
    stopRecording();
});

button.addEventListener("pointercancel", stopRecording);
button.addEventListener("lostpointercapture", stopRecording);

window.addEventListener("beforeunload", () => {
    cleanupAudio();
});

window.parent.postMessage(
    {
        isStreamlitMessage: true,
        type: "streamlit:componentReady",
        apiVersion: 1
    },
    "*"
);

window.parent.postMessage(
    {
        isStreamlitMessage: true,
        type: "streamlit:setFrameHeight",
        height: 260
    },
    "*"
);
