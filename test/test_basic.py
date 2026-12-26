"""
BKDict - Basic Tests (No Database Required)
These tests verify core Flask application functionality without database connections.

Test Coverage:
- Application initialization and configuration
- Route definitions and accessibility  
- Template rendering
- Static file configuration
- Utility function behavior
"""

import pytest
import os
import sys
from datetime import date

# Skip database initialization for CI tests
os.environ['SKIP_DB'] = 'true'

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestAppInitialization:
    """Tests for application startup and configuration"""
    
    def test_app_creates_successfully(self):
        """Flask app should initialize without errors"""
        from app import app
        assert app is not None
        
    def test_app_is_flask_instance(self):
        """App should be a Flask instance"""
        from flask import Flask
        from app import app
        assert isinstance(app, Flask)
        
    def test_config_loads(self):
        """Configuration should load without errors"""
        from config import Config
        assert Config is not None
        

class TestRouteDefinitions:
    """Tests to verify all routes are properly defined"""
    
    @pytest.fixture
    def app(self):
        from app import app
        app.config['TESTING'] = True
        return app
    
    @pytest.fixture
    def client(self, app):
        return app.test_client()
    
    def test_index_route_exists(self, client):
        """Main index route should be accessible"""
        # Will redirect to login if password protected, both are valid responses
        response = client.get('/')
        assert response.status_code in [200, 302]
        
    def test_login_route_exists(self, client):
        """Login route should be accessible"""
        response = client.get('/login')
        assert response.status_code in [200, 302]
        
    def test_quiz_route_exists(self, client):
        """Quiz route should be accessible"""
        response = client.get('/quiz')
        assert response.status_code in [200, 302]
        
    def test_favicon_route_exists(self, client):
        """Favicon route should be accessible"""
        response = client.get('/favicon.ico')
        # 200 if found, 404 if not present (both acceptable)
        assert response.status_code in [200, 404]


class TestApiRequiresLogin:
    """The API must be as protected as the pages that use it"""

    # Returns 400 for an empty body before touching the database or Gemini,
    # so it shows whether a request got past the login check without side effects
    PROBE = '/api/generate-sample'

    @pytest.fixture
    def client(self, monkeypatch):
        from app import app
        app.config['TESTING'] = True
        monkeypatch.setitem(app.config, 'SITE_PASSWORD', 'test-password')
        return app.test_client()

    def test_logged_out_api_call_is_refused(self, client):
        response = client.post(self.PROBE, json={})
        assert response.status_code == 401
        assert response.get_json()['success'] is False

    def test_logged_out_read_is_refused_before_the_database(self, client):
        # SKIP_DB means no pool; a 401 proves the check runs first
        response = client.get('/api/categories')
        assert response.status_code == 401

    def test_logged_out_delete_is_refused(self, client):
        response = client.delete('/api/words/1')
        assert response.status_code == 401

    def test_logged_in_api_call_goes_through(self, client):
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        response = client.post(self.PROBE, json={})
        assert response.status_code == 400

    def test_no_password_configured_leaves_api_open(self, client, monkeypatch):
        from app import app
        monkeypatch.setitem(app.config, 'SITE_PASSWORD', None)
        response = client.post(self.PROBE, json={})
        assert response.status_code == 400

    def test_pages_still_redirect_to_login(self, client):
        response = client.get('/')
        assert response.status_code == 302
        assert '/login' in response.headers['Location']

    def test_login_page_is_not_blocked(self, client):
        response = client.get('/login')
        assert response.status_code == 200


class TestStaticFiles:
    """Tests for static file configuration"""
    
    def test_static_folder_exists(self):
        """Static folder should exist"""
        from app import app
        static_path = os.path.join(app.root_path, 'static')
        assert os.path.isdir(static_path)
        
    def test_css_folder_exists(self):
        """CSS folder should exist in static"""
        from app import app
        css_path = os.path.join(app.root_path, 'static', 'css')
        assert os.path.isdir(css_path)
        
    def test_js_folder_exists(self):
        """JavaScript folder should exist in static"""
        from app import app
        js_path = os.path.join(app.root_path, 'static', 'js')
        assert os.path.isdir(js_path)
        
    def test_main_stylesheet_exists(self):
        """Main CSS file should exist"""
        from app import app
        style_path = os.path.join(app.root_path, 'static', 'css', 'style.css')
        assert os.path.isfile(style_path)
        
    def test_main_js_exists(self):
        """Main JavaScript file should exist"""
        from app import app
        js_path = os.path.join(app.root_path, 'static', 'js', 'app.js')
        assert os.path.isfile(js_path)


class TestTemplates:
    """Tests for template files"""
    
    def test_templates_folder_exists(self):
        """Templates folder should exist"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates')
        assert os.path.isdir(template_path)
        
    def test_index_template_exists(self):
        """Index template should exist"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        assert os.path.isfile(template_path)
        
    def test_login_template_exists(self):
        """Login template should exist"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'login.html')
        assert os.path.isfile(template_path)
        
    def test_quiz_template_exists(self):
        """Quiz template should exist"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'quiz.html')
        assert os.path.isfile(template_path)

    def test_index_has_remove_screenshot_button(self):
        """Add New Word modal should contain the remove image button"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(template_path, encoding='utf-8') as f:
            markup = f.read()
        assert 'removeScreenshotBtn' in markup

    def test_index_has_attach_screenshot_button(self):
        """Add New Word modal should contain the attach image button"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(template_path, encoding='utf-8') as f:
            markup = f.read()
        assert 'attachScreenshotBtn' in markup


class TestUtilities:
    """Tests for utility functions"""
    
    def test_allowed_file_accepts_xml(self):
        """allowed_file should accept XML files (per config)"""
        from app import allowed_file
        assert allowed_file('test.xml') == True
        assert allowed_file('vocabulary.xml') == True
        
    def test_allowed_file_rejects_invalid(self):
        """allowed_file should reject non-allowed files"""
        from app import allowed_file
        assert allowed_file('test.exe') == False
        assert allowed_file('test.py') == False
        assert allowed_file('noextension') == False
        assert allowed_file('test.txt') == False


class TestEnvironmentDetection:
    """Tests for environment detection logic"""
    
    def test_inject_env_info_returns_dict(self):
        """inject_env_info should return a dictionary"""
        from app import inject_env_info
        result = inject_env_info()
        assert isinstance(result, dict)
        assert 'env_type' in result
        
    def test_env_type_is_string(self):
        """env_type should be a string"""
        from app import inject_env_info
        result = inject_env_info()
        assert isinstance(result['env_type'], str)
        assert len(result['env_type']) > 0


class TestSecondImageColumn:
    """Tests for the image_file_2 self-migration"""

    def test_ensure_image_file_2_column_exists(self):
        """The migration function should be defined"""
        import app as app_module
        assert hasattr(app_module, 'ensure_image_file_2_column')

    def test_ensure_image_file_2_column_is_callable(self):
        """The migration function should be callable"""
        import app as app_module
        assert callable(app_module.ensure_image_file_2_column)


class TestImageSlotParsing:
    """Tests for interpreting the 'slot' field of an image upload"""

    def test_absent_slot_defaults_to_one(self):
        """A request with no slot field targets slot 1"""
        from app import parse_image_slot
        assert parse_image_slot(None) == 1

    def test_empty_slot_defaults_to_one(self):
        """An empty slot field targets slot 1"""
        from app import parse_image_slot
        assert parse_image_slot('') == 1

    def test_slot_one_accepted(self):
        """Slot 1 is accepted"""
        from app import parse_image_slot
        assert parse_image_slot('1') == 1

    def test_slot_two_accepted(self):
        """Slot 2 is accepted"""
        from app import parse_image_slot
        assert parse_image_slot('2') == 2

    def test_integer_input_accepted(self):
        """An int is accepted as well as a string"""
        from app import parse_image_slot
        assert parse_image_slot(2) == 2

    def test_zero_rejected(self):
        """Slot 0 is out of range"""
        from app import parse_image_slot
        assert parse_image_slot('0') is None

    def test_three_rejected(self):
        """Slot 3 is out of range - two images is a hard cap"""
        from app import parse_image_slot
        assert parse_image_slot('3') is None

    def test_non_numeric_rejected(self):
        """A non-numeric slot is rejected rather than raising"""
        from app import parse_image_slot
        assert parse_image_slot('abc') is None


class TestImageRemovalSql:
    """Tests for the SQL that empties a slot and restores compaction"""

    def test_slot_one_pulls_slot_two_down(self):
        """Removing slot 1 must move slot 2 into it, not just blank slot 1"""
        from app import build_image_removal_sql
        sql = build_image_removal_sql(1)
        assert 'image_file = image_file_2' in sql
        assert 'image_file_2 = NULL' in sql

    def test_slot_two_clears_only_slot_two(self):
        """Removing slot 2 must leave slot 1 alone"""
        from app import build_image_removal_sql
        sql = build_image_removal_sql(2)
        assert 'image_file_2 = NULL' in sql
        assert 'image_file = image_file_2' not in sql

    def test_slot_one_targets_all_rows_sharing_the_word(self):
        """Removal is shared across categories, as translation and ipa are"""
        from app import build_image_removal_sql
        assert build_image_removal_sql(1).endswith('WHERE word = %s')

    def test_slot_two_targets_all_rows_sharing_the_word(self):
        """Removal is shared across categories, as translation and ipa are"""
        from app import build_image_removal_sql
        assert build_image_removal_sql(2).endswith('WHERE word = %s')

    def test_statements_carry_exactly_one_placeholder(self):
        """Only the word text is parameterised; the slot is never interpolated"""
        from app import build_image_removal_sql
        assert build_image_removal_sql(1).count('%s') == 1
        assert build_image_removal_sql(2).count('%s') == 1


class TestCategoryCopySql:
    """
    Tests for the SQL that copies a word's row into a second category.

    The column list is read from the database catalog at runtime rather than
    hardcoded, because words has grown by self-migration (image_file,
    image_file_2, ipa and the four SRS columns). These tests pin the rules that
    decide what travels with the copy.
    """

    ALL_COLUMNS = [
        'id', 'word', 'translation', 'category', 'example_sentence',
        'created_at', 'updated_at', 'image_file', 'image_file_2', 'ipa',
        'review_count', 'last_reviewed', 'next_review_date', 'srs_interval',
    ]

    def test_content_columns_are_copied(self):
        """The word's actual content travels with the copy"""
        from app import build_category_copy_sql
        sql = build_category_copy_sql(self.ALL_COLUMNS)
        for column in ('word', 'translation', 'ipa', 'example_sentence'):
            assert f'`{column}`' in sql

    def test_review_state_is_copied(self):
        """The copy inherits the review count and the SRS schedule"""
        from app import build_category_copy_sql
        sql = build_category_copy_sql(self.ALL_COLUMNS)
        for column in ('review_count', 'last_reviewed', 'next_review_date', 'srs_interval'):
            assert f'`{column}`' in sql

    def test_images_are_copied(self):
        """Both image slots travel with the copy"""
        from app import build_category_copy_sql
        sql = build_category_copy_sql(self.ALL_COLUMNS)
        assert '`image_file`' in sql
        assert '`image_file_2`' in sql

    def test_id_is_not_copied(self):
        """The new row must get its own id"""
        from app import build_category_copy_sql
        assert '`id`' not in build_category_copy_sql(self.ALL_COLUMNS)

    def test_timestamps_are_not_copied(self):
        """The copy is new, so it gets fresh created_at and updated_at"""
        from app import build_category_copy_sql
        sql = build_category_copy_sql(self.ALL_COLUMNS)
        assert '`created_at`' not in sql
        assert '`updated_at`' not in sql

    def test_category_is_inserted_but_not_selected(self):
        """
        category is named in the INSERT list but comes from a placeholder, never
        from the source row - substituting it is the whole point of the copy.
        """
        from app import build_category_copy_sql
        sql = build_category_copy_sql(self.ALL_COLUMNS)
        insert_list, select_list = _split_copy_sql(sql)
        assert '`category`' in insert_list
        assert '`category`' not in select_list
        assert select_list.split(',')[0].strip() == '%s'

    def test_exactly_two_placeholders(self):
        """One for the new category, one for the source row id"""
        from app import build_category_copy_sql
        assert build_category_copy_sql(self.ALL_COLUMNS).count('%s') == 2

    def test_insert_and_select_lists_are_the_same_length(self):
        """A mismatch here is a runtime error MySQL would only catch in production"""
        from app import build_category_copy_sql
        insert_list, select_list = _split_copy_sql(
            build_category_copy_sql(self.ALL_COLUMNS)
        )
        assert len(insert_list.split(',')) == len(select_list.split(','))


    def test_copies_a_column_it_has_never_heard_of(self):
        """A column added by a future migration is copied without a code change"""
        from app import build_category_copy_sql
        sql = build_category_copy_sql(self.ALL_COLUMNS + ['some_future_column'])
        assert '`some_future_column`' in sql

    def test_selects_by_id(self):
        """The source row is identified by id"""
        from app import build_category_copy_sql
        assert build_category_copy_sql(self.ALL_COLUMNS).endswith('WHERE id = %s')

    def test_every_column_is_backtick_quoted(self):
        """Catalog names are interpolated, so they are quoted regardless"""
        from app import build_category_copy_sql
        insert_list, _ = _split_copy_sql(build_category_copy_sql(self.ALL_COLUMNS))
        for name in insert_list.split(','):
            assert name.strip().startswith('`')
            assert name.strip().endswith('`')

    def test_nothing_to_copy_raises(self):
        """
        A misread catalog must fail loudly rather than insert a row with no
        word and no translation.
        """
        import pytest as _pytest
        from app import build_category_copy_sql
        with _pytest.raises(ValueError):
            build_category_copy_sql(['id', 'category', 'created_at', 'updated_at'])

    def test_empty_column_list_raises(self):
        """Same for a catalog read that returned nothing at all"""
        import pytest as _pytest
        from app import build_category_copy_sql
        with _pytest.raises(ValueError):
            build_category_copy_sql([])


def _split_copy_sql(sql):
    """Return the INSERT column list and the SELECT expression list of a copy statement"""
    insert_list = sql[sql.index('(') + 1:sql.index(')')]
    select_list = sql[sql.index('SELECT ') + len('SELECT '):sql.index(' FROM ')]
    return insert_list, select_list


class TestAddCategoryRoute:
    """Tests for the add-to-category endpoint's registration"""

    def test_add_category_route_is_registered(self):
        """POST /api/words/<id>/categories should exist"""
        from app import app
        matches = [
            rule for rule in app.url_map.iter_rules()
            if 'POST' in rule.methods and str(rule).endswith('/categories')
        ]
        assert matches, 'POST /api/words/<id>/categories is not registered'

    def test_add_category_route_takes_a_word_id(self):
        """The route should carry the id of the word being copied"""
        from app import app
        matches = [
            str(rule) for rule in app.url_map.iter_rules()
            if 'POST' in rule.methods and str(rule).endswith('/categories')
        ]
        assert any('word_id' in rule for rule in matches)

    def test_move_route_still_exists(self):
        """Add is a separate verb; Move must be untouched"""
        from app import app
        matches = [
            rule for rule in app.url_map.iter_rules()
            if 'PUT' in rule.methods and str(rule).endswith('/category')
        ]
        assert matches, 'PUT /api/words/<id>/category disappeared'


class TestSharedWriteScope:
    """
    Tests that the writes which should reach every category actually do.

    words holds one row per word-and-category pair. Translation, IPA and image
    removal already write WHERE word; upload and the two review paths used to
    write WHERE id, so a word in two categories would drift apart.
    """

    def _source(self):
        from app import app
        with open(os.path.join(app.root_path, 'app.py'), encoding='utf-8') as f:
            return f.read()

    def _function_body(self, name):
        """Return the source of one top-level function"""
        source = self._source()
        start = source.index(f'def {name}(')
        rest = source[start + 1:]
        end = rest.find('\n@app.route')
        return rest if end == -1 else rest[:end]

    def test_image_upload_writes_every_row_sharing_the_word(self):
        """An image added from one category must show up in the others"""
        body = self._function_body('upload_word_image')
        assert 'UPDATE words SET {column} = %s WHERE word = %s' in body

    def test_review_counter_writes_every_row_sharing_the_word(self):
        """Reviewing a word reviews it everywhere it is filed"""
        body = self._function_body('increment_review_counter')
        update = body[body.index('UPDATE words'):]
        assert 'WHERE word = %s' in update[:update.index('"""')]

    def test_flashcard_srs_writes_every_row_sharing_the_word(self):
        """Answering a flashcard reschedules every copy of the word"""
        assert 'save_word_schedule(' in self._function_body('submit_quiz_result')
        body = self._function_body('save_word_schedule')
        update = body[body.index('SET next_review_date'):]
        assert 'WHERE word = %s' in update[:update.index('"""')]


class TestReviewBadgeClick:
    """
    Clicking the review badge any number of times in a day moves the daily
    counter by one, writes one history entry, and leaves History on today.
    """

    def _read(self, *parts):
        from app import app
        with open(os.path.join(app.root_path, *parts), encoding='utf-8') as f:
            return f.read()

    def _review_body(self):
        source = self._read('app.py')
        start = source.index('def increment_review_counter(')
        rest = source[start + 1:]
        end = rest.find('\n@app.route')
        return rest if end == -1 else rest[:end]

    def test_server_reports_whether_the_daily_counter_moved(self):
        """The response carries daily_counted from increment_daily_counter"""
        body = self._review_body()
        assert 'daily_counted = increment_daily_counter(cursor, word_id)' in body
        assert '"daily_counted": bool(daily_counted)' in body

    def test_history_row_is_written_once_per_day(self):
        """Later clicks the same day skip the history insert"""
        body = self._review_body()
        check = body.index('SELECT 1 FROM word_history')
        assert check < body.index('create_history_record(')
        assert 'if not cursor.fetchall():' in body

    def test_review_count_still_goes_up_every_click(self):
        """Only the counter and history are capped, not review_count itself"""
        body = self._review_body()
        assert 'review_count = review_count + 1' in body

    def test_page_follows_the_server_and_refreshes_history(self):
        """The badge handler gates the counter on daily_counted and reloads History"""
        js = self._read('static', 'js', 'app.js')
        start = js.index('async function incrementReviewCounter()')
        handler = js[start:js.index('async function changeWordCategory()')]
        assert 'data.daily_counted !== false' in handler
        assert 'loadWordHistory(AppState.currentWord.id)' in handler


class TestSaveRefreshesReviewBadge:
    """
    Saving a translation or sample sentence can count as a review, so the page
    must show the new count straight away instead of after a reload.
    """

    def _read(self, *parts):
        from app import app
        with open(os.path.join(app.root_path, *parts), encoding='utf-8') as f:
            return f.read()

    def test_update_endpoint_returns_review_count(self):
        """PUT /api/words/<id> reports the stored count after the edit"""
        source = self._read('app.py')
        start = source.index('def update_word(')
        rest = source[start + 1:]
        end = rest.find('\n@app.route')
        body = rest if end == -1 else rest[:end]
        assert 'ipa, review_count' in body
        assert '"review_count": updated_word["review_count"]' in body

    def test_page_mirrors_server_count_and_pulses_on_change(self):
        """updateWord writes the returned count to the badge, pulsing only if it moved"""
        js = self._read('static', 'js', 'app.js')
        start = js.index('async function updateWord(')
        handler = js[start:js.index('// UI Update Functions')]
        assert 'Elements.reviewCount.textContent = data.review_count' in handler
        assert 'data.review_count !== previous' in handler
        assert 'pulseReviewCounter()' in handler


class TestWordCategoryDisplay:
    """
    Tests for the row of category pills under the word.

    The row is informational: it shows every category the word is filed under,
    styled like the search-result pill.
    """

    def _index_html(self):
        from app import app
        with open(os.path.join(app.root_path, 'templates', 'index.html'), encoding='utf-8') as f:
            return f.read()

    def test_index_has_word_categories_row(self):
        """The word card should carry the pill row's container"""
        assert 'wordCategories' in self._index_html()

    def test_row_sits_between_word_content_and_history(self):
        """
        Position is part of the request: below word-content, above the History
        dropdown. Asserting it stops the row drifting elsewhere in the card
        during an unrelated edit.
        """
        markup = self._index_html()
        content = markup.index('class="word-content"')
        row = markup.index('id="wordCategories"')
        history = markup.index('history-dropdown-container')
        assert content < row < history

    def test_browse_response_carries_categories(self):
        """
        The list travels with the word, so navigating does not cost an extra
        round trip per arrow-key press.
        """
        from app import app
        with open(os.path.join(app.root_path, 'app.py'), encoding='utf-8') as f:
            source = f.read()
        start = source.index('def get_word_by_category(')
        body = source[start:source.index('\n@app.route', start)]
        assert 'word["categories"]' in body

    def test_categories_are_looked_up_by_word_text(self):
        """
        Categories belong to the spelling, not to the row being viewed - the
        whole point is to find that word's other rows.
        """
        from app import app
        with open(os.path.join(app.root_path, 'app.py'), encoding='utf-8') as f:
            source = f.read()
        start = source.index('def get_word_by_category(')
        body = source[start:source.index('\n@app.route', start)]
        query_at = body.index('SELECT DISTINCT category')
        assert 'WHERE word = %s' in body[query_at:query_at + 200]

    def test_pill_style_exists(self):
        """The pill needs its own class rather than borrowing the search one"""
        from app import app
        with open(os.path.join(app.root_path, 'static', 'css', 'style.css'), encoding='utf-8') as f:
            css = f.read()
        assert '.word-category-tag' in css

    def test_pill_does_not_hardcode_the_dark_mode_navy(self):
        """
        .search-result-category hardcodes #1e3a5f, which all but vanishes on the
        dark-mode background. The new pill must not inherit that mistake.
        """
        from app import app
        with open(os.path.join(app.root_path, 'static', 'css', 'style.css'), encoding='utf-8') as f:
            css = f.read()
        rule_at = css.index('.word-category-tag')
        rule = css[rule_at:css.index('}', rule_at)]
        assert '#1e3a5f' not in rule
        assert 'var(--text-primary)' in rule

    def _css(self):
        from app import app
        with open(os.path.join(app.root_path, 'static', 'css', 'style.css'), encoding='utf-8') as f:
            return f.read()

    def test_row_is_stretched_and_centred(self):
        """
        The pills are centred on the word. The row spans the section so that
        padding on one side can walk that centre off the card's midpoint and
        onto the word's, which sits left of it - the word row carries the edit,
        IPA and review controls to the word's right.
        """
        css = self._css()
        rule_at = css.index('.word-categories {')
        rule = css[rule_at:css.index('}', rule_at)]
        assert 'align-self: stretch' in rule
        assert 'justify-content: center' in rule

    def test_alignment_pads_one_side_by_twice_the_gap(self):
        """
        Padding shifts a centred content box by half its width, so closing a gap
        of n needs 2n. Halving this would leave the pills stranded midway.
        """
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            js = f.read()
        start = js.index('function alignWordCategories(')
        body = js[start:js.index('\n}', start)]
        assert 'Math.abs(shift) * 2' in body
        assert 'paddingLeft = padding' in body
        assert 'paddingRight = padding' in body

    def test_section_bottom_padding_matches_the_history_dropdown(self):
        """
        The pill row is the section's last content, so its bottom sits at the
        section's bottom padding. The History dropdown is pinned at
        bottom: var(--spacing-sm). Both must read the same variable or the two
        stop being level.
        """
        css = self._css()
        section_at = css.index('.word-section {')
        section = css[section_at:css.index('}', section_at)]
        padding = [line for line in section.splitlines() if 'padding:' in line][0]
        assert padding.rstrip().endswith('var(--spacing-sm);'), padding

        history_at = css.index('.history-dropdown-container {')
        history = css[history_at:css.index('}', history_at)]
        assert 'bottom: var(--spacing-sm)' in history

    def test_alignment_is_reapplied_on_resize(self):
        """
        Re-centring on a width change moves the word's left edge, so a measured
        offset taken once would go stale.
        """
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            js = f.read()
        assert "addEventListener('resize', alignWordCategories)" in js

    def test_alignment_resets_padding_before_measuring(self):
        """
        Measuring without zeroing the previous padding bakes it into the result
        and walks the row further right on every word.
        """
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            js = f.read()
        start = js.index('function alignWordCategories(')
        body = js[start:js.index('\n}', start)]
        reset_at = body.index("paddingLeft = '0px'")
        measure_at = body.index('getBoundingClientRect')
        assert reset_at < measure_at

    def test_alignment_skips_a_hidden_word(self):
        """
        In word edit mode the display is inside a display:none container and
        measures as zero. A resize then padded the row by about its own width and
        squeezed the pills to one character per line. The function must bail out
        before touching the padding, and leaving edit mode must re-align.
        """
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            js = f.read()
        start = js.index('function alignWordCategories(')
        body = js[start:js.index('\n}', start)]
        guard_at = body.index('getClientRects().length === 0')
        assert guard_at < body.index("paddingLeft = '0px'")

        toggle = js[js.index('function toggleEditMode('):]
        word_branch = toggle[:toggle.index("type === 'translation'")]
        assert 'alignWordCategories()' in word_branch

    def test_category_names_are_escaped(self):
        """
        Category names come from the Add New Word modal and from XML import, so
        they are rendered through escapeHTML() as search results are.
        """
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            js = f.read()
        start = js.index('function renderWordCategories(')
        body = js[start:js.index('\n}', start)]
        assert 'escapeHTML(' in body


class TestImageDeleteRoute:
    """Tests for the image removal endpoint's registration"""

    def test_delete_image_route_is_registered(self):
        """DELETE /api/words/<id>/image/<slot> should exist"""
        from app import app
        matches = [
            rule for rule in app.url_map.iter_rules()
            if 'DELETE' in rule.methods and '/image/' in str(rule)
        ]
        assert matches, 'DELETE /api/words/<id>/image/<slot> is not registered'

    def test_delete_image_route_takes_a_slot(self):
        """The route should carry both a word id and a slot"""
        from app import app
        matches = [
            str(rule) for rule in app.url_map.iter_rules()
            if 'DELETE' in rule.methods and '/image/' in str(rule)
        ]
        assert any('word_id' in rule and 'slot' in rule for rule in matches)


class TestImageDisplayModalMarkup:
    """Tests for the two-image display modal markup"""

    def test_index_has_image_scroll_pane(self):
        """Display modal should contain the scrolling image pane"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(template_path, encoding='utf-8') as f:
            markup = f.read()
        assert 'imageScrollPane' in markup

    def test_index_has_add_category_button(self):
        """Word actions row should contain the add-to-category button"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(template_path, encoding='utf-8') as f:
            markup = f.read()
        assert 'addCategoryBtn' in markup

    def test_index_has_toast(self):
        """The page should carry the toast element"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(template_path, encoding='utf-8') as f:
            markup = f.read()
        assert 'id="toast"' in markup

    def test_index_has_notice_popup(self):
        """showError() needs the self-fading popup and its OK button"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(template_path, encoding='utf-8') as f:
            markup = f.read()
        assert 'id="noticePopup"' in markup
        assert 'id="noticeText"' in markup
        assert 'id="noticeOkBtn"' in markup

    def test_move_button_survives(self):
        """Add sits beside Move; it does not replace it"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(template_path, encoding='utf-8') as f:
            markup = f.read()
        assert 'moveCategoryBtn' in markup

    def test_index_has_add_another_image_button(self):
        """Display modal footer should contain the add button"""
        from app import app
        template_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(template_path, encoding='utf-8') as f:
            markup = f.read()
        assert 'addAnotherImageBtn' in markup


# Ids that document.getElementById() in app.js legitimately looks up even
# though they are absent from templates/index.html. The failure mode
# TestElementIdConsistency guards against is an *unguarded* lookup at
# startup (e.g. Elements.changeImageBtn.addEventListener(...) throwing on
# null and breaking the whole app). Neither entry below is that case, so
# each is allowlisted individually with the reason. Do not broaden this
# beyond the two known cases -- a new missing id should fail the test and
# get its own deliberate decision.
IDS_NOT_IN_INDEX_TEMPLATE = {
    # Created at runtime by app.js itself (assigned into
    # Elements.searchResultsList.innerHTML in displaySearchResults()), then
    # looked up a tick later with a null guard. It genuinely exists in the
    # DOM when queried; the static template just isn't where it's defined.
    'addSearchWordBtn',
    # Pre-existing dead code: id="positionInfo" was removed from
    # templates/index.html before this branch existed. The lookup is
    # unconditional at cacheElements() time, but the only use site is
    # guarded (`if (Elements.positionInfo) { ... }`), so it cannot throw.
    # Left in place deliberately -- removing it is out of scope here.
    'positionInfo',
}


class TestElementIdConsistency:
    """
    Guards against the class of bug Task 7 introduced by hand: an id removed
    from templates/index.html while static/js/app.js still looks it up
    unconditionally at startup. That leaves Elements.<name> null, and the
    very next .addEventListener(...) on it throws and breaks the whole app.

    Every document.getElementById('...') literal in app.js must reference an
    id that actually exists in templates/index.html, except for the
    documented, individually-justified exceptions in
    IDS_NOT_IN_INDEX_TEMPLATE.
    """

    def test_every_getelementbyid_target_exists_in_index_html(self):
        """Every id app.js looks up by document.getElementById must exist in index.html"""
        import re
        from app import app

        js_path = os.path.join(app.root_path, 'static', 'js', 'app.js')
        with open(js_path, encoding='utf-8') as f:
            js_source = f.read()

        html_path = os.path.join(app.root_path, 'templates', 'index.html')
        with open(html_path, encoding='utf-8') as f:
            html_source = f.read()

        js_ids = set(re.findall(r"""document\.getElementById\(\s*['"]([^'"]+)['"]\s*\)""", js_source))
        html_ids = set(re.findall(r"""\bid=["']([^"']+)["']""", html_source))

        missing = js_ids - html_ids - IDS_NOT_IN_INDEX_TEMPLATE
        assert not missing, (
            "app.js calls document.getElementById() with ids that do not exist "
            f"in templates/index.html: {sorted(missing)}"
        )


class TestCategoryAliases:
    """
    Tests for the renamed-category mapping applied to imported <tags> values.

    The wordbook exports still tag words with the old category name, so the
    importer has to rename them on the way in or the old category comes back.
    """

    def test_renamed_category_is_mapped(self):
        from utils.xml_parser import normalize_category
        assert normalize_category('\u6587\u5b66') == '\u6587\u5b66_\u4e66\u9762\u8bed'

    def test_new_name_is_left_alone(self):
        """Imports that already carry the new name must not be renamed again"""
        from utils.xml_parser import normalize_category
        new_name = '\u6587\u5b66_\u4e66\u9762\u8bed'
        assert normalize_category(new_name) == new_name

    def test_other_categories_pass_through(self):
        from utils.xml_parser import normalize_category
        for category in ('\u65e5\u5e38\u8bcd\u6c47', '\u7ecf\u6d4e_\u7ba1\u7406', '202604_New'):
            assert normalize_category(category) == category

    def test_parser_applies_the_alias(self, tmp_path):
        """The rename happens during parsing, so every import path gets it"""
        from utils.xml_parser import VocabularyXMLParser
        xml = tmp_path / 'wordbook.xml'
        xml.write_text(
            '<wordbook><item>'
            '<word>anthology</word>'
            '<trans><![CDATA[n.\u9009\u96c6]]></trans>'
            '<tags>\u6587\u5b66</tags>'
            '</item></wordbook>',
            encoding='utf-8',
        )
        parser = VocabularyXMLParser(str(xml))
        assert parser.validate_xml()[0]
        assert parser.parse_words()[0]['category'] == '\u6587\u5b66_\u4e66\u9762\u8bed'


class TestEditCountsAsReview:
    """
    Tests for the rule deciding when editing a word counts as reviewing it.

    Reviewing is what drives review_count, last_reviewed and the flashcard
    schedule, so the rule has to be strict about what qualifies: a real change
    to a field that carries meaning, at most once a day per word.
    """

    TODAY = date(2026, 8, 8)
    CURRENT = {'translation': 'ambient noise', 'example_sentence': 'The noise was loud.'}

    def _counts(self, data, last_review_date=None, current=None):
        from app import edit_counts_as_review
        return edit_counts_as_review(
            data,
            self.CURRENT if current is None else current,
            last_review_date,
            self.TODAY,
        )

    def test_changed_translation_counts(self):
        """The case that prompted this rule: a translation-only edit"""
        assert self._counts({'translation': 'environmental noise'})

    def test_changed_sentence_counts(self):
        assert self._counts({'example_sentence': 'Traffic is environmental noise.'})

    def test_unchanged_translation_does_not_count(self):
        """Re-saving a word without touching it is not a review"""
        assert not self._counts({'translation': 'ambient noise'})

    def test_whitespace_only_change_does_not_count(self):
        assert not self._counts({'translation': '  ambient noise  '})

    def test_renaming_the_word_does_not_count(self):
        """Fixing the headword is bookkeeping, not review"""
        assert not self._counts({'word': 'environmental noises'})

    def test_ipa_does_not_count(self):
        assert not self._counts({'ipa': 'ˌenvaɪrənˈmentl nɔɪz'})

    def test_second_edit_the_same_day_does_not_count(self):
        """The daily cap: one review per word per day, however many edits"""
        assert not self._counts(
            {'translation': 'environmental noise'}, last_review_date=self.TODAY
        )

    def test_edit_the_next_day_counts_again(self):
        assert self._counts(
            {'translation': 'environmental noise'}, last_review_date=date(2026, 8, 7)
        )

    def test_one_review_when_both_fields_change(self):
        """Both fields changing is still a single review, not two"""
        assert self._counts(
            {'translation': 'environmental noise', 'example_sentence': 'Traffic noise.'}
        )

    def test_filling_an_empty_field_counts(self):
        """None in the database must compare cleanly against new text"""
        assert self._counts(
            {'example_sentence': 'Traffic is environmental noise.'},
            current={'translation': 'ambient noise', 'example_sentence': None},
        )

    def test_clearing_a_field_counts(self):
        assert self._counts({'example_sentence': None})

    def test_clearing_an_already_empty_field_does_not_count(self):
        assert not self._counts(
            {'example_sentence': None},
            current={'translation': 'ambient noise', 'example_sentence': None},
        )


class TestMoveCountsAsReview:
    """A category move is a review, on the same once-a-day cap as edits"""

    TODAY = date(2026, 8, 8)

    def test_first_move_of_a_never_reviewed_word_counts(self):
        from app import move_counts_as_review
        assert move_counts_as_review(None, self.TODAY)

    def test_move_after_an_earlier_day_counts(self):
        from app import move_counts_as_review
        assert move_counts_as_review(date(2026, 8, 7), self.TODAY)

    def test_move_after_a_review_today_does_not_count(self):
        from app import move_counts_as_review
        assert not move_counts_as_review(self.TODAY, self.TODAY)


class TestCategoryMergeValues:
    """
    Tests for the values a word keeps when a move lands on a category it is
    already filed under.

    Moving a word into a category it already occupies collapses two rows into
    one. The row being moved survives, because its id is what the card on
    screen, its history and the daily counter all refer to - but the row it
    absorbs may be the one holding the image, the IPA or the higher review
    count, and none of that may vanish with it.
    """

    def test_blank_field_is_filled_from_the_absorbed_row(self):
        """An image only the duplicate had survives the merge"""
        from app import build_merge_values
        values = build_merge_values(
            {'image_file': None, 'review_count': 0},
            {'image_file': 'shot.png', 'review_count': 0},
        )
        assert values['image_file'] == 'shot.png'

    def test_empty_string_counts_as_blank(self):
        """The importer writes '' where the app writes NULL; both are missing"""
        from app import build_merge_values
        values = build_merge_values({'ipa': ''}, {'ipa': '/əˈdendəm/'})
        assert values['ipa'] == '/əˈdendəm/'

    def test_populated_field_is_not_overwritten(self):
        """The row being moved is the one on screen, so its content wins"""
        from app import build_merge_values
        values = build_merge_values(
            {'translation': 'the one on screen'},
            {'translation': 'the duplicate'},
        )
        assert 'translation' not in values

    def test_higher_review_count_wins(self):
        """Reviews done under the other category were still reviews"""
        from app import build_merge_values
        values = build_merge_values({'review_count': 2}, {'review_count': 4})
        assert values['review_count'] == 4

    def test_lower_review_count_is_ignored(self):
        """Absorbing a less-reviewed duplicate must not walk the count back"""
        from app import build_merge_values
        values = build_merge_values({'review_count': 4}, {'review_count': 2})
        assert 'review_count' not in values

    def test_later_review_date_wins(self):
        """The word was last seen at the later of the two times, in either row"""
        from app import build_merge_values
        values = build_merge_values(
            {'last_reviewed': date(2026, 8, 24)},
            {'last_reviewed': date(2026, 8, 27)},
        )
        assert values['last_reviewed'] == date(2026, 8, 27)

    def test_null_on_the_absorbed_row_is_not_copied_over(self):
        """A missing date must not blank out a date the kept row has"""
        from app import build_merge_values
        values = build_merge_values(
            {'last_reviewed': date(2026, 8, 27)},
            {'last_reviewed': None},
        )
        assert 'last_reviewed' not in values

    def test_nothing_to_merge_returns_nothing(self):
        """A duplicate with nothing to contribute produces no UPDATE at all"""
        from app import build_merge_values
        kept = {'ipa': '/x/', 'image_file': 'a.png', 'review_count': 5}
        assert build_merge_values(kept, dict(kept)) == {}


class TestExactSearchQuery:
    """Tests for turning a quoted search box entry into an exact search"""

    def test_plain_query_is_not_exact(self):
        """Without quotes the search stays a substring search"""
        from app import parse_search_query
        assert parse_search_query('techno') == ('techno', False)

    def test_straight_quotes_turn_on_exact(self):
        """"techno" searches for techno exactly"""
        from app import parse_search_query
        assert parse_search_query('"techno"') == ('techno', True)

    def test_curly_quotes_turn_on_exact(self):
        """Phone and Chinese keyboards type curly quotes instead"""
        from app import parse_search_query
        assert parse_search_query('“techno”') == ('techno', True)

    def test_single_quotes_turn_on_exact(self):
        """'Plasma Tech' is exact too, and the Add button gets no quotes"""
        from app import parse_search_query
        assert parse_search_query("'Plasma Tech'") == ('Plasma Tech', True)

    def test_curly_single_quotes_turn_on_exact(self):
        """Phone keyboards type ‘word’"""
        from app import parse_search_query
        assert parse_search_query('‘techno’') == ('techno', True)

    def test_apostrophes_are_not_quotes(self):
        """Words with an apostrophe at one end or inside stay literal"""
        from app import parse_search_query
        assert parse_search_query("don't") == ("don't", False)
        assert parse_search_query("'tis") == ("'tis", False)
        assert parse_search_query("goin'") == ("goin'", False)

    def test_inner_apostrophe_survives_single_quotes(self):
        """'don't' keeps the apostrophe inside the word"""
        from app import parse_search_query
        assert parse_search_query("'don't'") == ("don't", True)

    def test_mismatched_single_quotes_are_not_exact(self):
        """A straight opener needs a straight closer"""
        from app import parse_search_query
        assert parse_search_query("'techno’") == ("'techno’", False)

    def test_surrounding_whitespace_is_ignored(self):
        """Spaces outside or just inside the quotes do not count"""
        from app import parse_search_query
        assert parse_search_query('  " techno "  ') == ('techno', True)

    def test_unbalanced_quote_is_not_exact(self):
        """A single stray quote is searched for literally"""
        from app import parse_search_query
        assert parse_search_query('"techno') == ('"techno', False)

    def test_mismatched_quotes_are_not_exact(self):
        """A straight opener needs a straight closer"""
        from app import parse_search_query
        assert parse_search_query('"techno”') == ('"techno”', False)

    def test_empty_quotes_give_empty_term(self):
        """"" leaves nothing to search for, which the route rejects"""
        from app import parse_search_query
        assert parse_search_query('""') == ('', True)

    def test_missing_query_is_empty(self):
        """No q parameter at all is handled like an empty box"""
        from app import parse_search_query
        assert parse_search_query(None) == ('', False)

    def test_pattern_wraps_term_in_word_boundaries(self):
        """Latin letters and digits on either side mean part of a longer word"""
        from app import build_exact_search_pattern
        assert build_exact_search_pattern('techno') == (
            r'(?<![\p{Latin}\p{N}])techno(?![\p{Latin}\p{N}])'
        )

    def test_pattern_escapes_regex_characters(self):
        """A term like C++ is matched literally, not as a regex"""
        from app import build_exact_search_pattern
        assert r'C\+\+' in build_exact_search_pattern('C++')

    @pytest.mark.parametrize('word, matches', [
        ('nuts', True),
        ('Nuts', True),
        (' nuts ', True),
        ('nuts, bolts', True),
        ('bolts，nuts', True),
        ('nuts (slang)', True),
        ('（俚） nuts', True),
        ('beer nuts', False),
        ('mixed nuts', False),
        ('nuts-and-bolts', False),
        ("nuts'", False),
        ('nutshell', False),
        ('beer (nuts)', False),
    ])
    def test_word_pattern_matches_whole_entries_only(self, word, matches):
        """Python's re reads this pattern the same way as MySQL's ICU"""
        import re
        from app import build_exact_word_pattern
        found = re.search(build_exact_word_pattern('nuts'), word, re.IGNORECASE)
        assert bool(found) is matches

    def test_word_pattern_escapes_regex_characters(self):
        import re
        from app import build_exact_word_pattern
        assert re.search(build_exact_word_pattern('C++'), 'c++', re.IGNORECASE)

    def test_empty_quoted_search_is_rejected(self):
        """The route refuses "" before touching the database"""
        from app import app
        app.config['TESTING'] = True
        client = app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        # SKIP_DB means no pool, so a 400 proves it stopped before the query
        response = client.get('/api/words/search?q=%22%22')
        assert response.status_code == 400


class TestMonitoring:
    """Sentry and Langfuse are opt-in and must stay silent under SKIP_DB"""

    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # Fake keys that point at a dead local port, so nothing can reach the internet
    FAKE_KEYS = {
        'SENTRY_DSN': 'http://key@127.0.0.1:9/1',
        'LANGFUSE_PUBLIC_KEY': 'pk-test',
        'LANGFUSE_SECRET_KEY': 'sk-test',
        'LANGFUSE_BASE_URL': 'http://127.0.0.1:9',
    }

    def _monitoring_state(self, skip_db):
        """Import the app in a fresh process with fake keys; return its monitoring flags"""
        import subprocess
        env = dict(os.environ, **self.FAKE_KEYS)
        env.pop('SKIP_DB', None)
        if skip_db:
            env['SKIP_DB'] = 'true'
        code = (
            "import sys; import app; app.load_openai(); import utils.monitoring as m; "
            "print(m._sentry_active, m._langfuse_active, 'langfuse.openai' in sys.modules)"
        )
        result = subprocess.run(
            [sys.executable, '-c', code], cwd=self.PROJECT_ROOT, env=env,
            capture_output=True, text=True, timeout=120,
        )
        assert result.returncode == 0, result.stderr
        return result.stdout.strip().splitlines()[-1]

    def test_monitoring_disabled_under_skip_db(self):
        """SKIP_DB=true turns the master switch off"""
        from config import Config
        assert Config.MONITORING_ENABLED is False

    def test_nothing_active_in_test_process(self):
        """The app imported here has no Sentry, no Langfuse, and a plain OpenAI client"""
        import utils.monitoring as monitoring
        assert monitoring._sentry_active is False
        assert monitoring._langfuse_active is False
        assert monitoring.langfuse_kwargs('generate-sample') == {}
        assert 'langfuse.openai' not in sys.modules

    def test_hooks_are_harmless_when_inactive(self):
        """capture and flush calls do nothing and never raise when monitoring is off"""
        import utils.monitoring as monitoring
        monitoring.capture_exception(ValueError('ignored'))
        monitoring.flush_sentry()
        monitoring.flush_langfuse()

    def test_fake_keys_stay_silent_under_skip_db(self):
        """Real-looking keys in the environment do nothing while SKIP_DB=true"""
        assert self._monitoring_state(skip_db=True) == 'False False False'

    def test_fake_keys_activate_when_skip_db_unset(self):
        """Without SKIP_DB the same keys switch both tools on, proving the wiring works"""
        pytest.importorskip('sentry_sdk')
        pytest.importorskip('langfuse')
        assert self._monitoring_state(skip_db=False) == 'True True True'

    @pytest.mark.parametrize('route, field', [
        ('/api/generate-sample', 'sentence'),
        ('/api/generate-translation', 'translation'),
    ])
    def test_gemini_routes_pass_no_langfuse_arguments_when_off(self, monkeypatch, route, field):
        """With Langfuse off, create() gets only plain OpenAI arguments (no 'name')"""
        import app as app_module
        monkeypatch.setitem(app_module.app.config, 'GEMINI_REASONING_EFFORT', 'low')
        calls = []

        class FakeCompletions:
            def create(self, **kwargs):
                calls.append(kwargs)
                message = type('Message', (), {'content': 'fake apple reply'})()
                return type('Response', (), {'choices': [type('Choice', (), {'message': message})()]})()

        class FakeClient:
            def __init__(self, **kwargs):
                self.chat = type('Chat', (), {'completions': FakeCompletions()})()

        monkeypatch.setattr(app_module, 'OpenAI', FakeClient)
        monkeypatch.setitem(app_module.app.config, 'GEMINI_API_KEY', 'test-key')
        app_module.app.config['TESTING'] = True
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        response = client.post(route, json={'word': 'apple'})
        assert response.status_code == 200
        assert response.get_json()[field] == 'fake apple reply'
        assert len(calls) == 1
        expected = {'model', 'messages', 'temperature'}
        if route == '/api/generate-translation':
            expected.add('reasoning_effort')  # Flash-Lite sentences send none
        assert set(calls[0]) == expected


class TestGeminiClientReuse:
    """Gemini calls share one client, so later calls reuse its open connection"""

    @staticmethod
    def _fake_openai(monkeypatch, made):
        """Stand-in OpenAI class that records each client it builds"""
        import app as app_module

        class FakeCompletions:
            def create(self, **kwargs):
                message = type('Message', (), {'content': 'fake apple reply'})()
                return type('Response', (), {'choices': [type('Choice', (), {'message': message})()]})()

        class FakeClient:
            def __init__(self, **kwargs):
                made.append(kwargs)
                self.chat = type('Chat', (), {'completions': FakeCompletions()})()

        monkeypatch.setattr(app_module, 'OpenAI', FakeClient)
        monkeypatch.setitem(app_module.app.config, 'GEMINI_API_KEY', 'test-key')
        return app_module

    def test_generate_routes_build_one_client_between_them(self, monkeypatch):
        made = []
        app_module = self._fake_openai(monkeypatch, made)
        app_module.app.config['TESTING'] = True
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        for route in ('/api/generate-sample', '/api/generate-translation', '/api/generate-sample'):
            assert client.post(route, json={'word': 'apple'}).status_code == 200
        assert made == [{'api_key': 'test-key', 'base_url': app_module.GEMINI_BASE_URL}]

    def test_different_options_get_their_own_client(self, monkeypatch):
        made = []
        app_module = self._fake_openai(monkeypatch, made)
        plain = app_module.gemini_client()
        quiz = app_module.gemini_client(timeout=8.0, max_retries=0)
        assert plain is not quiz
        assert app_module.gemini_client(timeout=8.0, max_retries=0) is quiz
        assert made[1] == {'api_key': 'test-key', 'base_url': app_module.GEMINI_BASE_URL,
                           'timeout': 8.0, 'max_retries': 0}

    def test_a_new_api_key_gets_a_new_client(self, monkeypatch):
        made = []
        app_module = self._fake_openai(monkeypatch, made)
        first = app_module.gemini_client()
        monkeypatch.setitem(app_module.app.config, 'GEMINI_API_KEY', 'other-key')
        assert app_module.gemini_client() is not first
        assert [kw['api_key'] for kw in made] == ['test-key', 'other-key']


class TestGeminiReasoningEffort:
    """Gemini calls ask for low reasoning effort, and fall back if a model rejects it"""

    @staticmethod
    def _client(calls, create):
        """A stand-in OpenAI client whose create() records its arguments then runs `create`"""
        def recording_create(**kwargs):
            calls.append(kwargs)
            return create(kwargs)
        completions = type('Completions', (), {'create': staticmethod(recording_create)})()
        return type('Client', (), {'chat': type('Chat', (), {'completions': completions})()})()

    @staticmethod
    def _bad_request():
        # openai>=3 depends on httpx2 instead of httpx; accept either
        try:
            import httpx
        except ImportError:
            import httpx2 as httpx
        from openai import BadRequestError
        response = httpx.Response(400, request=httpx.Request('POST', 'http://test'))
        return BadRequestError('unsupported setting', response=response, body=None)

    def test_sends_configured_effort(self, monkeypatch):
        """The configured effort goes out with the request"""
        from app import app, create_gemini_completion
        monkeypatch.setitem(app.config, 'GEMINI_REASONING_EFFORT', 'low')
        calls = []
        client = self._client(calls, lambda kwargs: 'reply')
        assert create_gemini_completion(client, 'm', 'hello', 'generate-sample') == 'reply'
        assert len(calls) == 1
        assert calls[0]['reasoning_effort'] == 'low'
        assert calls[0]['messages'] == [{'role': 'user', 'content': 'hello'}]

    def test_retries_without_effort_when_model_rejects_it(self, monkeypatch):
        """A 400 about the setting triggers one retry that omits it, so Generate still works"""
        from app import app, create_gemini_completion
        monkeypatch.setitem(app.config, 'GEMINI_REASONING_EFFORT', 'low')
        bad_request = self._bad_request()

        def create(kwargs):
            if 'reasoning_effort' in kwargs:
                raise bad_request
            return 'reply'

        calls = []
        client = self._client(calls, create)
        assert create_gemini_completion(client, 'm', 'hello', 'generate-sample') == 'reply'
        assert len(calls) == 2
        assert 'reasoning_effort' not in calls[1]

    def test_blank_setting_sends_no_effort(self, monkeypatch):
        """An empty GEMINI_REASONING_EFFORT keeps each model's default behavior"""
        from app import app, create_gemini_completion
        monkeypatch.setitem(app.config, 'GEMINI_REASONING_EFFORT', '')
        calls = []
        client = self._client(calls, lambda kwargs: 'reply')
        create_gemini_completion(client, 'm', 'hello', 'generate-sample')
        assert len(calls) == 1
        assert 'reasoning_effort' not in calls[0]

    def test_effort_argument_overrides_the_configured_one(self, monkeypatch):
        """The quiz asks for the model's own default even when translations use 'low'"""
        from app import app, create_gemini_completion
        monkeypatch.setitem(app.config, 'GEMINI_REASONING_EFFORT', 'low')
        calls = []
        client = self._client(calls, lambda kwargs: 'reply')
        create_gemini_completion(client, 'm', 'hello', 'generate-quiz-options', effort='')
        create_gemini_completion(client, 'm', 'hello', 'generate-quiz-options', effort='minimal')
        assert 'reasoning_effort' not in calls[0]
        assert calls[1]['reasoning_effort'] == 'minimal'

    @pytest.mark.parametrize('model, effort', [
        ('gemini-3.5-flash-lite', None),
        ('gemini-4-hydrogen', 'low'),
    ])
    def test_only_flash_lite_sentences_skip_the_configured_effort(self, monkeypatch, model, effort):
        """Flash-Lite sentences use the model's own default; Hydrogen keeps 'low'"""
        import app as app_module
        monkeypatch.setitem(app_module.app.config, 'GEMINI_REASONING_EFFORT', 'low')
        monkeypatch.setitem(app_module.app.config, 'GEMINI_API_KEY', 'test-key')
        calls = []
        message = type('Message', (), {'content': 'An apple a day.'})()
        reply = type('Response', (), {'choices': [type('Choice', (), {'message': message})()]})()
        fake = self._client(calls, lambda kwargs: reply)
        monkeypatch.setattr(app_module, 'gemini_client', lambda: fake)
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        response = client.post('/api/generate-sample', json={'word': 'apple', 'model': model})
        assert response.status_code == 200
        assert calls[0].get('reasoning_effort') == effort

    def test_other_errors_are_not_retried(self, monkeypatch):
        """Only a 400 response is retried; any other error reaches the route unchanged"""
        from app import app, create_gemini_completion
        monkeypatch.setitem(app.config, 'GEMINI_REASONING_EFFORT', 'low')

        def create(kwargs):
            raise RuntimeError('network down')

        calls = []
        client = self._client(calls, create)
        with pytest.raises(RuntimeError):
            create_gemini_completion(client, 'm', 'hello', 'generate-sample')
        assert len(calls) == 1


class TestPersistentCategories:
    """
    Categories persist until they are deleted on purpose.

    The list used to come from a GROUP BY over words, so a category vanished
    when its last word was deleted, and the refresh procedure TRUNCATEd the
    categories table to rebuild it. Now the categories table decides which
    categories exist, the refresh only updates counts, and DELETE
    /api/categories/<name> is the one way a category goes away.
    """

    def _app_source(self):
        from app import app
        with open(os.path.join(app.root_path, 'app.py'), encoding='utf-8') as f:
            return f.read()

    def _function_body(self, name):
        source = self._app_source()
        start = source.index(f'def {name}(')
        end = source.find('\n@app.route', start)
        return source[start:] if end == -1 else source[start:end]

    def test_delete_category_route_is_registered(self):
        """DELETE /api/categories/<name> should exist"""
        from app import app
        matches = [
            str(rule) for rule in app.url_map.iter_rules()
            if 'DELETE' in rule.methods and str(rule).startswith('/api/categories/')
        ]
        assert matches, 'DELETE /api/categories/<name> is not registered'

    def test_delete_category_route_takes_a_path_name(self):
        """Names contain CJK and spaces, so the route takes the rest of the path"""
        from app import app
        matches = [
            str(rule) for rule in app.url_map.iter_rules()
            if 'DELETE' in rule.methods and str(rule).startswith('/api/categories/')
        ]
        assert any('<path:name>' in rule for rule in matches)

    def test_ungrouped_category_name(self):
        """The fallback category has the agreed name"""
        from app import UNGROUPED_CATEGORY
        assert UNGROUPED_CATEGORY == '未分组单词'

    def test_delete_refuses_the_ungrouped_category(self):
        """未分组单词 is where orphaned words go, so it can never be deleted"""
        from app import app, UNGROUPED_CATEGORY
        app.config['TESTING'] = True
        client = app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        # Refused before any database access, so SKIP_DB is fine
        response = client.delete(f'/api/categories/{UNGROUPED_CATEGORY}')
        assert response.status_code == 400

    def test_delete_refuses_a_blank_name(self):
        """A missing name is refused before touching the database"""
        from app import app
        app.config['TESTING'] = True
        client = app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        response = client.delete('/api/categories/%20')
        assert response.status_code == 400

    def test_delete_is_refused_when_logged_out(self, monkeypatch):
        """The new route sits behind the same login check as the rest of the API"""
        from app import app
        app.config['TESTING'] = True
        monkeypatch.setitem(app.config, 'SITE_PASSWORD', 'test-password')
        client = app.test_client()
        response = client.delete('/api/categories/AI')
        assert response.status_code == 401

    def test_delete_moves_words_before_removing_the_category(self):
        """Words are moved first, so no row is left pointing at a deleted category"""
        body = self._function_body('delete_category')
        move_at = body.index('UPDATE words SET category = %s WHERE category = %s')
        remove_at = body.index('DELETE FROM categories WHERE name = %s')
        assert move_at < remove_at

    def test_delete_drops_copies_already_in_the_target(self):
        """A word already in 未分组单词 is not moved again, which would break the unique key"""
        body = self._function_body('delete_category')
        assert 'DELETE FROM words' in body
        assert 'AS target' in body

    def test_delete_is_one_transaction(self):
        """Move and remove commit together, so a failure leaves nothing half-done"""
        body = self._function_body('delete_category')
        assert body.count('conn.commit()') >= 1
        assert body.index('UPDATE words SET category') < body.index('conn.commit()')
        assert 'conn.rollback()' in body

    def test_category_list_includes_empty_categories(self):
        """The list reads the categories table, so a category with no words still appears"""
        body = self._function_body('get_categories')
        assert 'FROM categories c' in body
        assert 'COALESCE(s.word_count, 0)' in body

    def test_word_add_creates_the_category_row(self):
        """Adding a word under a new name records the category"""
        body = self._function_body('add_word')
        assert 'ensure_category_row(cursor, category)' in body

    def test_copy_into_category_creates_the_category_row(self):
        body = self._function_body('add_word_category')
        assert 'ensure_category_row(cursor, new_category)' in body

    def test_move_creates_the_category_row(self):
        body = self._function_body('change_word_category')
        assert 'ensure_category_row(cursor, new_category)' in body

    def test_word_delete_does_not_remove_the_category_row(self):
        """Deleting a word must leave the categories table alone"""
        body = self._function_body('delete_word')
        assert 'FROM categories' not in body
        assert 'DELETE FROM categories' not in body

    def _procedure_sql(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               'database', 'init_database.sql'), encoding='utf-8') as f:
            sql = f.read()
        start = sql.index('CREATE PROCEDURE IF NOT EXISTS update_category_counts()')
        return sql[start:sql.index('END //', start)]

    def test_refresh_procedure_never_truncates(self):
        """TRUNCATE is what made empty categories disappear"""
        assert 'TRUNCATE' not in self._procedure_sql().upper()

    def test_refresh_procedure_zeroes_empty_categories(self):
        """A category whose words are all gone is kept, with a count of 0"""
        assert 'COALESCE(s.word_count, 0)' in self._procedure_sql()

    def test_migration_script_replaces_the_procedure_without_truncating(self):
        """The live database gets the same procedure as a fresh install"""
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'scripts', 'migrate_persistent_categories.py')
        with open(path, encoding='utf-8') as f:
            source = f.read()
        assert 'DROP PROCEDURE IF EXISTS update_category_counts' in source
        assert 'TRUNCATE TABLE' not in source.upper()

    def test_quiz_picker_hides_empty_categories(self):
        """A quiz on a category with no words has nothing to ask"""
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'quiz.js'), encoding='utf-8') as f:
            js = f.read()
        assert 'word_count > 0' in js

    def test_vocab_page_has_delete_category_button(self):
        from app import app
        with open(os.path.join(app.root_path, 'templates', 'index.html'), encoding='utf-8') as f:
            markup = f.read()
        assert 'id="deleteCategoryBtn"' in markup

    def test_delete_button_is_wired_to_the_handler(self):
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            js = f.read()
        assert "addEventListener('click', deleteCurrentCategory)" in js
        assert 'UNGROUPED_CATEGORY' in js

    def _app_js(self):
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            return f.read()

    def test_vocab_selector_lists_only_categories_with_words(self):
        """categorySelect is filled from the non-empty list"""
        js = self._app_js()
        start = js.index('function populateCategoryDropdown(')
        body = js[start:js.index('\n}', start)]
        move_at = body.index('Elements.changeCategorySelect.innerHTML')
        assert 'nonEmpty = sortedCategories.filter(cat => cat.word_count > 0)' in body
        assert 'nonEmpty.forEach' in body[:move_at]
        assert 'sortedCategories.forEach' not in body[:move_at]

    def test_move_dropdown_lists_empty_categories(self):
        """changeCategorySelect is filled from every category, including empty ones"""
        js = self._app_js()
        start = js.index('function populateCategoryDropdown(')
        body = js[start:js.index('\n}', start)]
        move_at = body.index('Elements.changeCategorySelect.innerHTML')
        assert 'sortedCategories.forEach' in body[move_at:]

    def test_add_word_modal_still_gets_empty_categories(self):
        """AppState.categories keeps every category for the Add New Word dropdown"""
        js = self._app_js()
        start = js.index('function populateCategoryDropdown(')
        body = js[start:js.index('\n}', start)]
        assert 'AppState.categories = sortedCategories;' in body

    def test_delete_button_sits_in_the_move_row(self):
        """The button lives beside Move, and it works on the Move dropdown's selection"""
        from app import app
        with open(os.path.join(app.root_path, 'templates', 'index.html'), encoding='utf-8') as f:
            markup = f.read()
        actions = markup.index('class="word-actions"')
        button = markup.index('id="deleteCategoryBtn"')
        assert actions < button < markup.index('id="deleteWordBtn"')

    def test_delete_targets_the_move_dropdown(self):
        js = self._app_js()
        start = js.index('async function deleteCurrentCategory(')
        body = js[start:js.index('\n}', start)]
        assert 'Elements.changeCategorySelect.value' in body
        assert 'Elements.categorySelect.value' not in body
        assert "changeCategorySelect.addEventListener('change'" in js

    def test_reload_returns_to_welcome_when_the_category_on_screen_is_gone(self):
        """A reload that drops the open category falls back to the welcome screen"""
        js = self._app_js()
        start = js.index('function populateCategoryDropdown(')
        body = js[start:js.index('\n}', start)]
        assert 'handleCategoryChange({ target: Elements.categorySelect })' in body


class FakeCursor:
    """Minimal cursor stand-in: returns canned rows and records executed SQL."""

    def __init__(self, row=None):
        self.row = row
        self.executed = []

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, cursor):
        self._cursor = cursor

    def cursor(self, *args, **kwargs):
        return self._cursor

    def close(self):
        pass


class TestWordImagesInMysql:
    """Images are stored in MySQL and served only to logged-in users"""

    @pytest.fixture
    def client(self):
        from app import app
        app.config['TESTING'] = True
        return app.test_client()

    def test_ensure_word_images_table_is_callable(self):
        import app as app_module
        assert callable(app_module.ensure_word_images_table)

    def test_guess_image_mime(self):
        from app import guess_image_mime
        assert guess_image_mime('a.jpg') == 'image/jpeg'
        assert guess_image_mime('a.PNG') == 'image/png'
        assert guess_image_mime('a.webp') == 'image/webp'
        assert guess_image_mime('noext') == 'image/jpeg'

    def test_blob_cleanup_skips_empty_candidates(self):
        from app import delete_unreferenced_image_blobs
        cursor = FakeCursor()
        delete_unreferenced_image_blobs(cursor, [None, ''])
        assert cursor.executed == []

    def test_blob_cleanup_keeps_still_referenced_images(self):
        """The DELETE must exclude any filename a words row still points at"""
        from app import delete_unreferenced_image_blobs
        cursor = FakeCursor()
        delete_unreferenced_image_blobs(cursor, ['b.jpg', 'a.jpg', 'a.jpg', None])
        sql, params = cursor.executed[0]
        assert 'NOT IN' in sql and 'image_file_2' in sql
        assert params == ['a.jpg', 'b.jpg']

    def test_image_route_requires_login(self, client):
        from app import app
        app.config['SITE_PASSWORD'] = 'secret'
        try:
            response = client.get('/api/word-image/x.jpg')
            assert response.status_code == 401
        finally:
            app.config['SITE_PASSWORD'] = None

    def test_image_route_serves_bytes_privately(self, client, monkeypatch):
        import app as app_module
        cursor = FakeCursor(row=('image/png', bytearray(b'\x89PNGdata')))
        monkeypatch.setattr(app_module, 'get_db_connection', lambda: FakeConnection(cursor))
        response = client.get('/api/word-image/x.png')
        assert response.status_code == 200
        assert response.mimetype == 'image/png'
        assert response.data == b'\x89PNGdata'
        assert 'private' in response.headers['Cache-Control']
        assert 'immutable' in response.headers['Cache-Control']

    def test_image_route_404_when_missing(self, client, monkeypatch):
        import app as app_module
        cursor = FakeCursor(row=None)
        monkeypatch.setattr(app_module, 'get_db_connection', lambda: FakeConnection(cursor))
        assert client.get('/api/word-image/nope.jpg').status_code == 404

    def test_pages_no_longer_use_static_image_urls(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for name in ('app.js', 'quiz.js'):
            with open(os.path.join(root, 'static', 'js', name), encoding='utf-8') as f:
                source = f.read()
            assert '/static/images/word_images/' not in source
            assert '/api/word-image/' in source


class TestSwipeNavigation:
    """Left/right swipe on the word card moves to the next/previous word"""

    def _app_js(self):
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            return f.read()

    def _swipe_directions(self, cases):
        """Run the real getSwipeDirection in Node; skip when Node is absent"""
        import json
        import shutil
        import subprocess
        node = shutil.which('node')
        if not node:
            pytest.skip('node not installed')
        js = self._app_js()
        start = js.index('const SWIPE_MIN_DISTANCE')
        end = js.index('/**\n * Let a horizontal swipe')
        script = js[start:end] + f'\nconsole.log(JSON.stringify({json.dumps(cases)}.map(([x, y]) => getSwipeDirection(x, y))));'
        result = subprocess.run([node, '-e', script], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    def test_swipe_left_goes_to_next_word(self):
        assert self._swipe_directions([[-120, 5]]) == [1]

    def test_swipe_right_goes_to_previous_word(self):
        assert self._swipe_directions([[120, -5]]) == [-1]

    def test_short_movement_is_not_a_swipe(self):
        """A tap or small wobble must not change the word"""
        assert self._swipe_directions([[-59, 0], [0, 0], [59, 0]]) == [0, 0, 0]

    def test_mostly_vertical_movement_is_not_a_swipe(self):
        """Scrolling the page with a slightly diagonal finger must not navigate"""
        assert self._swipe_directions([[-100, 90], [100, -90], [-70, 200]]) == [0, 0, 0]

    def test_clearly_horizontal_diagonal_still_counts(self):
        assert self._swipe_directions([[-150, 60]]) == [1]

    def test_swipe_is_wired_to_navigate_word_on_the_card(self):
        js = self._app_js()
        assert 'setupSwipeNavigation();' in js
        start = js.index('function setupSwipeNavigation()')
        body = js[start:js.index('\n}\n', start)]
        assert 'Elements.wordCard' in body
        assert 'navigateWord(direction)' in body

    def test_mouse_drag_is_ignored(self):
        """Mouse dragging stays free for selecting text"""
        js = self._app_js()
        start = js.index('function setupSwipeNavigation()')
        body = js[start:js.index('\n}\n', start)]
        assert "event.pointerType === 'mouse'" in body

    def test_swipe_does_not_start_on_editable_controls(self):
        js = self._app_js()
        assert 'textarea' in js.split('const SWIPE_IGNORE_SELECTOR')[1].split(';')[0]

    def test_card_leaves_horizontal_gestures_to_the_page(self):
        from app import app
        with open(os.path.join(app.root_path, 'static', 'css', 'style.css'), encoding='utf-8') as f:
            css = f.read()
        assert '.vocab-page .word-card {\n    touch-action: pan-y pinch-zoom;' in css

    def test_quiz_page_has_no_swipe_handler(self):
        """Swipe is vocab-page only; the quiz has no 'previous word'"""
        from app import app
        with open(os.path.join(app.root_path, 'static', 'js', 'quiz.js'), encoding='utf-8') as f:
            assert 'Swipe' not in f.read()


class TestModelSpecificSamplePrompt:
    """gemini-3.5-flash-lite gets the noun-aware prompt; everything else a plain one"""

    def test_flash_lite_gets_noun_aware_prompt(self):
        from utils.sample_prompts import build_sample_prompt
        prompt = build_sample_prompt('gemini-3.5-flash-lite', 'brunt')
        assert 'noun or noun phrase' in prompt
        assert 'explains what it is' in prompt
        # The word itself is required, for nouns too
        assert 'MUST contain "brunt" itself' in prompt
        assert 'nouns included' in prompt

    def test_hydrogen_gets_plain_prompt_without_noun_rule(self):
        from utils.sample_prompts import build_sample_prompt
        prompt = build_sample_prompt('gemini-4-hydrogen', 'brunt')
        assert 'noun' not in prompt.lower()
        assert 'IELTS' in prompt

    def test_unknown_model_falls_back_to_plain_prompt(self):
        from utils.sample_prompts import build_sample_prompt, PLAIN_IELTS_PROMPT
        assert build_sample_prompt('gemini-3.7-flash', 'x') == PLAIN_IELTS_PROMPT.replace('{word}', 'x')

    def test_word_is_substituted_everywhere_and_braces_are_safe(self):
        from utils.sample_prompts import build_sample_prompt
        for model in ('gemini-4-hydrogen', 'gemini-3.5-flash-lite'):
            prompt = build_sample_prompt(model, 'set {up}')
            assert '{word}' not in prompt
            assert prompt.count('"set {up}"') >= 1

    def test_generate_sample_route_uses_model_specific_prompt(self, monkeypatch):
        """The route sends the noun-aware prompt for flash-lite and the plain one for hydrogen"""
        import app as app_module
        sent = []

        class FakeMessage:
            content = 'A sentence with brunt.'

        class FakeChoice:
            message = FakeMessage()

        class FakeResponse:
            choices = [FakeChoice()]

        def fake_completion(client, model, prompt, trace_name, **kwargs):
            sent.append((model, prompt))
            return FakeResponse()

        monkeypatch.setattr(app_module, 'create_gemini_completion', fake_completion)
        monkeypatch.setattr(app_module, 'OpenAI', lambda **kw: object())
        monkeypatch.setitem(app_module.app.config, 'TESTING', True)
        monkeypatch.setitem(app_module.app.config, 'GEMINI_API_KEY', 'test-key')
        client = app_module.app.test_client()
        for model in ('gemini-3.5-flash-lite', 'gemini-4-hydrogen'):
            response = client.post('/api/generate-sample', json={'word': 'brunt', 'model': model})
            assert response.status_code == 200
        assert 'noun or noun phrase' in sent[0][1]
        assert 'noun' not in sent[1][1].lower()

    def test_config_default_model_is_flash_lite(self):
        import importlib
        import config
        old = os.environ.pop('GEMINI_MODEL', None)
        try:
            importlib.reload(config)
            assert config.Config.GEMINI_MODEL == 'gemini-3.5-flash-lite'
        finally:
            if old is not None:
                os.environ['GEMINI_MODEL'] = old
            importlib.reload(config)

    def test_dropdowns_offer_only_the_two_models_with_flash_lite_selected(self):
        import re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, 'templates', 'index.html'), encoding='utf-8') as f:
            html = f.read()
        for select_id in ('transModelSelect', 'modelSelect'):
            block = re.search(rf'<select id="{select_id}".*?</select>', html, re.S).group(0)
            values = re.findall(r'<option value="([^"]+)"', block)
            assert values == ['gemini-3.5-flash-lite', 'gemini-4-hydrogen']
            assert 'value="gemini-3.5-flash-lite" selected' in block
            assert block.count(' selected') == 1

    def test_js_fallbacks_use_flash_lite(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, 'static', 'js', 'app.js'), encoding='utf-8') as f:
            js = f.read()
        assert 'gemini-3.7' not in js
        assert js.count("'gemini-3.5-flash-lite'") >= 3
        assert "'gemini-4-hydrogen'" not in js


class TestDropRepeatedTranslation:
    """Generate translation shows a translation once when Gemini repeats it"""

    @pytest.mark.parametrize('text, expected', [
        ('瀑布，瀑布', '瀑布'),
        ('瀑布， 瀑布', '瀑布'),
        ('northerner，northerner', 'northerner'),
        ('瀑布，飞瀑', '瀑布，飞瀑'),
        ('公顷，公頃', '公顷，公頃'),          # a variant is not an exact repeat
        ('失言', '失言'),
        ('辅修，副修，辅修', '辅修，副修'),
        ('', ''),
    ])
    def test_only_exact_repeats_are_dropped(self, text, expected):
        from app import drop_repeated_translation
        assert drop_repeated_translation(text) == expected

    def test_route_drops_the_repeat(self, monkeypatch):
        import app as app_module

        class FakeResponse:
            choices = [type('Choice', (), {'message': type('Message', (), {'content': '瀑布，瀑布'})()})()]

        monkeypatch.setattr(app_module, 'create_gemini_completion', lambda *a, **kw: FakeResponse())
        monkeypatch.setattr(app_module, 'OpenAI', lambda **kw: object())
        monkeypatch.setitem(app_module.app.config, 'TESTING', True)
        monkeypatch.setitem(app_module.app.config, 'GEMINI_API_KEY', 'test-key')
        client = app_module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        response = client.post('/api/generate-translation', json={'word': 'waterfall'})
        assert response.get_json() == {'success': True, 'translation': '瀑布'}
