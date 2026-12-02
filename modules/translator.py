
import argostranslate.translate


def translate_text(
    text: str,
    source_code: str,
    target_code: str
) -> str:

    if not text or not text.strip():
        return ""

    try:
        languages = argostranslate.translate.get_installed_languages()

        source_language = next(
            (lang for lang in languages if lang.code == source_code),
            None
        )

        target_language = next(
            (lang for lang in languages if lang.code == target_code),
            None
        )

        if source_language is None:
            raise RuntimeError(
                f"Source language '{source_code}' is not installed."
            )

        if target_language is None:
            raise RuntimeError(
                f"Target language '{target_code}' is not installed."
            )

        translation = source_language.get_translation(target_language)

        if translation is None:
            raise RuntimeError(
                f"Translation {source_code} -> {target_code} is unavailable."
            )

        return translation.translate(text)

    except Exception as error:
        print(f"[TRANSLATION ERROR] {error}")
        return text


def japanese_to_english(text: str) -> str:
    return translate_text(text, "ja", "en")


def english_to_japanese(text: str) -> str:
    return translate_text(text, "en", "ja")
