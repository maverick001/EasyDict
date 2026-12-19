"""Generating a word's IPA from the IPA button on the vocab page."""

import json
import os
import re
import shutil
import subprocess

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


def test_route_returns_the_ipa(generate, monkeypatch):
    # IPA stays on Flash-Lite whatever the general model setting says
    monkeypatch.setitem(module.app.config, 'GEMINI_MODEL', 'gemini-4-hydrogen')
    response = generate('/ˈskɛdʒul/')
    assert response.get_json() == {'success': True, 'ipa': '/ˈskɛdʒul/'}
    assert generate.calls[0][0] == 'gemini-3.5-flash-lite'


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


# ---- The button, run in Node ----

def read(*parts):
    with open(os.path.join(module.app.root_path, *parts), encoding='utf-8') as f:
        return f.read()


# Stand-ins for the page. `scenario` then drives the real functions from app.js.
HARNESS = """
const log = { requests: [], errors: [], dropdownToggles: 0, history: [], aligned: 0 };
const classes = new Set();
const Elements = {
    ipaWordBtn: {
        textContent: 'IPA', title: '', disabled: false, offsetWidth: 41, style: {},
        classList: {
            toggle(name, on) { on ? classes.add(name) : classes.delete(name); },
        },
    },
    ipaInput: { value: '' },
    wordIpaDisplay: { textContent: '' },
};
const AppState = { currentWord: { id: 1, word: 'schedule', ipa: null }, ipaPending: new Set() };
const replies = [];
let onRequest = () => {};
async function fetch(url, options) {
    log.requests.push([options.method, url, JSON.parse(options.body)]);
    onRequest(url);
    const next = replies.shift();
    if (next instanceof Error) throw next;
    return { json: async () => next };
}
function showError(message) { log.errors.push(message); }
function toggleIpaDropdown() { log.dropdownToggles += 1; }
function loadWordHistory(id) { log.history.push(id); }
function alignWordCategories() { log.aligned += 1; }
function snapshot() {
    const button = Elements.ipaWordBtn;
    return {
        ...log, green: classes.has('btn-ipa-has-content'), text: button.textContent,
        disabled: button.disabled, width: button.style.width || '', title: button.title,
        shown: Elements.wordIpaDisplay.textContent, input: Elements.ipaInput.value,
        ipa: AppState.currentWord.ipa,
    };
}
"""

OK_GENERATED = "{ success: true, ipa: '/x/' }"


def run_js(scenario):
    node = shutil.which('node')
    if not node:
        pytest.skip('node not installed')
    source = read('static', 'js', 'app.js')
    functions = ''.join(
        js_function(source, name)
        for name in ('showWordIpa', 'renderIpaButton', 'handleIpaButtonClick', 'generateIpa')
    )
    script = f'{HARNESS}\n{functions}\n(async () => {{ {scenario}\nconsole.log(JSON.stringify(snapshot())); }})();'
    result = subprocess.run([node, '-e', script], capture_output=True, text=True,
                            encoding='utf-8', timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def js_function(source, name):
    """A top-level function from app.js, up to its closing brace."""
    match = re.search(rf'^(?:async )?function {name}\(.*?^\}}', source, re.M | re.S)
    assert match, f'app.js has no function {name}'
    return match.group(0) + '\n'


def test_a_grey_click_generates_saves_and_shows_the_ipa():
    state = run_js(f"replies.push({OK_GENERATED}, {{ success: true }}); await handleIpaButtonClick();")
    assert state['requests'] == [
        ['POST', '/api/generate-ipa', {'word': 'schedule'}],
        ['PUT', '/api/words/1', {'ipa': '/x/'}],
    ]
    assert (state['ipa'], state['shown'], state['input']) == ('/x/', '/x/', '/x/')
    assert state['green'] and state['text'] == 'IPA' and not state['disabled']
    assert state['width'] == ''
    assert state['history'] == [1]
    assert state['aligned'] == 1  # the IPA moves the word, so the categories re-centre
    assert state['dropdownToggles'] == 0


def test_a_green_click_only_toggles_the_edit_box():
    state = run_js("AppState.currentWord.ipa = '/old/'; await handleIpaButtonClick();")
    assert state['requests'] == []
    assert state['dropdownToggles'] == 1


def test_the_button_is_busy_and_keeps_its_width_while_generating():
    state = run_js(f"""
        replies.push({OK_GENERATED}, {{ success: true }});
        let during;
        onRequest = (url) => {{ during = during || snapshot(); }};
        await handleIpaButtonClick();
        const button = Elements.ipaWordBtn;
        button.textContent = during.text; button.disabled = during.disabled; button.style.width = during.width;
    """)
    assert (state['text'], state['disabled'], state['width']) == ('…', True, '41px')


@pytest.mark.parametrize('replies, error', [
    ("{ success: false, error: 'no luck' }", 'no luck'),
    ("new Error('offline')", 'Network error while generating IPA'),
    (f"{OK_GENERATED}, {{ success: false, error: 'db down' }}", 'db down'),
])
def test_a_failure_leaves_the_button_grey_and_usable(replies, error):
    state = run_js(f"replies.push({replies}); await handleIpaButtonClick();")
    assert state['errors'] == [error]
    assert not state['green'] and not state['disabled'] and state['text'] == 'IPA'
    assert state['ipa'] is None and state['shown'] == ''
    assert state['title'] == 'Generate IPA'


def test_moving_to_another_word_saves_to_the_clicked_word_only():
    state = run_js(f"""
        replies.push({OK_GENERATED}, {{ success: true }});
        onRequest = (url) => {{
            if (url !== '/api/generate-ipa') return;
            AppState.currentWord = {{ id: 2, word: 'other', ipa: null }};
            renderIpaButton();
        }};
        await handleIpaButtonClick();
    """)
    assert state['requests'][1] == ['PUT', '/api/words/1', {'ipa': '/x/'}]
    assert state['ipa'] is None and state['shown'] == '' and not state['green']
    assert state['text'] == 'IPA' and not state['disabled']
    assert state['history'] == []


def test_a_word_renamed_during_generation_gets_no_ipa():
    state = run_js(f"""
        replies.push({OK_GENERATED});
        onRequest = () => {{ AppState.currentWord.word = 'timetable'; }};
        await handleIpaButtonClick();
    """)
    assert [request[0] for request in state['requests']] == ['POST']
    assert state['ipa'] is None and not state['green'] and not state['disabled']


def test_the_button_is_wired_up():
    source = read('static', 'js', 'app.js')
    assert "Elements.ipaWordBtn.addEventListener('click', handleIpaButtonClick);" in source
    assert 'renderIpaButton();' in js_function(source, 'displayWord')
    assert 'renderIpaButton();' in js_function(source, 'saveIpa')


# ---- Saving an edit from a phone keyboard ----

def leave_the_ipa_box(scenario, touch='true'):
    """How many times the IPA was saved after `scenario` moved the focus away."""
    node = shutil.which('node')
    if not node:
        pytest.skip('node not installed')
    script = """
    const on = (into) => ({ addEventListener(type, fn) { into[type] = fn; } });
    const page = {}, box = {};
    let saves = 0;
    const inside = {}, outside = {}, nextField = { blur() {} };
    const document = on(page);
    const window = { matchMedia: () => ({ matches: TOUCH }) };
    const Elements = {
        ipaInput: on(box),
        ipaEditDropdown: { style: { display: 'block' }, contains: (el) => el === inside },
    };
    function saveIpa() { saves += 1; }
    """.replace('TOUCH', touch)
    script += js_function(read('static', 'js', 'app.js'), 'setupIpaNextKey')
    script += f'setupIpaNextKey(); box.focus(); {scenario}; console.log(saves);'
    result = subprocess.run([node, '-e', script], capture_output=True, text=True,
                            encoding='utf-8', timeout=30)
    assert result.returncode == 0, result.stderr
    return int(result.stdout)


NEXT_KEY = 'box.blur({ relatedTarget: nextField })'


@pytest.mark.parametrize('before', [
    '',
    'page.pointerdown({ target: inside })',  # placing the cursor
    'page.pointerdown({ target: outside }); page.pointercancel({})',  # scrolling
])
def test_the_next_key_saves_the_ipa(before):
    assert leave_the_ipa_box(f'{before}; {NEXT_KEY}') == 1


def test_a_tap_outside_still_discards_the_ipa():
    assert leave_the_ipa_box(f'page.pointerdown({{ target: outside }}); {NEXT_KEY}') == 0


def test_leaving_the_app_does_not_save_the_ipa():
    assert leave_the_ipa_box('box.blur({ relatedTarget: null })') == 0


def test_tab_on_a_computer_does_not_save_the_ipa():
    assert leave_the_ipa_box(NEXT_KEY, touch='false') == 0


def test_the_ipa_box_asks_the_phone_for_a_go_key():
    box = re.search(r'<input[^>]*id="ipaInput"[^>]*>', read('templates', 'index.html')).group(0)
    assert 'enterkeyhint="go"' in box
