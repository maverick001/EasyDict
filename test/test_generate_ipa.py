"""Generating a word's IPA from the IPA button on the vocab page."""

import os

os.environ.setdefault('SKIP_DB', 'true')

import pytest

import app as module
from utils.ipa import build_ipa_prompt, extract_ipa


@pytest.mark.parametrize('reply, ipa', [
    ('/ˈskɛdʒul/', '/ˈskɛdʒul/'),
    ('  /ˈskɛdʒul/\n', '/ˈskɛdʒul/'),
    ('The IPA for "schedule" is /ˈskɛdʒul/.', '/ˈskɛdʒul/'),
    ('**/ˈskɛdʒul/**', '/ˈskɛdʒul/'),
    ('[ˈskɛdʒul]', '/ˈskɛdʒul/'),
    # Only the first of two pronunciations
    ('/ˈrɛkərd/, /rɪˈkɔrd/', '/ˈrɛkərd/'),
    # One transcription for a whole phrase
    ('/ɪnˌvaɪrənˈmɛntəl nɔɪz/', '/ɪnˌvaɪrənˈmɛntəl nɔɪz/'),
])
def test_extracts_one_transcription(reply, ipa):
    assert extract_ipa(reply) == ipa


@pytest.mark.parametrize('reply', [
    '',
    None,
    'I cannot transcribe that.',
    'schedule',
    '//',
    '/ /',
    '/' + 'a' * 254 + '/',  # longer than the ipa column
])
def test_rejects_a_reply_without_usable_ipa(reply):
    assert extract_ipa(reply) is None


def test_prompt_asks_for_american_ipa_of_the_word():
    prompt = build_ipa_prompt('schedule')
    assert '"schedule"' in prompt
    assert 'General American' in prompt


def reply(text):
    message = type('Message', (), {'content': text})()
    return type('Response', (), {'choices': [type('Choice', (), {'message': message})()]})()


@pytest.fixture
def generate(monkeypatch):
    """POST /api/generate-ipa with Gemini giving the reply (or raising it)."""
    calls = []

    def run(answer, payload=None, key='test-key'):
        def fake_completion(client, model, prompt, trace_name):
            calls.append((model, prompt))
            if isinstance(answer, Exception):
                raise answer
            return reply(answer)

        monkeypatch.setattr(module, 'create_gemini_completion', fake_completion)
        monkeypatch.setattr(module, 'OpenAI', lambda **kw: object())
        monkeypatch.setitem(module.app.config, 'TESTING', True)
        monkeypatch.setitem(module.app.config, 'GEMINI_API_KEY', key)
        client = module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        return client.post('/api/generate-ipa',
                           json={'word': 'schedule'} if payload is None else payload)

    run.calls = calls
    return run


def test_route_returns_the_ipa(generate):
    response = generate('/ˈskɛdʒul/')
    assert response.get_json() == {'success': True, 'ipa': '/ˈskɛdʒul/'}
    assert generate.calls[0][0] == module.app.config['GEMINI_MODEL']


def test_route_reports_an_unusable_reply(generate):
    response = generate('No idea.')
    assert response.status_code == 502
    assert response.get_json()['success'] is False
    assert 'ipa' not in response.get_json()


@pytest.mark.parametrize('payload', [{}, {'word': '  '}, {'word': '瀑布'}])
def test_route_does_not_ask_gemini_about_a_word_it_cannot_transcribe(generate, payload):
    response = generate('/x/', payload=payload)
    assert response.status_code == 400
    assert response.get_json()['success'] is False
    assert generate.calls == []


def test_route_without_an_api_key(generate):
    response = generate('/x/', key=None)
    assert response.status_code == 500
    assert 'GOOGLE_API_KEY' in response.get_json()['error']


def test_route_reports_a_failed_call(generate, monkeypatch):
    reported = []
    monkeypatch.setattr(module, 'report_api_error', reported.append)
    response = generate(RuntimeError('boom'))
    assert response.status_code == 500
    assert response.get_json() == {'success': False, 'error': 'boom'}
    assert len(reported) == 1
