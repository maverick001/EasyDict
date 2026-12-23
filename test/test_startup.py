"""
Start-up speed: slow imports stay out of app start-up, the database pool opens
connections only when they are needed, and fonts come from the app itself.
"""

import hashlib
import os
import re
import subprocess
import sys
import threading

import pytest
from mysql.connector.errors import PoolError

import app as app_module

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(PROJECT_ROOT, 'static')


def run_with_sentry_on(code):
    """Run code in a fresh process with Sentry on (fake local DSN); return its last line"""
    env = dict(os.environ, SENTRY_DSN='http://key@127.0.0.1:9/1', LANGFUSE_PUBLIC_KEY='',
               LANGFUSE_SECRET_KEY='', SKIP_DB='')
    result = subprocess.run([sys.executable, '-c', code], cwd=PROJECT_ROOT, env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()[-1]


class TestOpenAILoading:
    def test_start_up_does_not_import_openai(self):
        """Sentry is on because its OpenAI integration would import openai too"""
        pytest.importorskip('sentry_sdk')
        assert run_with_sentry_on(
            "import sys, app, utils.monitoring as m; print(m._sentry_active, 'openai' in sys.modules)"
        ) == 'True False'

    def test_sentry_ends_up_with_every_automatic_integration(self):
        """Loading OpenAI later leaves Sentry with the set it would enable by itself"""
        pytest.importorskip('sentry_sdk')
        names = "print(sorted(sentry_sdk.get_client().integrations))"
        late = run_with_sentry_on(f"import app, sentry_sdk; app.load_openai(); {names}")
        by_itself = run_with_sentry_on(
            f"import sentry_sdk; sentry_sdk.init(dsn='http://key@127.0.0.1:9/1'); {names}")
        assert "'openai'" in late and "'flask'" in late
        assert late == by_itself

    def test_openai_is_loaded_once(self, monkeypatch):
        calls = []
        monkeypatch.setattr(app_module, 'OpenAI', None)
        monkeypatch.setattr(app_module, 'get_openai_class', lambda: calls.append(1) or object)
        threads = [threading.Thread(target=app_module.load_openai) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert app_module.load_openai() is object
        assert calls == [1]

    def test_categories_request_preloads_openai(self, monkeypatch):
        loaded = threading.Event()
        monkeypatch.setattr(app_module, 'OpenAI', None)
        monkeypatch.setattr(app_module, 'get_openai_class', lambda: loaded.set() or object)

        class Connection:
            def cursor(self, **kwargs):
                return self

            def execute(self, *args):
                pass

            def fetchall(self):
                return []

            def close(self):
                pass

        monkeypatch.setattr(app_module, 'get_db_connection', Connection)
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        response = client.get('/api/categories')
        assert response.get_json() == {'success': True, 'categories': []}
        response.close()
        assert loaded.wait(5)


class FakePool:
    """MySQLConnectionPool without a server: add_connection() makes a plain object"""
    made = []

    def __init__(self, pool_size, **kwargs):
        self.free, self.added, self.fail = [], 0, False
        self.lock = threading.Lock()
        FakePool.made.append(self)

    def set_config(self, **kwargs):
        pass

    def add_connection(self):
        if self.fail:
            raise RuntimeError('server down')
        with self.lock:
            self.added += 1
            self.free.append(object())

    def get_connection(self):
        with self.lock:
            if not self.free:
                raise PoolError('pool exhausted')
            return self.free.pop()


class TestDatabasePool:
    @pytest.fixture(autouse=True)
    def fake_pool(self, monkeypatch):
        FakePool.made = []
        monkeypatch.setattr(app_module.pooling, 'MySQLConnectionPool', FakePool)
        monkeypatch.setattr(app_module, 'db_pool', None)
        monkeypatch.setattr(app_module, '_db_pool_opened', 0)
        monkeypatch.setitem(app_module.app.config, 'DB_POOL_SIZE', 3)

    def test_opens_connections_only_when_needed(self):
        app_module.get_db_connection()
        pool = FakePool.made[0]
        assert pool.added == 1
        app_module.get_db_connection()
        assert pool.added == 2

    def test_a_returned_connection_is_reused(self):
        pool_connection = app_module.get_db_connection()
        pool = FakePool.made[0]
        pool.free.append(pool_connection)
        assert app_module.get_db_connection() is pool_connection
        assert pool.added == 1

    def test_never_opens_more_than_the_pool_size(self):
        for _ in range(3):
            app_module.get_db_connection()
        with pytest.raises(PoolError):
            app_module.get_db_connection()
        assert FakePool.made[0].added == 3

    def test_a_failed_connection_does_not_use_up_a_slot(self):
        app_module.get_db_connection()
        pool = FakePool.made[0]
        pool.fail = True
        for _ in range(5):
            with pytest.raises(RuntimeError):
                app_module.get_db_connection()
        pool.fail = False
        app_module.get_db_connection()
        app_module.get_db_connection()
        assert pool.added == 3

    def test_requests_arriving_together_share_one_pool(self):
        got = []
        barrier = threading.Barrier(3)

        def worker():
            barrier.wait()
            got.append(app_module.get_db_connection())

        threads = [threading.Thread(target=worker) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert len(FakePool.made) == 1
        assert len(set(map(id, got))) == 3


class TestLocalFonts:
    def test_nothing_loads_from_google_fonts(self):
        paths = [os.path.join(PROJECT_ROOT, 'templates', name)
                 for name in os.listdir(os.path.join(PROJECT_ROOT, 'templates'))]
        for folder, _, names in os.walk(os.path.join(STATIC, 'css')):
            paths += [os.path.join(folder, name) for name in names]
        for path in paths:
            with open(path, encoding='utf-8') as f:
                text = f.read()
            assert 'fonts.googleapis.com' not in text and 'fonts.gstatic.com' not in text, path

    @pytest.mark.parametrize('css', ['css/fonts.css', 'css/themes/theme-cyberpunk.css'])
    def test_font_urls_exist_and_carry_the_right_version(self, css):
        """?v= is written by hand in CSS, and a wrong one would keep an old font for a year"""
        css_path = os.path.join(STATIC, *css.split('/'))
        with open(css_path, encoding='utf-8') as f:
            urls = set(re.findall(r"url\('([^']+\.woff2)\?v=(\w+)'\)", f.read()))
        assert urls
        for path, version in urls:
            with open(os.path.join(os.path.dirname(css_path), *path.split('/')), 'rb') as f:
                assert hashlib.sha256(f.read()).hexdigest()[:10] == version, path
