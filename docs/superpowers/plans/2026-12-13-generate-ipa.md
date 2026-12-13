# Generate IPA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A click on the grey IPA button generates, saves and shows the word's American IPA.

**Architecture:** `POST /api/generate-ipa` asks Gemini and returns a cleaned `/…/` string; the page saves it with the existing `PUT /api/words/<id>`. Prompt and clean-up live in `utils/ipa.py`.

**Tech Stack:** Flask, vanilla JS, pytest (Node for the JS behaviour tests).

**Spec:** `docs/superpowers/specs/2026-12-13-generate-ipa-design.md`

## Global Constraints

- American (General American) IPA, between slashes, one transcription, also for phrases.
- Model is `gemini-3.5-flash-lite`. Button keeps its size, label and colours.
- A green button never regenerates; it opens or closes the edit box.
- No JSON 500 without `report_api_error(e)`. Never write to the live database while testing.

## Review Focus

- Reply with chatter or two transcriptions: only the first `/…/` is saved.
- Reply with no transcription, or one over 255 characters: error, nothing saved.
- Word with no Latin letters (Chinese): error without calling Gemini.
- User moves to another word during generation: saved to the clicked word, screen untouched.
- Word renamed during generation: the result is discarded.

---

### Task 1: Route and reply clean-up

**Files:** Create `utils/ipa.py`, `test/test_generate_ipa.py`; modify `app.py` (after `generate_translation`).

**Interfaces:** Produces `build_ipa_prompt(word: str) -> str`, `extract_ipa(reply: str) -> str | None`, and `POST /api/generate-ipa` `{word}` -> `{success, ipa}` or `{success: false, error}` (400 no word / no Latin letters, 502 no usable IPA, 500 no key or exception).

- [ ] Write tests for `extract_ipa` and the route (cases from Review Focus), run, see them fail.
- [ ] Implement, run, see them pass. Commit.

### Task 2: Button behaviour

**Files:** Modify `static/js/app.js`, `templates/index.html` (button title), `static/css/style.css` (busy state), `CHANGELOG.md`; test in `test/test_generate_ipa.py`.

**Interfaces:** Produces `renderIpaButton()` (draws the button for `AppState.currentWord`), `handleIpaButtonClick()`, `async generateIpa()`, `AppState.ipaPending: Set<wordId>`.

- [ ] Write Node tests running the real functions with stubbed `fetch`/`Elements`, run, see them fail.
- [ ] Implement, add the changelog entry under `[Unreleased]` > Changed, run the full suite. Commit.
