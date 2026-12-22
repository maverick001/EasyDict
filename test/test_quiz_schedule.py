"""Forgetting-curve quiz schedule: the rules, and the routes that apply them."""

import os
import sys
from datetime import date, datetime, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_review_fixes import ScriptedCursor, js_function_body, read_source, run_route  # noqa: E402,F401
from utils.quiz_schedule import (  # noqa: E402
    DAILY_WORD_LIMIT,
    MAX_STRENGTH,
    next_schedule,
    parse_word_ids,
    recall_estimate,
)

TODAY = date(2026, 12, 22)
NEW = {'srs_interval': 0, 'next_review_date': None, 'last_quizzed': None}


def state(strength, days_ago):
    last = TODAY - timedelta(days=days_ago)
    due = datetime.combine(last + timedelta(days=strength), datetime.min.time())
    return {'srs_interval': strength, 'next_review_date': due, 'last_quizzed': last}


class TestRules:
    @pytest.mark.parametrize('before, mode, passed, strength, due_in', [
        (NEW, 'flashcard', True, 7, 7),
        (NEW, 'quiz', True, 7, 7),
        (NEW, 'flashcard', False, 1, 1),
        (state(6, 6), 'flashcard', True, 12, 12),
        (state(6, 6), 'quiz', True, 9, 9),
        (state(1, 1), 'quiz', True, 2, 2),          # always grows
        (state(3, 60), 'flashcard', True, 120, 120),  # builds on the days waited
        (state(150, 150), 'flashcard', True, MAX_STRENGTH, MAX_STRENGTH),
        (state(20, 20), 'flashcard', False, 6, 1),  # tomorrow, but not from zero
        (state(1, 1), 'quiz', False, 1, 1),
    ])
    def test_next_schedule(self, before, mode, passed, strength, due_in):
        assert next_schedule(before, mode, passed, TODAY) == (strength, TODAY + timedelta(days=due_in))

    def test_recall_is_ninety_percent_when_due(self):
        assert recall_estimate(state(6, 6), TODAY) == pytest.approx(0.9)
        assert recall_estimate(state(6, 0), TODAY) == 1
        assert recall_estimate(NEW, TODAY) is None

    def test_word_scheduled_before_last_quizzed_existed(self):
        old = {'srs_interval': 6, 'next_review_date': datetime(2026, 12, 14, 11, 10), 'last_quizzed': None}
        # Last answered on 8 December, 14 days ago
        assert next_schedule(old, 'flashcard', True, TODAY)[0] == 28

    def test_parse_word_ids(self):
        assert parse_word_ids('3,x,5, 7,-1,') == [3, 5]
        assert parse_word_ids(None) == []


ANSWERED = 'SELECT word, MAX(was_new)'
DUE = 'AND next_review_date < %s'
FRESH = 'next_review_date IS NULL AND last_quizzed IS NULL ORDER BY RAND()'
WORD = {'id': 1, 'word': 'tensor', 'translation': '张量'}


class TestNextWord:
    def ask(self, run_route, answers, query=''):
        response, cursor, _ = run_route(
            'get', f'/api/quiz/next-word?category=AI_CS&mode=flashcard{query}', ScriptedCursor(answers))
        return response, cursor

    def test_due_word_comes_before_a_new_one(self, run_route):
        response, cursor = self.ask(run_route, {DUE: [WORD], FRESH: [{'id': 2}]})
        assert response.get_json()['word']['id'] == 1
        assert cursor.index_of(FRESH) == -1

    def test_new_word_when_nothing_is_due(self, run_route):
        response, _ = self.ask(run_route, {FRESH: [WORD]})
        assert response.get_json()['word']['id'] == 1

    def test_stops_after_the_daily_new_words(self, run_route):
        rows = [{'word': f'w{i}', 'was_new': 1} for i in range(4)]
        response, cursor = self.ask(run_route, {ANSWERED: rows, FRESH: [WORD]})
        assert response.status_code == 404
        assert response.get_json()['reason'] == 'daily_done'

    def test_stops_at_the_daily_limit(self, run_route):
        rows = [{'word': f'w{i}', 'was_new': 0} for i in range(DAILY_WORD_LIMIT)]
        response, cursor = self.ask(run_route, {ANSWERED: rows, DUE: [WORD]})
        assert response.status_code == 404
        assert cursor.index_of(DUE) == -1

    def test_word_being_answered_counts_and_is_not_asked_again(self, run_route):
        answered = [{'word': f'w{i}', 'was_new': 1} for i in range(3)]
        on_screen = [{'word': 'fourth', 'last_quizzed': None, 'next_review_date': None}]
        response, cursor = self.ask(
            run_route, {'WHERE id IN': on_screen, ANSWERED: answered, FRESH: [WORD]}, '&exclude=9')
        assert response.status_code == 404
        assert 'fourth' in cursor.params_of(DUE)

    def test_missed_words_are_ranked_first(self, run_route):
        _, cursor = self.ask(run_route, {DUE: [WORD]})
        order = cursor.statements[cursor.index_of(DUE)][0].split('ORDER BY')[1]
        assert order.index('<= 1 DESC') < order.index('GREATEST')

    def test_word_without_options_is_named_and_can_be_skipped(self, run_route, monkeypatch):
        import app as app_module

        def no_options(word, wrong_count):
            raise app_module.QuizOptionsError('no options')

        monkeypatch.setattr(app_module, 'generate_quiz_distractors', no_options)
        response, cursor, _ = run_route(
            'get', '/api/quiz/next-word?category=AI_CS&mode=quiz&skip=7', ScriptedCursor({DUE: [WORD]}))
        assert response.status_code == 503
        assert response.get_json()['word_id'] == 1
        assert 'id NOT IN' in cursor.statements[cursor.index_of(DUE)][0]
        assert 7 in cursor.params_of(DUE)

    def test_flashcards_ignore_skipped_words(self, run_route):
        _, cursor = self.ask(run_route, {DUE: [WORD]}, '&skip=7')
        assert 7 not in cursor.params_of(DUE)

    def test_other_categories_keep_the_old_selection(self, run_route):
        cursor = ScriptedCursor({'FROM words': [WORD]})
        run_route('get', '/api/quiz/next-word?category=Law&mode=flashcard', cursor)
        assert cursor.index_of('next_review_date <= NOW()') != -1
        assert cursor.index_of('quiz_answers') == -1


STATE = 'last_quizzed FROM words WHERE id'
ANSWERED_TODAY = 'SELECT 1 FROM quiz_answers'


class TestAnswers:
    def answer(self, run_route, result, mode, answers, category='AI_CS'):
        return run_route('post', '/api/quiz/result', ScriptedCursor(answers), json={
            'word_id': 1, 'result': result, 'mode': mode, 'category': category})

    def test_multiple_choice_moves_the_schedule(self, run_route):
        response, cursor, connection = self.answer(
            run_route, 'correct', 'quiz', {STATE: [{'word': 'tensor', **NEW}]})
        assert response.get_json()['new_interval'] == 7
        assert cursor.index_of('UPDATE words') != -1
        assert cursor.index_of('quiz_score') != -1
        assert connection.commits == 1

    def test_second_answer_of_the_day_is_practice(self, run_route):
        response, cursor, _ = self.answer(
            run_route, 'correct', 'quiz', {STATE: [{'word': 'tensor', **state(1, 0)}], ANSWERED_TODAY: [{'1': 1}]})
        assert response.get_json()['is_retry'] is True
        assert cursor.index_of('UPDATE words') == -1
        assert cursor.index_of('quiz_score') == -1

    def test_result_must_fit_the_mode(self, run_route):
        response, _, _ = self.answer(run_route, 'correct', 'flashcard', {})
        assert response.status_code == 400

    def test_other_categories_keep_the_old_gaps(self, run_route):
        response, cursor, _ = self.answer(
            run_route, 'remember', 'flashcard', {STATE: [{'word': 'tort', **state(3, 3)}]}, category='Law')
        assert response.get_json()['new_interval'] == 6
        assert response.get_json()['answer_id'] == 1


class TestUndo:
    ANSWER = {
        'id': 5, 'word': 'tensor', 'mode': 'flashcard', 'result': 'remember', 'scheduled': 1, 'is_retry': 0,
        'quiz_date': TODAY, 'interval_before': 20, 'last_quizzed_before': TODAY - timedelta(days=20),
        'due_before': datetime(2026, 12, 22),
    }

    def undo(self, run_route, **changes):
        cursor = ScriptedCursor({'SELECT * FROM quiz_answers': [{**self.ANSWER, **changes}]})
        return run_route('post', '/api/quiz/undo', cursor, json={'answer_id': 5})

    def test_recalculates_from_before_the_answer(self, run_route):
        response, cursor, _ = self.undo(run_route)
        assert response.get_json()['new_interval'] == 6
        assert cursor.params_of('UPDATE words')[0] == TODAY + timedelta(days=1)
        assert cursor.index_of('daily_study_log') == -1

    def test_only_a_remember_can_be_changed(self, run_route):
        response, cursor, _ = self.undo(run_route, result='not_remember')
        assert response.status_code == 409
        assert cursor.index_of('UPDATE words') == -1


def test_quiz_page_knows_the_scheduled_categories(monkeypatch):
    import app as app_module
    monkeypatch.setitem(app_module.app.config, 'SITE_PASSWORD', None)
    page = app_module.app.test_client().get('/quiz').get_data(as_text=True)
    assert 'data-scheduled-categories="[&#34;AI_CS&#34;]"' in page


def test_sentences_are_hidden_until_answered():
    source = read_source('static', 'js', 'quiz.js')
    assert "sentencesDisplay.style.display = 'none'" in js_function_body(source, 'displayWord')
    for answer, reveal in (('handleResult', 'showFlashcardAnswer'), ('handleChoiceSelection', 'showChoiceResult')):
        assert f'{reveal}()' in js_function_body(source, answer)
        assert "sentencesDisplay.style.display = ''" in js_function_body(source, reveal)
