
import re
import unicodedata
from janome.tokenizer import Tokenizer

tokenizer = Tokenizer()


def normalize_text(text):
    text = str(text)

    text = unicodedata.normalize("NFKC", text)

    # Remove punctuation
    text = re.sub(r"[、。！？!?]", "", text)

    # Normalize spaces
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def tokenize_japanese(text):

    text = normalize_text(text)

    # Preserve very short Japanese expressions
    if len(text) <= 3:
        return [text] if text else []

    tokens = []

    for token in tokenizer.tokenize(text):

        part_of_speech = token.part_of_speech.split(",")[0]

        if part_of_speech != "記号":
            tokens.append(token.surface)

    return tokens


def preprocess_text(text):

    normalized = normalize_text(text)

    tokens = tokenize_japanese(normalized)

    return " ".join(tokens)


if __name__ == "__main__":

    sentence = "お名前は何ですか？"

    print("Original:", sentence)
    print("Normalized:", normalize_text(sentence))
    print("Tokens:", tokenize_japanese(sentence))
    print("Processed:", preprocess_text(sentence))
