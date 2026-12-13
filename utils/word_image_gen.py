"""
Pictures for the Generate Image button: the Gemini prompt, the request and the
reply clean-up. Nothing is saved here; the page previews the picture and stores
it through the usual image upload once the user keeps it.
"""

import base64
import io

import requests
from PIL import Image

# The lightest Gemini image model, chosen for speed (about 5 s a picture)
IMAGE_MODEL = "gemini-3.1-flash-lite-image"

IMAGE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{IMAGE_MODEL}:generateContent"
)

# 1K is this model's smallest size (it rejects 512). The picture is shrunk to
# this many pixels on its longer side before it goes back to the page.
MAX_SIDE = 640
JPEG_QUALITY = 85

# Seconds to wait for Gemini before giving up
TIMEOUT = 60

# A word or translation longer than this is cut, so the prompt stays a prompt
MAX_FIELD_LENGTH = 100

# Reused between requests, so later calls skip the TLS handshake
_session = requests.Session()


class ImageGenerationError(Exception):
    """Gemini answered with an error status."""


def build_image_prompt(word, translation=""):
    """Prompt asking for one plain, realistic picture of the word's meaning."""
    word = word.strip()[:MAX_FIELD_LENGTH]
    translation = (translation or "").strip()[:MAX_FIELD_LENGTH]
    meaning = f" (meaning in Chinese: {translation})" if translation else ""
    return (
        f'A simple, realistic photo that helps an English learner remember the word "{word}"{meaning}. '
        "Show one clear, typical example of it, with a plain, uncluttered background and natural light. "
        "If the word is an action, a quality or an idea, show an everyday scene that makes its meaning obvious. "
        "No text, letters, labels or captions in the picture."
    )


def request_image(api_key, prompt):
    """
    Ask Gemini for one picture. Returns the parsed JSON reply; raises
    ImageGenerationError with Gemini's own message on an error status.
    """
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": "4:3", "imageSize": "1K"},
        },
    }
    response = _session.post(
        IMAGE_URL, json=body, headers={"x-goog-api-key": api_key}, timeout=TIMEOUT
    )
    if response.status_code != 200:
        try:
            message = response.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            message = response.text[:200]
        raise ImageGenerationError(f"Gemini image error {response.status_code}: {message}")
    return response.json()


def extract_image(reply):
    """The first picture's bytes in a Gemini reply, or None when it holds none."""
    for candidate in (reply or {}).get("candidates") or []:
        for part in (candidate.get("content") or {}).get("parts") or []:
            data = (part.get("inlineData") or {}).get("data")
            if data:
                return base64.b64decode(data)
    return None


def shrink_image(raw):
    """The picture as a JPEG at most MAX_SIDE pixels on its longer side."""
    img = Image.open(io.BytesIO(raw))
    if img.mode != "RGB":
        img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=JPEG_QUALITY)
    return out.getvalue()


def to_data_url(jpeg):
    """A JPEG as a data: URL the page can show and turn back into a file."""
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
