"""
IPA for the vocab page's IPA button: the Gemini prompt and the reply clean-up.
"""

import re

# Always Flash-Lite, for its low latency, whatever GEMINI_MODEL says
IPA_MODEL = "gemini-3.5-flash-lite"

# words.ipa is VARCHAR(255)
MAX_IPA_LENGTH = 255

# A transcription between slashes, or between square brackets
_TRANSCRIPTION = re.compile(r"/([^/\n]+)/|\[([^\[\]\n]+)\]")


def build_ipa_prompt(word):
    """Prompt asking Gemini for the American IPA of a word or phrase."""
    return (
        f'Give the IPA transcription of "{word}" in General American English. '
        "Reply with one transcription only, between slashes, for the whole word "
        "or phrase, with stress marks. No other text."
    )


def extract_ipa(reply):
    """
    The first transcription in a Gemini reply, written as /.../, or None when
    there is none or it is too long to store.
    """
    match = _TRANSCRIPTION.search(reply or "")
    if not match:
        return None
    sounds = (match.group(1) or match.group(2)).strip()
    if not sounds or len(sounds) + 2 > MAX_IPA_LENGTH:
        return None
    return f"/{sounds}/"
