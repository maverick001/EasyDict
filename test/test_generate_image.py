"""Drawing a word's picture with the Generate Image button on the vocab page."""

import base64
import io
import json
import os
import re
import shutil
import subprocess

os.environ.setdefault('SKIP_DB', 'true')

import pytest
from PIL import Image

import app as module
from utils import word_image_gen


def png(width, height):
    out = io.BytesIO()
    Image.new('RGBA', (width, height), (200, 30, 30, 255)).save(out, format='PNG')
    return out.getvalue()


def gemini_reply(raw):
    return {'candidates': [{'content': {'parts': [
        {'inlineData': {'mimeType': 'image/png', 'data': base64.b64encode(raw).decode()}},
    ]}}]}


# ---- Prompt and reply ----

def test_prompt_names_the_word_and_its_translation():
    prompt = word_image_gen.build_image_prompt(' bank ', '河岸')
    assert '"bank"' in prompt and '河岸' in prompt
    assert 'realistic' in prompt and 'No text' in prompt


def test_prompt_without_a_translation():
    prompt = word_image_gen.build_image_prompt('bank', '')
    assert '"bank"' in prompt and 'Chinese' not in prompt


def test_prompt_cuts_long_fields():
    prompt = word_image_gen.build_image_prompt('w' * 500, 't' * 500)
    assert 'w' * 101 not in prompt and 't' * 101 not in prompt


@pytest.mark.parametrize('reply', [
    None, {}, {'candidates': []},
    {'candidates': [{'finishReason': 'IMAGE_SAFETY'}]},
    {'candidates': [{'content': {'parts': [{'text': 'I cannot draw that.'}]}}]},
])
def test_a_reply_without_a_picture(reply):
    assert word_image_gen.extract_image(reply) is None


def test_the_picture_is_taken_from_the_reply():
    raw = png(4, 3)
    reply = gemini_reply(raw)
    reply['candidates'][0]['content']['parts'].insert(0, {'text': 'Here you go'})
    assert word_image_gen.extract_image(reply) == raw


def test_the_picture_is_shrunk_to_a_small_jpeg():
    jpeg = word_image_gen.shrink_image(png(1200, 896))
    img = Image.open(io.BytesIO(jpeg))
    assert img.format == 'JPEG'
    assert img.size == (640, 478)


def test_a_small_picture_keeps_its_size():
    img = Image.open(io.BytesIO(word_image_gen.shrink_image(png(300, 200))))
    assert img.size == (300, 200)


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.text = json.dumps(body)

    def json(self):
        return self._body


def test_request_asks_for_one_picture_with_the_key_in_a_header(monkeypatch):
    sent = {}

    def post(url, json, headers, timeout):
        sent.update(url=url, json=json, headers=headers)
        return FakeResponse(200, {'candidates': []})

    monkeypatch.setattr(word_image_gen._session, 'post', post)
    assert word_image_gen.request_image('k', 'a prompt') == {'candidates': []}
    assert sent['url'].endswith('/gemini-3.1-flash-lite-image:generateContent')
    assert 'k' not in sent['url']
    assert sent['headers'] == {'x-goog-api-key': 'k'}
    assert sent['json']['generationConfig']['responseModalities'] == ['IMAGE']
    assert sent['json']['contents'][0]['parts'][0]['text'] == 'a prompt'


def test_request_raises_with_geminis_message(monkeypatch):
    monkeypatch.setattr(word_image_gen._session, 'post', lambda *a, **kw: FakeResponse(
        402, {'error': {'message': 'Your prepayment credits are depleted'}}))
    with pytest.raises(word_image_gen.ImageGenerationError, match='402.*credits are depleted'):
        word_image_gen.request_image('k', 'p')


# ---- The route ----

@pytest.fixture
def generate(monkeypatch):
    """POST /api/generate-image with Gemini giving the reply (or raising it)."""
    calls = []

    def run(answer, payload=None, key='test-key'):
        def fake_request(api_key, prompt):
            calls.append(prompt)
            if isinstance(answer, Exception):
                raise answer
            return answer

        monkeypatch.setattr(word_image_gen, 'request_image', fake_request)
        monkeypatch.setitem(module.app.config, 'TESTING', True)
        monkeypatch.setitem(module.app.config, 'GEMINI_API_KEY', key)
        client = module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        return client.post('/api/generate-image',
                           json={'word': 'waterfall', 'translation': '瀑布'} if payload is None else payload)

    run.calls = calls
    return run


def test_route_returns_a_small_jpeg(generate):
    response = generate(gemini_reply(png(1200, 896)))
    data = response.get_json()
    assert data['success'] is True
    assert data['image'].startswith('data:image/jpeg;base64,')
    img = Image.open(io.BytesIO(base64.b64decode(data['image'].split(',', 1)[1])))
    assert max(img.size) == 640
    assert '"waterfall"' in generate.calls[0] and '瀑布' in generate.calls[0]


def test_route_reports_a_reply_without_a_picture(generate):
    response = generate({'candidates': [{'finishReason': 'IMAGE_SAFETY'}]})
    assert response.status_code == 502
    assert response.get_json()['success'] is False


@pytest.mark.parametrize('payload', [{}, {'word': '  '}, {'translation': '瀑布'}])
def test_route_does_not_call_gemini_without_a_word(generate, payload):
    response = generate({}, payload=payload)
    assert response.status_code == 400
    assert generate.calls == []


def test_route_without_an_api_key(generate):
    response = generate({}, key=None)
    assert response.status_code == 500
    assert 'GOOGLE_API_KEY' in response.get_json()['error']
    assert generate.calls == []


def test_route_reports_a_failed_call(generate, monkeypatch):
    reported = []
    monkeypatch.setattr(module, 'report_api_error', reported.append)
    response = generate(word_image_gen.ImageGenerationError('Gemini image error 402: no credit'))
    assert response.status_code == 500
    assert response.get_json() == {'success': False, 'error': 'Gemini image error 402: no credit'}
    assert len(reported) == 1


def test_route_needs_login(monkeypatch):
    calls = []
    monkeypatch.setattr(word_image_gen, 'request_image', lambda *a: calls.append(a))
    monkeypatch.setitem(module.app.config, 'TESTING', True)
    monkeypatch.setitem(module.app.config, 'SITE_PASSWORD', 'secret')
    response = module.app.test_client().post('/api/generate-image', json={'word': 'x'})
    assert response.status_code == 401
    assert calls == []


# ---- The buttons, run in Node ----

def read(*parts):
    with open(os.path.join(module.app.root_path, *parts), encoding='utf-8') as f:
        return f.read()


def button(text='', disabled=False):
    return f"{{ textContent: '{text}', disabled: {str(disabled).lower()}, style: {{}} }}"


# Stand-ins for the page. `scenario` then drives the real functions from app.js.
HARNESS = f"""
const log = {{ requests: [], errors: [], shown: [], modalOpens: 0 }};
let isPhone = false;
const window = {{ matchMedia: () => ({{ matches: isPhone }}) }};
const Elements = {{
    generateImageBtn: {button('✨ Generate')},
    uploadImageBtn: {button('Save Image', True)},
    pasteStatus: {{ textContent: '', style: {{}} }},
    newWord: {{ value: '' }},
    newTranslation: {{ value: '' }},
    addWordStatus: {{ textContent: '', className: '' }},
}};
const AppState = {{ currentWord: {{ id: 1, word: 'waterfall', translation: '瀑布' }} }};
let pasteModalMode = 'existing';
let currentPastedFile = null;
const replies = [];
let onRequest = () => {{}};
async function fetch(url, options) {{
    log.requests.push([options.method, url, JSON.parse(options.body)]);
    onRequest(url);
    const next = replies.shift();
    if (next instanceof Error) throw next;
    return {{ json: async () => next }};
}}
function showPastedImage(file) {{
    currentPastedFile = file;
    log.shown.push([file.name, file.type, file.size]);
}}
function showPasteError(message) {{ log.errors.push(message); }}
function openNewWordPasteModal() {{ pasteModalMode = 'newWord'; imageGenerationRun += 1; log.modalOpens += 1; }}
function snapshot() {{
    return {{
        ...log,
        generate: [Elements.generateImageBtn.textContent, Elements.generateImageBtn.disabled],
        upload: Elements.uploadImageBtn.disabled,
        status: Elements.pasteStatus.textContent,
        addWordStatus: Elements.addWordStatus.textContent,
    }};
}}
"""

# "abc" as a JPEG data URL: the bytes need not be a real picture here
OK_IMAGE = "{ success: true, image: 'data:image/jpeg;base64,YWJj' }"


def js_function(source, name):
    """A top-level function from app.js, up to its closing brace."""
    match = re.search(rf'^(?:async )?function {name}\(.*?^\}}', source, re.M | re.S)
    assert match, f'app.js has no function {name}'
    return match.group(0) + '\n'


def js_declaration(source, name):
    match = re.search(rf'^(?:const|let) {name} = .*?;$', source, re.M)
    assert match, f'app.js has no top-level {name}'
    return match.group(0) + '\n'


def run_js(scenario):
    node = shutil.which('node')
    if not node:
        pytest.skip('node not installed')
    source = read('static', 'js', 'app.js')
    code = ''.join(js_declaration(source, name) for name in (
        'GENERATE_IMAGE_LABEL', 'REGENERATE_IMAGE_LABEL', 'imageGenerationRun'))
    code += ''.join(js_function(source, name) for name in (
        'imageButtonLabel', 'imageSubject', 'dataUrlToFile', 'generateImage', 'generateNewWordImage'))
    script = f'{HARNESS}\n{code}\n(async () => {{ {scenario}\nconsole.log(JSON.stringify(snapshot())); }})();'
    result = subprocess.run([node, '-e', script], capture_output=True, text=True,
                            encoding='utf-8', timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_generate_previews_the_picture_and_offers_regenerate():
    state = run_js(f"replies.push({OK_IMAGE}); await generateImage();")
    assert state['requests'] == [
        ['POST', '/api/generate-image', {'word': 'waterfall', 'translation': '瀑布'}],
    ]
    assert state['shown'] == [['generated.jpg', 'image/jpeg', 3]]
    assert state['generate'] == ['🔄 Regenerate', False]
    assert state['upload'] is False  # Save is now offered
    assert state['errors'] == []


@pytest.mark.parametrize('reply, label', [
    (OK_IMAGE, 'Regenerate'),
    ("{ success: false, error: 'no luck' }", 'Generate'),
])
def test_phone_labels_have_no_icon(reply, label):
    """Three buttons share one row of the popup on a phone: no room for icons"""
    state = run_js(f"isPhone = true; replies.push({reply}); await generateImage();")
    assert state['generate'] == [label, False]


def test_the_buttons_are_busy_while_drawing():
    state = run_js(f"""
        replies.push({OK_IMAGE});
        let during;
        onRequest = () => {{ during = snapshot(); }};
        await generateImage();
        log.during = during;
    """)
    assert state['during']['generate'] == ['Generating...', True]
    assert state['during']['upload'] is True
    assert 'waterfall' in state['during']['status']


@pytest.mark.parametrize('reply, error', [
    ("{ success: false, error: 'no luck' }", '❌ no luck'),
    ("new Error('offline')", '❌ Network error while generating the picture'),
])
def test_a_failure_leaves_generate_usable_and_nothing_to_save(reply, error):
    state = run_js(f"replies.push({reply}); await generateImage();")
    assert state['errors'] == [error]
    assert state['shown'] == []
    assert state['generate'] == ['✨ Generate', False]
    assert state['upload'] is True


def test_a_failed_regenerate_keeps_the_previous_picture_saveable():
    state = run_js(f"""
        replies.push({OK_IMAGE}, {{ success: false, error: 'no luck' }});
        await generateImage();
        await generateImage();
    """)
    assert len(state['shown']) == 1
    assert state['generate'] == ['🔄 Regenerate', False]
    assert state['upload'] is False


def test_a_picture_arriving_after_the_modal_closed_is_dropped():
    state = run_js(f"""
        replies.push({OK_IMAGE});
        onRequest = () => {{ imageGenerationRun += 1; }};  // togglePasteModal
        await generateImage();
    """)
    assert state['shown'] == []
    assert state['errors'] == []


def test_new_word_mode_draws_the_word_in_the_form():
    state = run_js(f"""
        Elements.newWord.value = ' bank '; Elements.newTranslation.value = '河岸';
        replies.push({OK_IMAGE});
        await generateNewWordImage();
    """)
    assert state['modalOpens'] == 1
    assert state['requests'][0][2] == {'word': 'bank', 'translation': '河岸'}
    assert len(state['shown']) == 1


def test_new_word_button_needs_a_word_first():
    state = run_js("await generateNewWordImage();")
    assert state['modalOpens'] == 0
    assert state['requests'] == []
    assert 'enter a word' in state['addWordStatus']


def test_the_buttons_are_wired_up():
    source = read('static', 'js', 'app.js')
    markup = read('templates', 'index.html')
    assert 'id="generateImageBtn"' in markup
    assert 'id="generateScreenshotBtn"' in markup
    assert "Elements.generateImageBtn.addEventListener('click', generateImage);" in source
    assert "Elements.generateScreenshotBtn.addEventListener('click', generateNewWordImage);" in source
    # Opening or closing the modal drops a picture still being drawn
    assert 'imageGenerationRun += 1;' in js_function(source, 'togglePasteModal')
