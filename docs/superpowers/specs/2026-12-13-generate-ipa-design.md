# Generate IPA from the IPA button

Status: approved 2026-12-13.

## Intent

The IPA button on the vocab card (`#ipaWordBtn`) generates the word's IPA with one click,
instead of only opening a box to type it.

## Behaviour

| Button | Click does |
|---|---|
| Grey (no IPA) | Generates American (General American) IPA with Gemini, saves it, shows it beside the word, turns green |
| Green (has IPA) | Opens or closes the edit box with the current IPA; Enter saves over it. Never regenerates |

- Same size, label and colours as today, in every theme.
- While generating, the button is disabled and shows `…`.
- On failure: an error message, nothing saved, button stays grey.
- Clearing the box and pressing Enter removes the IPA, so the next click generates again.
- A word with no IPA cannot be typed by hand until generation has succeeded once.
- If the user moves to another word during generation, the result is saved to the word
  that was clicked and the word on screen is left alone.
- Format: one transcription between slashes, also for phrases, e.g. `/ˈskɛdʒul/`.

## Non-goals

- The Add New Word window, the quiz page, bulk generation, British pronunciation.

## Approaches

Only one sensible way: a new `POST /api/generate-ipa` route that asks
`gemini-3.5-flash-lite` (pinned for low latency, whatever `GEMINI_MODEL` says) and returns the text, which the page saves through the
same update call a typed IPA uses. Gemini is already set up this way for translations
and sample sentences. A dictionary lookup was offered and declined: more code, an
outside service, and no phrases.

## Left to the builder

The prompt, the reply clean-up, error wording and tests.
