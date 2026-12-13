"""
Prompts for generating example sentences, chosen by the Gemini model in use.

Only two models are used in the app:
- gemini-3.5-flash-lite (the default): noun-aware prompt. A noun or noun phrase
  gets a sentence that explains what it is; any other word gets a plain
  daily-life sentence.
- gemini-4-hydrogen: plain IELTS-level sentence, with no noun distinction.

Any other model name (for example from a stale browser tab) gets the plain
prompt, which needs nothing from the model beyond following instructions.
"""

MODEL_HYDROGEN = "gemini-4-hydrogen"
MODEL_FLASH_LITE = "gemini-3.5-flash-lite"

# The word is substituted with str.replace, not str.format, so a word that
# contains braces cannot break the template.
NOUN_AWARE_PROMPT = """You write one example sentence for an English vocabulary learner at an intermediate level (about CEFR B1-B2).

Target word or phrase: "{word}"

The most important rule: your sentence MUST contain "{word}" itself. This applies to every kind of word, nouns included. A sentence that only describes or hints at "{word}" without writing it is wrong.

Rules:
- Use "{word}" exactly as written, including every word as shown. Do not change its form or use only part of it.
- If "{word}" is a noun or noun phrase (a thing, concept, person, place or technical term), write ONE sentence that names "{word}" and then explains what it is, so the learner can understand its meaning from the sentence alone. Example for "umbrella": An umbrella is a folding frame covered with fabric that you hold over your head to stay dry in the rain.
- Otherwise (a verb, adjective, adverb, idiom, phrasal verb or any other kind of word), write ONE plain, natural sentence about an everyday situation that uses "{word}", where the context makes the meaning clear.
- If the word can be used as both a noun and something else, use its most common meaning.
- Apart from the target, use simple, common vocabulary. Keep the sentence to about 25 words or fewer.
- Before answering, check that "{word}" appears in your sentence. If it does not, write the sentence again.
- Output only the sentence, with no quotes, labels or explanation."""

PLAIN_IELTS_PROMPT = """Create a natural English sentence that uses the EXACT word or phrase "{word}" (including all words as shown). You must use "{word}" exactly as written, not variations or partial matches. Write at IELTS level (about band 6-7, CEFR B2): clear and natural, a little more developed than everyday basics, but with no obscure vocabulary. Use a single sentence of about 15 to 25 words. Show the word used naturally in context; do not define it. Only output the sentence, nothing else."""


RETRY_NOTE = """

Your last answer was: {sentence}
It was rejected because it does not contain "{word}". Write a different sentence that contains "{word}"."""


VARIETY_NOTE = """

The learner already has these example sentences for "{word}":
{sentences}
Your new sentence must be clearly different from all of them: a different situation, a different subject and a different sentence structure. Do not start the same way or reuse their key phrases. Keep the same everyday meaning of "{word}" and the same level. All the rules above still apply."""

# How many saved sentences are shown to the model, newest last, and how much of
# each: enough to steer it away from them without growing the prompt for ever.
MAX_EXISTING_SENTENCES = 8
MAX_EXISTING_LENGTH = 300


def build_retry_prompt(prompt, word, sentence):
    """The prompt again, saying why the last sentence was rejected."""
    return prompt + RETRY_NOTE.replace("{word}", word).replace("{sentence}", sentence)


def build_sample_prompt(model, word, existing=None):
    """
    Build the example-sentence prompt for a model and a word.

    Args:
        model: Gemini model name from the request or config
        word: The word or phrase to use in the sentence
        existing: The word's current example sentences, which the new one
            should differ from. Anything but a list of text is ignored.

    Returns:
        The full prompt text
    """
    template = NOUN_AWARE_PROMPT if model == MODEL_FLASH_LITE else PLAIN_IELTS_PROMPT
    prompt = template.replace("{word}", word)

    if not isinstance(existing, list):
        return prompt
    # One line each, so a stored sentence cannot pose as a new instruction line
    sentences = [" ".join(s.split())[:MAX_EXISTING_LENGTH] for s in existing if isinstance(s, str)]
    sentences = [s for s in sentences if s][-MAX_EXISTING_SENTENCES:]
    if not sentences:
        return prompt
    listed = "\n".join(f"- {s}" for s in sentences)
    # {word} first, so braces inside a stored sentence are left alone
    return prompt + VARIETY_NOTE.replace("{word}", word).replace("{sentences}", listed)
