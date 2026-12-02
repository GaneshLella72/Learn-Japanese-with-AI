
import threading
import queue

from google import genai
from google.genai import types


visual_queue = queue.Queue()


def should_generate_visual(text):

    text = (text or "").lower()

    keywords = [
        "kanji", "hiragana", "katakana",
        "stroke order", "how to write",
        "show me", "draw", "generate an image",
        "show an image", "visual explanation",
        "diagram", "picture", "writing",
        "漢字", "ひらがな", "カタカナ",
        "書き方", "筆順", "見せて", "描いて"
    ]

    return any(word in text for word in keywords)


def generate_visual_image(text, api_key, level):

    try:

        client = genai.Client(api_key=api_key)

        prompt = f"""
Create a clear educational Japanese language visual.

Student level: {level}

Student request:
{text}

If the request is about writing a Japanese character:
- Show the requested character prominently.
- Include its Japanese reading.
- Include its meaning.
- Show a numbered stroke-order teaching illustration.
- Use a clean white background.
- Make the diagram easy for a Japanese learner to understand.
- Keep labels clear and readable.

If the request is about another topic:
Create a useful educational diagram or illustration
that directly explains the requested topic.

Do not add unrelated decorations.
"""

        response = client.models.generate_content(
            model="gemini-3.1-flash-image",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"]
            )
        )

        for part in response.parts:

            if part.inline_data:

                image_data = part.inline_data.data

                visual_queue.put({
                    "image": image_data,
                    "request": text
                })

                return

        visual_queue.put({
            "error": "Gemini did not return an image."
        })

    except Exception as error:

        visual_queue.put({
            "error": str(error)
        })


def start_visual_generation(text, api_key, level):

    if not should_generate_visual(text):
        return

    thread = threading.Thread(
        target=generate_visual_image,
        args=(text, api_key, level),
        daemon=True
    )

    thread.start()
