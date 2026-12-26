"""A generated sample sentence must contain the word it is meant to show."""
import pytest

import app as module
from utils.sample_prompts import build_sample_prompt
from utils.word_match import sentence_uses_word

MISSING = 'The politician won the election by making big promises to ordinary workers.'
GOOD = 'A populist claims to speak for ordinary people against a powerful elite.'


@pytest.mark.parametrize('word, sentence', [
    ('populist', GOOD),
    ('populist', 'Populists often blame the elite.'),
    ('Populist', "The populist's speech drew a large crowd."),
    ('give up', 'She gave up smoking last year.'),
    ('stop', 'The bus stopped near the park.'),
    ('carry', 'He carries the bags upstairs.'),
    ('make', 'They are making dinner.'),
    ('lie', 'The cat is lying on the sofa.'),
    ('panic', 'Nobody panicked during the fire drill.'),
    ('knife', 'Keep the knives in the drawer.'),
    ('criterion', 'Price was one of our criteria.'),
    ('analysis', 'Both analyses reached the same result.'),
    ('mouse', 'We found mice in the shed.'),
    ('check and balance', 'Courts are one of the checks and balances.'),
    ('zero-day exploit', 'The hackers used a zero day exploit.'),
    ('naïve', 'It was naive to trust him.'),
    ("Zeno's paradox", 'Zeno’s paradox still puzzles students.'),
    ("clear one's name", 'He fought for years to clear his name.'),
    ('pat sb. on the back', 'Her boss patted her on the back.'),
    ('bring sb up to speed', 'Let me bring the new intern up to speed.'),
    ('think to oneself', 'She thought to herself that it was late.'),
    ('check...off the list', 'I checked milk off the list.'),
    ('a little something', 'I brought you a little something.'),
    ("ruffle sb's feathers", "I didn't mean to ruffle Arthur's feathers."),
    ('data modelling', 'Data modeling shows how tables relate.'),
    ('tokenized', 'A tokenised asset lives on a blockchain.'),
    ('to tick someone off', 'His late replies tick me off.'),
    ('Anti-lock Braking System （ABS）', 'The car has ABS to stop its wheels locking.'),
    ('BCI (brain computer interface)', 'A brain computer interface can move a cursor.'),
    ('民粹', '他是一个民粹主义者。'),
    # A Chinese word gets an English sentence, which cannot be checked
    ('魔法师', 'The famous enchanter lives in a tall tower.'),
    ('Cancun（地名）', 'We spent a week in Cancun.'),
    ('autocorrect', 'Auto-correct changed my message.'),
    ('non-trivial', 'This is a nontrivial finding.'),
    ('bum out', "Don't let that bad grade bum you out."),
    ('put in perspective', 'To put the challenge in perspective, think of the past.'),
])
def test_accepts_the_word_and_its_forms(word, sentence):
    assert sentence_uses_word(sentence, word)


@pytest.mark.parametrize('word, sentence', [
    ('populist', MISSING),
    ('populist', 'Populism is on the rise.'),
    ('give up', 'She gave the book to me and stood up.'),
    ('cat', 'Choose a category first.'),
    ('pat sb. on the back', 'He came back.'),
    ('something', 'He left early.'),
    ('Cancun（地名）', 'We spent a week in Mexico.'),
    ('populist', ''),
])
def test_rejects_a_sentence_without_the_word(word, sentence):
    assert not sentence_uses_word(sentence, word)


def reply(text):
    message = type('Message', (), {'content': text})()
    return type('Response', (), {'choices': [type('Choice', (), {'message': message})()]})()


@pytest.fixture
def generate(monkeypatch):
    """POST /api/generate-sample with Gemini answering the given replies in turn."""
    prompts = []

    def run(*replies, **extra):
        queue = list(replies)

        def fake_completion(client, model, prompt, trace_name, **kwargs):
            prompts.append(prompt)
            return reply(queue.pop(0))

        monkeypatch.setattr(module, 'create_gemini_completion', fake_completion)
        monkeypatch.setattr(module, 'OpenAI', lambda **kw: object())
        monkeypatch.setitem(module.app.config, 'TESTING', True)
        monkeypatch.setitem(module.app.config, 'GEMINI_API_KEY', 'test-key')
        client = module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        return client.post('/api/generate-sample', json={'word': 'populist', **extra})

    run.prompts = prompts
    return run


def test_retries_until_the_sentence_has_the_word(generate):
    response = generate(MISSING, GOOD)
    assert response.get_json() == {'success': True, 'sentence': GOOD}
    assert len(generate.prompts) == 2
    # The retry tells Gemini what was wrong with its last sentence
    assert MISSING in generate.prompts[1]


def test_a_good_first_reply_is_not_retried(generate):
    assert generate(GOOD).status_code == 200
    assert len(generate.prompts) == 1


def test_gives_an_error_and_no_sentence_after_three_misses(generate):
    response = generate(MISSING, MISSING, MISSING)
    body = response.get_json()
    assert response.status_code == 502
    assert body['success'] is False
    assert 'sentence' not in body
    assert '"populist"' in body['error']
    assert len(generate.prompts) == 3


def test_empty_replies_are_retried_then_reported(generate):
    response = generate('', '', '')
    assert response.status_code == 502
    assert response.get_json()['error'] == 'Gemini returned empty response'


def test_existing_sentences_are_shown_so_the_next_one_differs(generate):
    generate(MISSING, GOOD, existing=['Populists blame the elite.'])
    first, retry = generate.prompts
    assert '- Populists blame the elite.' in first
    assert 'clearly different' in first
    # The retry keeps them as well
    assert '- Populists blame the elite.' in retry


@pytest.mark.parametrize('existing', [None, [], ['', '  '], [1, None], 'not a list', {'a': 'b'}])
def test_without_usable_sentences_the_prompt_is_unchanged(existing):
    for model in ('gemini-3.5-flash-lite', 'gemini-4-hydrogen'):
        assert build_sample_prompt(model, 'populist', existing) == build_sample_prompt(model, 'populist')


def test_existing_sentences_are_limited_and_kept_to_one_line_each():
    existing = [f'Sentence {n}.' for n in range(20)] + ['Two\nlines {word}', 'x' * 1000]
    prompt = build_sample_prompt('gemini-3.5-flash-lite', 'populist', existing)
    assert 'Sentence 13.' not in prompt
    assert '- Sentence 14.' in prompt
    assert '- Two lines {word}' in prompt
    assert 'x' * 300 in prompt
    assert 'x' * 301 not in prompt
