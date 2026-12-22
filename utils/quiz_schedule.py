"""
Forgetting-curve schedule for the quiz page.

A word's srs_interval is its memory strength S: the days after which the chance
of recalling it has fallen to 90%. The estimate for today is
0.9 ** (days since the last answer / S), so a word is due when S days have
passed, and the word with the highest days/S is the one most likely forgotten.

Every date here is a calendar date in the app's timezone, so a word becomes due
at local midnight. No function here reads the clock or the database.
"""

from datetime import timedelta

# Categories the schedule applies to; the others keep the older quiz behaviour.
SCHEDULED_CATEGORIES = ("AI_CS",)

DAILY_WORD_LIMIT = 25
DAILY_NEW_WORDS = 4

RECALL_AT_DUE = 0.9
FIRST_CORRECT_DAYS = 7
MIN_STRENGTH = 1
MAX_STRENGTH = 180
GROWTH = {"flashcard": 2.0, "quiz": 1.5}  # multiple choice can be guessed
LAPSE_FACTOR = 0.3

RESULTS_BY_MODE = {
    "flashcard": ("remember", "not_remember"),
    "quiz": ("correct", "incorrect"),
}

# word has the collation of words.word, so the two compare the same way.
CREATE_QUIZ_ANSWERS_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS quiz_answers (
        id INT AUTO_INCREMENT PRIMARY KEY,
        word_id INT NOT NULL,
        word VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
        category VARCHAR(100) NOT NULL,
        mode VARCHAR(20) NOT NULL,
        result VARCHAR(20) NOT NULL,
        scheduled TINYINT NOT NULL DEFAULT 0,
        is_retry TINYINT NOT NULL DEFAULT 0,
        was_new TINYINT NOT NULL DEFAULT 0,
        corrected TINYINT NOT NULL DEFAULT 0,
        recall_estimate FLOAT DEFAULT NULL,
        interval_before INT DEFAULT NULL,
        due_before DATETIME DEFAULT NULL,
        last_quizzed_before DATE DEFAULT NULL,
        interval_after INT DEFAULT NULL,
        quiz_date DATE NOT NULL,
        answered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_quiz_date (quiz_date, category),
        INDEX idx_word (word)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
"""


def is_scheduled(category):
    return category in SCHEDULED_CATEGORIES


def is_new_word(state):
    """True when the word has never been answered in the quiz"""
    return state["last_quizzed"] is None and state["next_review_date"] is None


def last_answer_date(state):
    """
    The date of the word's last answer, or None for a new word.

    Words answered before last_quizzed existed only have a due date, which was
    the answer date plus the interval.
    """
    if state["last_quizzed"] is not None:
        return state["last_quizzed"]
    if state["next_review_date"] is None:
        return None
    return state["next_review_date"].date() - timedelta(days=state["srs_interval"] or 0)


def _elapsed_days(state, today):
    return max(0, (today - last_answer_date(state)).days)


def _strength(state):
    return max(MIN_STRENGTH, state["srs_interval"] or 0)


def recall_estimate(state, today):
    """Estimated chance (0 to 1) of recalling the word today; None if new"""
    if is_new_word(state):
        return None
    return RECALL_AT_DUE ** (_elapsed_days(state, today) / _strength(state))


def next_schedule(state, mode, passed, today):
    """
    The word's new strength and due date after an answer.

    Args:
        state: dict with srs_interval, next_review_date (datetime) and
            last_quizzed (date), as they were before the answer
        mode: 'flashcard' or 'quiz'
        passed: whether the word was remembered
        today: the date of the answer

    Returns:
        (strength in days, due date)
    """
    if not passed:
        # Due tomorrow whatever strength is left; the strength decides how
        # quickly the gap grows back.
        strength = MIN_STRENGTH if is_new_word(state) else _whole_days(_strength(state) * LAPSE_FACTOR)
        return strength, today + timedelta(days=1)

    if is_new_word(state):
        strength = FIRST_CORRECT_DAYS
    else:
        # Remembering after a longer wait than planned proves that longer wait
        proven = max(_strength(state), _elapsed_days(state, today))
        strength = _whole_days(proven * GROWTH[mode])
    return strength, today + timedelta(days=strength)


def _whole_days(days):
    return min(MAX_STRENGTH, max(MIN_STRENGTH, int(days + 0.5)))


def parse_word_ids(text, limit=200):
    """Word ids from a comma-separated query parameter; anything else is dropped"""
    ids = [int(part) for part in (text or "").split(",") if part.isascii() and part.isdigit()]
    return ids[-limit:]
