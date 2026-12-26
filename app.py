"""
BKDict - Vocabulary Web Application
Main Flask application with REST API endpoints
Author: Built for vocabulary learning and management
"""

from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    Response,
    send_from_directory,
    session,
    redirect,
    url_for,
)
from functools import wraps
import mysql.connector
from mysql.connector import pooling
import os
import requests
import platform
from config import Config
from utils import parse_and_import_xml, XMLParserError
from utils.word_images import CREATE_WORD_IMAGES_TABLE_SQL
from utils.settings import (
    CREATE_APP_SETTINGS_TABLE_SQL,
    DEFAULT_SETTINGS,
    HISTORY_RANGES,
    calculate_debt,
    parse_settings,
    parse_start_date,
    resolve_timezone,
    serialize_setting,
    validate_settings,
    zero_fill_history,
)
from utils.sample_prompts import MODEL_FLASH_LITE, build_sample_prompt, build_retry_prompt
from utils.quiz_options import EXTRA_OPTIONS, build_options_prompt, parse_options_reply
from utils.quiz_schedule import (
    CREATE_QUIZ_ANSWERS_TABLE_SQL,
    DAILY_NEW_WORDS,
    DAILY_WORD_LIMIT,
    RESULTS_BY_MODE,
    SCHEDULED_CATEGORIES,
    is_new_word,
    is_scheduled,
    next_schedule,
    parse_word_ids,
    recall_estimate,
)
from utils.word_match import sentence_uses_word
from utils.word_types import parse_word_types
from utils.ipa import IPA_MODEL, build_ipa_prompt, extract_ipa
from utils import word_image_gen
from utils.monitoring import (
    init_sentry,
    get_openai_class,
    langfuse_kwargs,
    capture_exception,
    flush_sentry,
    flush_langfuse,
)
from datetime import datetime, date, timedelta, timezone
from PIL import Image
import io
import hashlib
import sys
import threading
import time
import traceback
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# Optional monitoring (off unless keys are set and SKIP_DB is not true).
# Sentry must start before the Flask app is created.
init_sentry()

# The OpenAI client class. Importing it takes longer than starting the rest of
# the app, so it is loaded by load_openai() instead of here.
OpenAI = None
_openai_lock = threading.Lock()


def load_openai():
    """Return the OpenAI client class, importing it on the first call"""
    global OpenAI
    with _openai_lock:
        if OpenAI is None:
            OpenAI = get_openai_class()
        return OpenAI


def preload_openai():
    """
    Load OpenAI in the background so the first Generate does not wait for it.
    A Generate that arrives earlier waits only for the rest of the import.
    """

    def _load():
        try:
            load_openai()
        except Exception as err:  # the next Generate tries again and reports it
            print(f"[WARN] Could not preload OpenAI: {err}")

    if OpenAI is None:
        threading.Thread(target=_load, daemon=True).start()


# Initialize Flask application
app = Flask(__name__)

app.config.from_object(Config)

# Initialize rate limiter for login protection
# 6 attempts per minute per IP - prevents brute force attacks
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],  # No default limit on other routes
    storage_uri="memory://",  # In-memory storage (resets on restart - OK for Vercel)
)

# Disable caching for development (prevents browser caching issues)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.teardown_request
def flush_monitoring(exc):
    """Send queued Sentry events before Vercel freezes the function (Vercel only)"""
    flush_sentry()


def report_api_error(exc):
    """
    Record an exception that a route is about to turn into a JSON 500.

    The routes catch everything so the page always gets JSON back, which also
    hides the failure from Flask and Sentry. This puts the traceback in the
    server log (Vercel runtime logs) and sends it to Sentry when that is on.
    Call it from inside the except block. Never raises.
    """
    try:
        print(f"[ERROR] {request.method} {request.path} failed:", file=sys.stderr)
        traceback.print_exc()
    except Exception:
        pass
    capture_exception(exc)


# Static files: a URL carrying ?v=<content hash> can be cached for a year,
# because an edited file gets a new hash and so a new URL. s-maxage lets
# Vercel's CDN answer without starting the Python function.
STATIC_VERSIONED_CACHE = "public, max-age=31536000, s-maxage=31536000, immutable"
# Without a version the browser may keep a copy but must check it is current.
STATIC_UNVERSIONED_CACHE = "no-cache"

# filename -> ((mtime, size), hash), so a file is re-read only after an edit
_static_version_cache = {}


def static_file_version(filename):
    """
    Short content hash of a file under static/, for cache-busting URLs.

    Args:
        filename: path relative to the static folder, e.g. 'css/style.css'

    Returns:
        A 10-character hex string, or None if the file cannot be read
    """
    path = os.path.join(app.static_folder, *filename.split("/"))
    try:
        stat = os.stat(path)
        signature = (stat.st_mtime_ns, stat.st_size)
        cached = _static_version_cache.get(filename)
        if cached and cached[0] == signature:
            return cached[1]
        with open(path, "rb") as f:
            version = hashlib.sha256(f.read()).hexdigest()[:10]
    except OSError:
        return None
    _static_version_cache[filename] = (signature, version)
    return version


@app.url_defaults
def add_static_version(endpoint, values):
    """Give every url_for('static', ...) link a ?v=<content hash>"""
    if endpoint != "static" or "v" in values:
        return
    version = static_file_version(values.get("filename") or "")
    if version:
        values["v"] = version


@app.after_request
def add_header(response):
    """Set caching: long-lived for versioned static files, off for the rest"""
    # Word images set their own `private` caching: their filenames never change
    # content, and caching them saves a database round trip per view.
    if request.endpoint == "serve_word_image" and response.status_code in (200, 304):
        return response
    if request.endpoint == "static" and response.status_code in (200, 304):
        response.headers["Cache-Control"] = (
            STATIC_VERSIONED_CACHE if request.args.get("v") else STATIC_UNVERSIONED_CACHE
        )
        return response
    response.headers["Cache-Control"] = (
        "no-store, no-cache, must-revalidate, post-check=0, pre-check=0, max-age=0"
    )
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "-1"
    return response


# ============================================
# Password Protection
# ============================================


def login_required(f):
    """Decorator to require login for protected routes"""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Skip if no password is set (allows open access during dev)
        if not app.config.get("SITE_PASSWORD"):
            return f(*args, **kwargs)
        # Check if user is logged in
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated_function


@app.before_request
def require_login_for_api():
    """
    Refuse API requests from visitors who have not logged in.

    login_required guards the pages, but the pages only load the data; the data
    itself comes from /api/*. Without this check anyone could call the API
    directly to read, edit or delete words, or spend the Gemini quota, without
    ever seeing the login page.

    Returns JSON rather than a redirect, because the callers are fetch() calls
    that expect JSON back. The browser sends the session cookie with every
    same-origin fetch, so a logged-in page is unaffected.
    """
    if not request.path.startswith("/api/"):
        return None
    # Same rule as login_required: no password configured means open access
    if not app.config.get("SITE_PASSWORD") or session.get("logged_in"):
        return None
    return jsonify(
        {
            "success": False,
            "error": "Not logged in. Please reload the page and log in again.",
        }
    ), 401


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("6 per minute", error_message="Too many login attempts. Please wait a minute before trying again.")
def login():
    """Login page - checks password against SITE_PASSWORD env var"""
    # If no password set, redirect to main app
    if not app.config.get("SITE_PASSWORD"):
        return redirect(url_for("index"))

    # If already logged in, redirect to main app
    if session.get("logged_in"):
        return redirect(url_for("index"))

    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        if password == app.config["SITE_PASSWORD"]:
            session["logged_in"] = True
            return redirect(url_for("index"))
        else:
            error = "Incorrect password. Please try again."

    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    """Logout - clear session and redirect to login"""
    session.pop("logged_in", None)
    return redirect(url_for("login"))


# Initialize MySQL connection pool for better performance
db_pool = None
# Connections opened so far, up to DB_POOL_SIZE. Guarded by _db_pool_lock.
_db_pool_opened = 0
_db_pool_lock = threading.Lock()


def init_db_pool():
    """
    Initialize MySQL connection pool
    Connection pooling improves performance for concurrent requests

    Opens one connection, so the first page does not wait for all of them;
    get_db_connection() opens the others when they are needed.
    """
    global db_pool, _db_pool_opened
    try:
        # Without connection settings the constructor opens no connections
        pool = pooling.MySQLConnectionPool(
            pool_name="bkdict_pool",
            pool_size=app.config["DB_POOL_SIZE"],
            pool_reset_session=True,
        )
        pool.set_config(
            host=app.config["DB_HOST"],
            port=app.config["DB_PORT"],
            user=app.config["DB_USER"],
            password=app.config["DB_PASSWORD"],
            database=app.config["DB_NAME"],
            charset="utf8mb4",
            collation="utf8mb4_unicode_ci",
        )
        pool.add_connection()
        db_pool, _db_pool_opened = pool, 1
        print("[OK] Database connection pool initialized successfully")
    except mysql.connector.Error as err:
        print(f"[ERROR] Error initializing database pool: {err}")
        raise


def get_db_connection():
    """
    Get a database connection from the pool, opening another one when all the
    open ones are in use and the pool is not yet at DB_POOL_SIZE

    Returns:
        MySQL connection object

    Raises:
        Exception if connection pool is not initialized
        PoolError if all DB_POOL_SIZE connections are in use
    """
    global _db_pool_opened
    with _db_pool_lock:  # requests that arrive together must share one pool
        if db_pool is None:
            init_db_pool()
            # Schema is now managed by init_aiven_db.py and migrations
            # We no longer need to check this on every startup
    while True:
        try:
            return db_pool.get_connection()
        except mysql.connector.errors.PoolError:
            with _db_pool_lock:
                if _db_pool_opened >= app.config["DB_POOL_SIZE"]:
                    raise
                _db_pool_opened += 1
            try:
                db_pool.add_connection()
            except Exception:
                with _db_pool_lock:
                    _db_pool_opened -= 1
                raise
            # Loop: another request may take the new connection first


def ensure_word_history_table():
    """
    Ensure word_history table exists, create if it doesn't
    Also populates initial history from existing words
    """
    connection = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Create word_history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS word_history (
                id INT AUTO_INCREMENT PRIMARY KEY,
                word_id INT NOT NULL COMMENT 'Reference to words.id',
                word VARCHAR(255) NOT NULL COMMENT 'The word text at this point in time',
                translation TEXT NOT NULL COMMENT 'Translation at this point in time',
                example_sentence TEXT DEFAULT NULL COMMENT 'Example sentence at this point in time',
                category VARCHAR(100) NOT NULL COMMENT 'Category at this point in time',
                modified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'When this version was created',
                modification_type ENUM('created', 'updated', 'moved') NOT NULL DEFAULT 'updated' COMMENT 'Type of modification',

                INDEX idx_word_id (word_id),
                INDEX idx_modified_at (modified_at),
                INDEX idx_word_id_modified (word_id, modified_at DESC)
            ) ENGINE=InnoDB
            DEFAULT CHARSET=utf8mb4
            COLLATE=utf8mb4_unicode_ci
            COMMENT='Word modification history tracking'
        """)

        # Populate initial history from existing words (only if table was just created)
        cursor.execute("SELECT COUNT(*) FROM word_history")
        count = cursor.fetchone()[0]

        if count == 0:
            cursor.execute("""
                INSERT INTO word_history (word_id, word, translation, example_sentence, category, modified_at, modification_type)
                SELECT
                    id,
                    word,
                    translation,
                    example_sentence,
                    category,
                    created_at,
                    'created'
                FROM words
            """)
            connection.commit()
            print("[OK] Word history table initialized with existing words")

        cursor.close()
    except mysql.connector.Error as err:
        print(f"[ERROR] Error ensuring word_history table: {err}")
    finally:
        if connection:
            connection.close()


def ensure_image_file_column():
    """
    Ensure image_file column exists in words table
    """
    connection = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Check if column exists
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s
            AND TABLE_NAME = 'words'
            AND COLUMN_NAME = 'image_file'
        """,
            (app.config["DB_NAME"],),
        )

        if cursor.fetchone()[0] == 0:
            print("Adding image_file column to words table...")
            cursor.execute(
                "ALTER TABLE words ADD COLUMN image_file VARCHAR(255) DEFAULT NULL"
            )
            connection.commit()
            print(f"[OK] Image file column check completed")

        cursor.close()
    except mysql.connector.Error as err:
        print(f"[ERROR] Error ensuring image_file column: {err}")
    finally:
        if connection:
            connection.close()


def ensure_image_file_2_column():
    """
    Ensure image_file_2 column exists in words table
    """
    connection = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Check if column exists
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s
            AND TABLE_NAME = 'words'
            AND COLUMN_NAME = 'image_file_2'
        """,
            (app.config["DB_NAME"],),
        )

        if cursor.fetchone()[0] == 0:
            print("Adding image_file_2 column to words table...")
            cursor.execute(
                "ALTER TABLE words ADD COLUMN image_file_2 VARCHAR(255) DEFAULT NULL"
            )
            connection.commit()
            print(f"[OK] Second image file column check completed")

        cursor.close()
    except mysql.connector.Error as err:
        print(f"[ERROR] Error ensuring image_file_2 column: {err}")
    finally:
        if connection:
            connection.close()


def ensure_word_images_table():
    """
    Ensure the word_images table exists.

    Image bytes live here, not on disk and not in git: Vercel's filesystem is
    read-only, the image folder is gitignored, and the repo is public. words
    keeps only the filename in image_file / image_file_2; this table maps that
    filename to the bytes. Images are served through a login-protected route.
    """
    connection = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(CREATE_WORD_IMAGES_TABLE_SQL)
        connection.commit()
        cursor.close()
    except mysql.connector.Error as err:
        print(f"[ERROR] Error ensuring word_images table: {err}")
    finally:
        if connection:
            connection.close()


def ensure_app_settings_table():
    """Ensure the app_settings table (key/value, see utils/settings.py) exists"""
    connection = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        cursor.execute(CREATE_APP_SETTINGS_TABLE_SQL)
        connection.commit()
        cursor.close()
    except mysql.connector.Error as err:
        print(f"[ERROR] Error ensuring app_settings table: {err}")
    finally:
        if connection:
            connection.close()


# ============================================
# Settings
# ============================================
# Values are stored as strings in app_settings and read through
# utils.settings.parse_settings, so a missing table, a missing row or a bad
# value all fall back to DEFAULT_SETTINGS (the behaviour before settings existed).


def load_settings(cursor):
    """All settings as typed values, defaults filling any gap"""
    try:
        cursor.execute("SELECT setting_key, setting_value FROM app_settings")
        rows = cursor.fetchall()
    except Exception:
        return dict(DEFAULT_SETTINGS)  # table not created yet
    stored = {}
    for row in rows or []:
        try:
            stored[row["setting_key"]] = row["setting_value"]
        except (TypeError, KeyError):
            continue
    return parse_settings(stored)


def get_setting(key, default=None):
    """One setting, on its own connection. Any failure returns the default."""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        return load_settings(cursor).get(key, default)
    except Exception:
        return default
    finally:
        if conn:
            conn.close()


def set_setting(key, value, cursor=None):
    """
    Store one setting. With no cursor it opens its own connection and commits.
    The table is created on demand so the first save works on a database that
    has not been migrated yet.
    """
    own = cursor is None
    conn = None
    try:
        if own:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(CREATE_APP_SETTINGS_TABLE_SQL)
        cursor.execute(
            """
            INSERT INTO app_settings (setting_key, setting_value)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value)
            """,
            (key, serialize_setting(key, value)),
        )
        if own:
            conn.commit()
    finally:
        if own and conn:
            conn.close()


_TZ_CACHE_SECONDS = 60
_tz_cache = {"tz": None, "expires": 0.0, "explicit": False}


def reset_tz_cache():
    _tz_cache["tz"] = None
    _tz_cache["expires"] = 0.0
    _tz_cache["explicit"] = False


def app_tz():
    """
    The timezone that decides what "today" is for the daily counter, debt and
    history. Default is the fixed UTC+10 the app always used. Cached briefly so
    the many callers do not each read the database.
    """
    now = time.monotonic()
    if _tz_cache["tz"] is not None and now < _tz_cache["expires"]:
        return _tz_cache["tz"]
    name = get_setting("timezone", "")
    tz = resolve_timezone(name)
    _tz_cache["tz"] = tz
    _tz_cache["explicit"] = bool(name)
    _tz_cache["expires"] = now + _TZ_CACHE_SECONDS
    return tz


def review_today():
    """
    The date the once-a-day review cap (last_sample_review_date) works in.

    With no timezone chosen this is the server's own date, exactly as before
    settings existed. Once a timezone is chosen it is that zone's date, so the
    cap rolls over at the same midnight as the daily counter and debt.
    """
    tz = app_tz()  # also refreshes the explicit flag
    if _tz_cache["explicit"]:
        return datetime.now(tz).date()
    return date.today()


def tz_interval_sql():
    """
    SQL interval that shifts a UTC timestamp into the app timezone, for
    DATE_ADD(NOW(), <this>). The default zone gives exactly "INTERVAL 10 HOUR",
    the text these queries always had. The value is an integer computed here,
    never user input, so it is safe to put in the statement.
    """
    offset = datetime.now(app_tz()).utcoffset() or timedelta(0)
    seconds = int(offset.total_seconds())
    if seconds % 3600 == 0:
        return f"INTERVAL {seconds // 3600} HOUR"
    return f"INTERVAL {seconds} SECOND"


# A word holds at most two images. This cap is deliberate: it keeps the data
# model to two columns rather than a one-to-many table.
VALID_IMAGE_SLOTS = (1, 2)

IMAGE_MIME_BY_EXTENSION = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def guess_image_mime(filename):
    """
    MIME type for a stored image, from its filename extension.

    Falls back to JPEG, which is what every upload is converted to.
    """
    ext = os.path.splitext(filename or "")[1].lower()
    return IMAGE_MIME_BY_EXTENSION.get(ext, "image/jpeg")


def delete_unreferenced_image_blobs(cursor, filenames):
    """
    Delete stored image bytes that no word points at any more.

    Called inside the same transaction that changed words.image_file /
    image_file_2, after the UPDATE, so a rollback restores both together. A
    candidate still referenced by any row (images are shared by every row of a
    word) is kept.

    Args:
        cursor: open cursor on the connection holding the transaction
        filenames: iterable of candidate filenames; None and '' are ignored
    """
    candidates = sorted({f for f in filenames if f})
    if not candidates:
        return

    marks = ",".join(["%s"] * len(candidates))
    cursor.execute(
        f"DELETE FROM word_images WHERE filename IN ({marks}) "
        "AND filename NOT IN ("
        "SELECT image_file FROM words WHERE image_file IS NOT NULL "
        "UNION SELECT image_file_2 FROM words WHERE image_file_2 IS NOT NULL)",
        candidates,
    )


def collect_word_image_files(cursor, where_sql, params):
    """
    Image filenames held by the words rows matching a condition.

    Call it before deleting those rows, then hand the result to
    cleanup_orphaned_images() once they are gone.

    Args:
        cursor: open cursor with dictionary=True
        where_sql: condition on the words table, written by the caller (never
            taken from a request), with %s placeholders
        params: values for the placeholders

    Returns:
        A list of filenames; may hold None and repeats, which the cleanup ignores
    """
    cursor.execute(
        f"SELECT image_file, image_file_2 FROM words WHERE {where_sql}", params
    )
    return [
        f for row in cursor.fetchall() for f in (row["image_file"], row["image_file_2"])
    ]


def cleanup_orphaned_images(cursor, filenames):
    """
    Remove stored image bytes left without a word after rows were deleted.

    Runs inside the caller's transaction, after the rows are gone and before
    the commit. Best effort: failing to tidy up must not stop the word or
    category from being deleted, so a database error here is reported and the
    caller carries on. An image still used by another row is always kept.
    """
    try:
        delete_unreferenced_image_blobs(cursor, filenames)
    except mysql.connector.Error as err:
        report_api_error(err)


def parse_image_slot(raw):
    """
    Interpret the 'slot' field of an image upload request.

    Absent or empty means slot 1, which keeps every caller written before the
    second slot existed working without modification.

    Returns:
        1 or 2, or None when the value is not a valid slot (caller returns 400)
    """
    if raw is None or raw == "":
        return 1

    try:
        slot = int(raw)
    except (TypeError, ValueError):
        return None

    return slot if slot in VALID_IMAGE_SLOTS else None


def build_image_removal_sql(slot):
    """
    SQL that empties one image slot and restores the compaction invariant.

    Slot 1 is always filled before slot 2, so removing slot 1 must pull slot 2
    down into it rather than leaving a hole. Both statements are correct row by
    row, which matters because rows sharing a word may still hold different
    images: uploads only began writing every row alongside the multi-category
    work, so rows that diverged before then converge on the next upload.

    Args:
        slot: 1 or 2, already validated by the caller

    Returns:
        A SQL string with one %s placeholder, for the word text
    """
    if slot == 1:
        return (
            "UPDATE words SET image_file = image_file_2, image_file_2 = NULL "
            "WHERE word = %s"
        )

    return "UPDATE words SET image_file_2 = NULL WHERE word = %s"


# Columns that must not travel with a word copied into a second category.
# Everything else is copied, so a column added by a future migration comes
# along without anyone remembering to update a list here.
CATEGORY_COPY_EXCLUDED_COLUMNS = frozenset(
    {"id", "category", "created_at", "updated_at"}
)


def build_category_copy_sql(columns):
    """
    SQL that copies one word's row into another category.

    words holds one row per word-and-category pair, so filing a word under a
    second category means duplicating its row with a different category. The
    copy keeps the word's content and its review progress; only the four
    columns above are left behind, because they describe the row rather than
    the word.

    The column list comes from the database catalog rather than being written
    out here: words has grown by self-migration (image_file, image_file_2, ipa
    and the SRS columns), and a hardcoded list would silently stop copying
    whatever is added next.

    INSERT ... SELECT is one statement, so a copy cannot be left half-made.

    Args:
        columns: every column name on the words table, from the catalog

    Returns:
        A SQL string with two %s placeholders: the new category, then the id of
        the row being copied

    Raises:
        ValueError: if nothing is left to copy, which would mean inserting a
            row with no word and no translation
    """
    copied = [c for c in columns if c.lower() not in CATEGORY_COPY_EXCLUDED_COLUMNS]

    if not copied:
        raise ValueError(
            "No columns to copy - the words table catalog was read as empty "
            f"or unrecognisable: {list(columns)!r}"
        )

    # Names come from the catalog, never from a request, so interpolating them
    # is safe. They are quoted regardless.
    quoted = [f"`{name}`" for name in copied]
    insert_list = ", ".join(["`category`"] + quoted)
    select_list = ", ".join(["%s"] + quoted)

    return (
        f"INSERT INTO words ({insert_list}) "
        f"SELECT {select_list} FROM words WHERE id = %s"
    )


# Editing one of these counts as reviewing the word: reading a word closely
# enough to correct what it means or how it is used is the review. Renaming the
# word or fixing its IPA is bookkeeping, so neither counts.
REVIEW_WORTHY_FIELDS = ("translation", "example_sentence")


def edit_counts_as_review(data, current_values, last_review_date, today):
    """
    Whether an edit should bump review_count and last_reviewed.

    A field has to actually change, so re-saving a word untouched is not a
    review. The daily cap then stops a run of small corrections to one word
    from inflating its count: the first qualifying edit of the day counts and
    the rest are free.

    Args:
        data: The submitted JSON body
        current_values: The word's stored values, keyed as data is
        last_review_date: The word's last_sample_review_date, or None
        today: Today's date, in the timezone the cap is written with

    Returns:
        True if the edit should count as a review of the word
    """
    if last_review_date == today:
        return False

    return any(
        field in data
        and (data[field] or "").strip() != (current_values.get(field) or "").strip()
        for field in REVIEW_WORTHY_FIELDS
    )


def move_counts_as_review(last_review_date, today):
    """
    Whether moving a word to another category should bump review_count.

    Filing a word under the right category means reading it, so a move is a
    review. It follows the same daily cap as edits: the first review of the
    day counts and the rest are free, whichever kind of review it was.

    Args:
        last_review_date: The word's last_sample_review_date, or None
        today: Today's date, in the timezone the cap is written with

    Returns:
        True if the move should count as a review of the word
    """
    return last_review_date != today


# What a surviving row takes from the duplicate it absorbs when a move lands on
# a category the word is already filed under. Content and assets are filled in
# only where the surviving row has nothing, so the entry on screen stays the one
# the user sees; review progress takes whichever row got further, because a
# review done under either category was still a review.
MERGE_FILL_COLUMNS = (
    "translation",
    "example_sentence",
    "ipa",
    "image_file",
    "image_file_2",
)
MERGE_FURTHEST_COLUMNS = (
    "review_count",
    "last_reviewed",
    "last_sample_review_date",
    "last_daily_activity_date",
)


def build_merge_values(kept, absorbed):
    """
    The columns the kept row has to change to absorb its duplicate.

    Returns only what actually differs, so a duplicate with nothing to
    contribute produces no UPDATE at all.

    Args:
        kept: The row that survives the merge, as a dict of column to value
        absorbed: The duplicate row being folded into it, keyed the same way

    Returns:
        A dict of column name to new value, empty if there is nothing to carry
    """
    values = {}

    for column in MERGE_FILL_COLUMNS:
        theirs = absorbed.get(column)
        if _is_blank(kept.get(column)) and not _is_blank(theirs):
            values[column] = theirs

    for column in MERGE_FURTHEST_COLUMNS:
        theirs = absorbed.get(column)
        ours = kept.get(column)
        if theirs is not None and (ours is None or theirs > ours):
            values[column] = theirs

    return values


def _is_blank(value):
    """Missing means NULL or, for text the importer left empty, an empty string"""
    return value is None or (isinstance(value, str) and not value.strip())


def fetch_words_columns(cursor):
    """
    Read the words table's column names from the database catalog.

    Args:
        cursor: MySQL cursor with dictionary=True

    Returns:
        A list of column names in table order
    """
    cursor.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'words'
        ORDER BY ORDINAL_POSITION
    """
    )

    return [row["COLUMN_NAME"] for row in cursor.fetchall()]


def ensure_ipa_column():
    """
    Ensure ipa column exists in words table
    """
    connection = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        # Check if column exists
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s
            AND TABLE_NAME = 'words'
            AND COLUMN_NAME = 'ipa'
        """,
            (app.config["DB_NAME"],),
        )

        if cursor.fetchone()[0] == 0:
            print("Adding ipa column to words table...")
            cursor.execute(
                "ALTER TABLE words ADD COLUMN ipa VARCHAR(255) DEFAULT NULL"
            )
            connection.commit()
            print(f"[OK] IPA column check completed")

        cursor.close()
    except mysql.connector.Error as err:
        print(f"[ERROR] Error ensuring ipa column: {err}")
    finally:
        if connection:
            connection.close()


def ensure_srs_columns():
    """
    Ensure SRS (Spaced Repetition System) columns exist in words table
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if columns exist
        cursor.execute("SHOW COLUMNS FROM words LIKE 'next_review_date'")
        if not cursor.fetchone():
            print("  + Adding next_review_date column...")
            cursor.execute(
                "ALTER TABLE words ADD COLUMN next_review_date DATETIME DEFAULT NULL"
            )

        cursor.execute("SHOW COLUMNS FROM words LIKE 'srs_interval'")
        if not cursor.fetchone():
            print("  + Adding srs_interval column...")
            cursor.execute("ALTER TABLE words ADD COLUMN srs_interval INT DEFAULT 0")

        cursor.execute("SHOW COLUMNS FROM words LIKE 'srs_repetitions'")
        if not cursor.fetchone():
            print("  + Adding srs_repetitions column...")
            cursor.execute("ALTER TABLE words ADD COLUMN srs_repetitions INT DEFAULT 0")

        cursor.execute("SHOW COLUMNS FROM words LIKE 'srs_ease_factor'")
        if not cursor.fetchone():
            print("  + Adding srs_ease_factor column...")
            cursor.execute(
                "ALTER TABLE words ADD COLUMN srs_ease_factor FLOAT DEFAULT 2.5"
            )

        conn.commit()
        print("[OK] SRS columns check completed")

    except Exception as e:
        print(f"[ERROR] Error checking SRS columns: {e}")
    finally:
        if conn:
            conn.close()


def ensure_quiz_schedule_schema():
    """
    Ensure the forgetting-curve schedule's column and table exist:
    words.last_quizzed (local date of the last quiz answer) and quiz_answers
    (one row per answer, for undo and for tuning the gaps later).
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SHOW COLUMNS FROM words LIKE 'last_quizzed'")
        if not cursor.fetchone():
            print("  + Adding last_quizzed column...")
            cursor.execute("ALTER TABLE words ADD COLUMN last_quizzed DATE DEFAULT NULL")
        cursor.execute(CREATE_QUIZ_ANSWERS_TABLE_SQL)
        conn.commit()
        cursor.close()
    except mysql.connector.Error as err:
        print(f"[ERROR] Error ensuring quiz schedule schema: {err}")
    finally:
        if conn:
            conn.close()


def create_history_record(
    cursor,
    word_id,
    word_text,
    translation,
    example_sentence,
    category,
    modification_type="updated",
):
    """
    Create a history record for a word modification

    Args:
        cursor: MySQL cursor object
        word_id: ID of the word being modified
        word_text: Current word text
        translation: Current translation
        example_sentence: Current example sentence
        category: Current category
        modification_type: Type of modification ('created', 'updated', 'moved')
    """
    cursor.execute(
        """
        INSERT INTO word_history (word_id, word, translation, example_sentence, category, modification_type)
        VALUES (%s, %s, %s, %s, %s, %s)
    """,
        (
            word_id,
            word_text,
            translation,
            example_sentence,
            category,
            modification_type,
        ),
    )


def allowed_file(filename):
    """
    Check if uploaded file has allowed extension

    Args:
        filename: Name of the uploaded file

    Returns:
        Boolean indicating if file type is allowed
    """
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]
    )


def increment_daily_counter(cursor, word_id=None):
    """
    Increment the daily study counter in daily_study_log.
    Uses AEST timezone (UTC+10) for consistent date handling.

    If word_id is provided, checks if this word was already counted today
    to ensure only 1 increment per word per day.

    Args:
        cursor: MySQL cursor object
        word_id: Optional word ID for deduplication (None = always increment)

    Returns:
        Boolean indicating if increment was applied
    """
    # "Today" in the configured timezone (default fixed UTC+10)
    today_aest = datetime.now(app_tz()).strftime("%Y-%m-%d")

    # If word_id provided, try to check if already counted today
    # Wrapped in try-except in case daily_word_reviews table doesn't exist yet
    if word_id is not None:
        try:
            cursor.execute(
                """
                SELECT 1 FROM daily_word_reviews 
                WHERE word_id = %s AND review_date = %s
            """,
                (word_id, today_aest),
            )

            results = cursor.fetchall()

            if results:
                # Already counted today
                return False

            # Mark this word as reviewed today
            cursor.execute(
                """
                INSERT INTO daily_word_reviews (word_id, review_date)
                VALUES (%s, %s)
                ON DUPLICATE KEY UPDATE review_date = review_date
            """,
                (word_id, today_aest),
            )
        except Exception:
            # Table doesn't exist yet - skip deduplication, just increment
            pass

    # Increment the daily counter
    cursor.execute(
        """
        INSERT INTO daily_study_log (date, review_count)
        VALUES (%s, 1)
        ON DUPLICATE KEY UPDATE review_count = review_count + 1
    """,
        (today_aest,),
    )

    return True


# ============================================
# Web Routes
# ============================================


@app.context_processor
def inject_theme_versions():
    """
    Content hashes of the GUI theme stylesheets, keyed by theme name.

    app.js builds theme URLs itself, so it cannot use url_for; the page hands
    it these to append as ?v=, which makes theme files cacheable like the rest.
    """
    themes_dir = os.path.join(app.static_folder, "css", "themes")
    versions = {}
    try:
        for entry in sorted(os.listdir(themes_dir)):
            if entry.startswith("theme-") and entry.endswith(".css"):
                version = static_file_version(f"css/themes/{entry}")
                if version:
                    versions[entry[len("theme-"):-len(".css")]] = version
    except OSError:
        pass
    return dict(theme_versions=versions)


@app.context_processor
def inject_env_info():
    """
    Inject environment information into all templates.
    Priority: ENV_TYPE (explicit) > Vercel detection > platform detection
    """
    # Explicit ENV_TYPE takes highest priority (set in Docker or Vercel dashboard)
    env_type = os.environ.get("ENV_TYPE")

    if env_type:
        return dict(env_type=env_type)

    # Check for Vercel-specific environment variables
    if (
        os.environ.get("VERCEL")
        or os.environ.get("VERCEL_ENV")
        or os.environ.get("VERCEL_URL")
    ):
        return dict(env_type="Vercel")

    # Platform-based detection
    system = platform.system()
    if system == "Windows":
        return dict(env_type="Windows")
    elif system == "Linux":
        # Linux without explicit ENV_TYPE = Cloud deployment (Vercel, Railway, etc.)
        return dict(env_type="Cloud")
    else:
        return dict(env_type=system)


@app.route("/")
@login_required
def index():
    """
    Serve the main vocabulary web application page

    Returns:
        Rendered HTML template
    """
    return render_template("index.html")


@app.route("/quiz")
@login_required
def quiz():
    """
    Serve the quiz page

    Returns:
        Rendered HTML template
    """
    return render_template("quiz.html", scheduled_categories=SCHEDULED_CATEGORIES)


@app.route("/settings")
@login_required
def settings_page():
    """
    Serve the settings page (daily target, debt rules, timezone, review history)

    Returns:
        Rendered HTML template
    """
    return render_template("settings.html")


@app.route("/favicon.ico")
def favicon():
    """
    Serve favicon

    Returns:
        Favicon file or 404
    """
    return send_from_directory(
        os.path.join(app.root_path, "static"),
        "favicon.ico",
        mimetype="image/vnd.microsoft.icon",
    )


# ============================================
# API Endpoints
# ============================================


# Words from a deleted category land here. It is created on first use and can
# never be deleted itself.
UNGROUPED_CATEGORY = "未分组单词"


def ensure_category_row(cursor, name):
    """
    Make sure a category exists in the categories table.

    The categories table is the source of truth for which categories exist, so
    a category survives its last word being deleted. Call this wherever a word
    is filed under a category name, before the caller commits.
    """
    cursor.execute(
        "INSERT IGNORE INTO categories (name, word_count) VALUES (%s, 0)",
        (name,),
    )


@app.route("/api/categories/<path:name>", methods=["DELETE"])
def delete_category(name):
    """
    Delete a category and move every word filed under it into 未分组单词.

    Categories are only removed here, never as a side effect of deleting their
    last word. A word that is already in 未分组单词 is not moved a second time:
    its copy in the deleted category is dropped and the one in 未分组单词 is kept.

    Returns:
        JSON response with success status and a message saying how many words moved
    """
    name = (name or "").strip()
    if not name:
        return jsonify({"success": False, "error": "Category is required"}), 400

    if name == UNGROUPED_CATEGORY:
        return jsonify(
            {"success": False, "error": f'"{UNGROUPED_CATEGORY}" cannot be deleted'}
        ), 400

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT name FROM categories WHERE name = %s", (name,))
        exists = cursor.fetchone() is not None
        cursor.fetchall()

        if not exists:
            cursor.execute("SELECT 1 FROM words WHERE category = %s LIMIT 1", (name,))
            exists = cursor.fetchone() is not None
            cursor.fetchall()

        if not exists:
            return jsonify({"success": False, "error": "Category not found"}), 404

        ensure_category_row(cursor, UNGROUPED_CATEGORY)

        # Images held by this category's rows, read before any row is dropped
        category_images = collect_word_image_files(
            cursor,
            "category = %s AND (image_file IS NOT NULL OR image_file_2 IS NOT NULL)",
            (name,),
        )

        # Drop copies whose word is already in 未分组单词. The inner query is
        # wrapped in a derived table because MySQL forbids reading the table
        # being deleted from in a subquery.
        cursor.execute(
            """
            DELETE FROM words
            WHERE category = %s
              AND word IN (
                  SELECT word FROM (
                      SELECT word FROM words WHERE category = %s
                  ) AS target
              )
            """,
            (name, UNGROUPED_CATEGORY),
        )
        duplicates_dropped = cursor.rowcount

        cursor.execute(
            "UPDATE words SET category = %s WHERE category = %s",
            (UNGROUPED_CATEGORY, name),
        )
        words_moved = cursor.rowcount

        cursor.execute("DELETE FROM categories WHERE name = %s", (name,))
        # A dropped copy may have held an image its surviving twin does not
        cleanup_orphaned_images(cursor, category_images)
        conn.commit()

        # Refresh counts. Non-critical: the list reads the categories table, so
        # the deletion already stands even if this fails.
        try:
            cursor.callproc("update_category_counts")
            for result in cursor.stored_results():
                result.fetchall()
            conn.commit()
        except Exception:
            pass

        message = f'Category "{name}" deleted'
        if words_moved:
            message += f', {words_moved} word{"s" if words_moved != 1 else ""} moved to "{UNGROUPED_CATEGORY}"'
        if duplicates_dropped:
            message += f' ({duplicates_dropped} already there)'

        return jsonify(
            {
                "success": True,
                "message": message,
                "words_moved": words_moved,
                "duplicates_dropped": duplicates_dropped,
            }
        )

    except Exception as e:
        report_api_error(e)
        if conn:
            conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/categories", methods=["GET"])
def get_categories():
    """
    Get list of all categories with word counts

    Empty categories are included with a word_count of 0. The categories table
    decides which categories exist; the view supplies counts for those that
    have words.

    Returns:
        JSON response:
        {
            "success": true,
            "categories": [
                {"name": "文化", "word_count": 120},
                {"name": "AI", "word_count": 85},
                ...
            ]
        }
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Every category row, with live counts from the view (0 when empty).
        # The second half covers any category that has words but no row yet.
        cursor.execute("""
            SELECT c.name AS name, COALESCE(s.word_count, 0) AS word_count, s.last_updated
            FROM categories c
            LEFT JOIN category_stats s ON s.category = c.name
            UNION
            SELECT s.category AS name, s.word_count, s.last_updated
            FROM category_stats s
            WHERE s.category NOT IN (SELECT name FROM categories)
            ORDER BY name
        """)

        categories = cursor.fetchall()

        response = jsonify({"success": True, "categories": categories})
        # The welcome page's last start-up request, so nothing is waiting now
        response.call_on_close(preload_openai)
        return response

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/word-image/<filename>", methods=["GET"])
def serve_word_image(filename):
    """
    Serve one stored word image.

    Lives under /api/ on purpose: require_login_for_api() answers 401 to anyone
    who has not logged in, so the images are never public. Marked `private` so
    shared caches (Vercel's CDN) never keep a copy; the browser may, for a year,
    because a filename is never reused for different bytes.
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT mime_type, data FROM word_images WHERE filename = %s", (filename,)
        )
        row = cursor.fetchone()
        if not row:
            return jsonify({"success": False, "error": "Image not found"}), 404

        mime_type, data = row
        response = Response(bytes(data), mimetype=mime_type or guess_image_mime(filename))
        response.headers["Cache-Control"] = "private, max-age=31536000, immutable"
        response.add_etag()
        return response.make_conditional(request)
    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/images", methods=["GET"])
def get_available_images():
    """
    Get list of available images in static/images/word_images

    Returns:
        JSON response with list of image filenames
    """
    try:
        images_dir = os.path.join(app.root_path, "static", "images", "word_images")

        # Try to create directory if it doesn't exist (fails on Vercel, which is fine)
        if not os.path.exists(images_dir):
            try:
                os.makedirs(images_dir)
            except Exception:
                pass  # Vercel is read-only, we just won't have the directory

        images = []
        for filename in os.listdir(images_dir):
            if allowed_file(filename):
                images.append(filename)

        return jsonify({"success": True, "images": sorted(images)})
    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/words-query", methods=["GET"])
def get_word_by_category(category=None):
    """
    Get a specific word from a category by index position

    Query Parameters:
        category: Category name ("All" for every category)
        index: Position of word in category (0-based, default=0)
        sort_by: Sorting method - 'updated_at' (latest edits) or 'review_count' (most reviewed)
                 Default: 'updated_at'

    Returns:
        JSON response:
        {
            "success": true,
            "word": {
                "id": 123,
                "word": "example",
                "translation": "例子",
                "category": "文化",
                "sample_sentence": "This is an example.",
                "total_in_category": 120,
                "current_index": 0,
                "created_at": "2024-01-01 12:00:00",
                "updated_at": "2024-01-15 14:30:00"
            }
        }
    """
    conn = None
    try:
        # Get category from path param or query param (for Vercel compatibility)
        if category is None:
            category = request.args.get("category")
        if not category:
            return jsonify({"success": False, "error": "Category is required"}), 400

        # Get parameters from query string
        index = int(request.args.get("index", 0))
        sort_by = request.args.get("sort_by", "updated_at")  # Default to latest edits

        # Validate sort_by parameter
        if sort_by not in ["updated_at", "review_count", "updated_at_asc"]:
            sort_by = "updated_at"

        # Determine ORDER BY clause based on sort_by
        if sort_by == "updated_at":
            order_clause = "ORDER BY updated_at DESC, id DESC"
        elif sort_by == "updated_at_asc":
            order_clause = "ORDER BY updated_at ASC, id ASC"
        else:  # review_count
            order_clause = "ORDER BY review_count DESC, updated_at DESC, id DESC"

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Get total count
        if category == "All":
            cursor.execute("SELECT COUNT(*) as total FROM words")
        else:
            cursor.execute(
                """
                SELECT COUNT(*) as total
                FROM words
                WHERE category = %s
            """,
                (category,),
            )

        count_result = cursor.fetchone()
        total_count = count_result["total"] if count_result else 0

        if total_count == 0:
            return jsonify({"success": False, "error": "No words found"}), 404

        # Ensure index is within bounds
        if index < 0:
            index = 0
        elif index >= total_count:
            index = total_count - 1

        # Get the word at the specified index
        if category == "All":
            query = f"""
                SELECT id, word, translation, category, example_sentence, image_file, image_file_2, ipa,
                       review_count, last_reviewed, created_at, updated_at
                FROM words
                {order_clause}
                LIMIT 1 OFFSET %s
            """
            cursor.execute(query, (index,))
        else:
            query = f"""
                SELECT id, word, translation, category, example_sentence, image_file, image_file_2, ipa,
                       review_count, last_reviewed, created_at, updated_at
                FROM words
                WHERE category = %s
                {order_clause}
                LIMIT 1 OFFSET %s
            """
            cursor.execute(query, (category, index))

        word = cursor.fetchone()

        if word:
            word["total_in_category"] = total_count
            word["current_index"] = index

            # Every category this word is filed under, for the pill row on the
            # card. Carried with the word rather than fetched separately, so
            # holding down an arrow key does not fire a request per word.
            # words(word) is indexed, and DISTINCT is defensive - the
            # unique_word_category constraint already rules out repeats.
            cursor.execute(
                """
                SELECT DISTINCT category
                FROM words
                WHERE word = %s
                ORDER BY category
            """,
                (word["word"],),
            )
            word["categories"] = [row["category"] for row in cursor.fetchall()]

            return jsonify({"success": True, "word": word})
        else:
            return jsonify({"success": False, "error": "Word not found"}), 404

    except ValueError:
        return jsonify({"success": False, "error": "Invalid index parameter"}), 400
    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words", methods=["POST"])
def add_word():
    """
    Add a new word to the database

    Request Body (JSON):
        {
            "word": "example",
            "translation": "示例",
            "example_sentence": "This is an example.\nAnother example.",  // optional
            "category": "日常词汇"
        }

    Returns:
        JSON response with success status and new word ID
    """
    conn = None
    try:
        data = request.get_json()

        if not data:
            return jsonify({"success": False, "error": "No data provided"}), 400

        # Validate required fields
        word = data.get("word", "").strip()
        translation = data.get("translation", "").strip()
        category = data.get("category", "").strip()
        example_sentence = data.get("example_sentence", "").strip()

        if not word:
            return jsonify({"success": False, "error": "Word is required"}), 400

        if not translation:
            return jsonify({"success": False, "error": "Translation is required"}), 400

        if not category:
            return jsonify({"success": False, "error": "Category is required"}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Check if word already exists in the SAME category
        cursor.execute(
            """
            SELECT id, category FROM words
            WHERE word = %s AND category = %s
        """,
            (word, category),
        )

        existing_word = cursor.fetchone()
        
        # Consume any remaining results to avoid 'Unread result found' error
        cursor.fetchall()

        if existing_word:
            return jsonify(
                {
                    "success": False,
                    "error": f'Word "{word}" already exists in category "{existing_word["category"]}"',
                    "duplicate": True,
                    "existing_word_id": existing_word["id"],
                    "existing_category": existing_word["category"],
                }
            ), 409

        # Insert new word
        cursor.execute(
            """
            INSERT INTO words (word, translation, example_sentence, category, review_count, last_reviewed)
            VALUES (%s, %s, %s, %s, 2, NULL)
        """,
            (
                word,
                translation,
                example_sentence if example_sentence else None,
                category,
            ),
        )

        new_word_id = cursor.lastrowid
        ensure_category_row(cursor, category)

        # Create history record for new word
        create_history_record(
            cursor,
            new_word_id,
            word,
            translation,
            example_sentence if example_sentence else None,
            category,
            "created",
        )

        conn.commit()

        # Update category counts
        try:
            cursor.callproc("update_category_counts")

            # Consume any result sets from the stored procedure
            # to prevent 'Unread result found' when connection closes
            for result in cursor.stored_results():
                result.fetchall()

            # Increment daily review counter for the new word (AEST timezone)
            increment_daily_counter(cursor, new_word_id)

            conn.commit()
        except Exception:
            pass  # Non-critical

        return jsonify(
            {
                "success": True,
                "message": f'Word "{word}" added to category "{category}"',
                "word_id": new_word_id,
            }
        )

    except Exception as e:
        report_api_error(e)
        if conn:
            conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


# Opening/closing pairs that switch search to exact mode. Curly quotes are
# included because phone and Chinese keyboards type them instead of straight
# ones. Both ends must match, so an apostrophe in 'tis or don't is left alone.
EXACT_SEARCH_QUOTES = {'"': '"', "“": "”", "'": "'", "‘": "’"}


def parse_search_query(raw):
    """
    Split a search box entry into the term and whether it is an exact search.

    Args:
        raw: the text typed in the search box

    Returns:
        (term, exact) - term has surrounding whitespace and quotes removed
    """
    query = (raw or "").strip()
    if len(query) >= 2 and EXACT_SEARCH_QUOTES.get(query[0]) == query[-1]:
        return query[1:-1].strip(), True
    return query, False


def build_exact_search_pattern(term):
    """
    MySQL (ICU) regex matching term as a whole word.

    Only Latin letters and digits join a word, so hyphens and apostrophes are
    breaks ("techno-pop" matches "techno") and so are Chinese characters, which
    keeps quoted Chinese searches usable in translations that have no spaces.
    Case sensitivity comes from the 'c' match type at the call site.

    Args:
        term: the unquoted search term

    Returns:
        regex string, passed to the query as a parameter
    """
    word_char = r"[\p{Latin}\p{N}]"
    return rf"(?<!{word_char}){re.escape(term)}(?!{word_char})"


def build_exact_word_pattern(term):
    """
    MySQL (ICU) regex matching term as a whole entry in the word column.

    "beer nuts" and "nuts-and-bolts" are other words, so they don't match
    "nuts". A comma-separated alternative ("nuts, bolts") does, and notes in
    brackets ("nuts (slang)") are ignored. Case is ignored through the 'i'
    match type at the call site.

    Args:
        term: the unquoted search term

    Returns:
        regex string, passed to the query as a parameter
    """
    note = r"(?:[(（][^()（）]*[)）]\s*)*"
    return rf"(?:^|[,，])\s*{note}{re.escape(term)}\s*{note}(?:$|[,，])"


@app.route("/api/words/search", methods=["GET"])
def search_words():
    """
    Search for words containing a specific sequence

    Query Parameters:
        q: Search query string (required). Wrapped in quotes, it is an exact
           search: a word matches only as a whole entry, ignoring case
           ("nuts" skips "beer nuts"), and a translation matches the exact
           string as a whole word, case-sensitively.

    Returns:
        JSON response with matching words
    """
    conn = None
    try:
        query, exact = parse_search_query(request.args.get("q", ""))

        if not query:
            return jsonify({"success": False, "error": "Search query is required"}), 400

        if len(query) < 1:
            return jsonify(
                {
                    "success": False,
                    "error": "Search query must be at least 1 character",
                }
            ), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if exact:
            # Whole-entry match on the word ('i'), whole-word on the
            # translation ('c'); word matches first
            word_pattern = build_exact_word_pattern(query)
            pattern = build_exact_search_pattern(query)
            cursor.execute(
                """
                SELECT id, word, translation, category, review_count, example_sentence, ipa
                FROM words
                WHERE REGEXP_LIKE(word, %s, 'i')
                   OR REGEXP_LIKE(translation, %s, 'c')
                ORDER BY
                    CASE
                        WHEN REGEXP_LIKE(word, %s, 'i') THEN 1
                        ELSE 2
                    END,
                    word ASC
                LIMIT 100
            """,
                (word_pattern, pattern, word_pattern),
            )
        else:
            # Search for words containing the query in word OR translation
            # Prioritize matches in 'word' column over 'translation' column
            # Using COLLATE utf8mb4_unicode_ci ensures case-insensitive search on binary columns
            cursor.execute(
                """
                SELECT id, word, translation, category, review_count, example_sentence, ipa
                FROM words
                WHERE word COLLATE utf8mb4_unicode_ci LIKE %s
                   OR translation COLLATE utf8mb4_unicode_ci LIKE %s
                ORDER BY
                    CASE
                        WHEN word COLLATE utf8mb4_unicode_ci LIKE %s THEN 1
                        ELSE 2
                    END,
                    word ASC
                LIMIT 100
            """,
                (f"%{query}%", f"%{query}%", f"%{query}%"),
            )

        results = cursor.fetchall()

        return jsonify(
            {
                "success": True,
                "query": query,
                "exact": exact,
                "count": len(results),
                "results": results,
            }
        )

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>/history", methods=["GET"])
def get_word_history(word_id):
    """
    Get modification history for a word

    Args:
        word_id: ID of the word (from URL path)

    Returns:
        JSON response with history records sorted by date (latest first)
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Get history records grouped by date (one record per day, latest from each day)
        # Group by day in the app timezone (default fixed UTC+10)
        tz_interval = tz_interval_sql()
        cursor.execute(
            f"""
            SELECT
                id,
                word,
                translation,
                example_sentence,
                category,
                DATE(DATE_ADD(modified_at, {tz_interval})) as modified_date,
                modification_type
            FROM word_history
            WHERE word_id = %s
            AND id IN (
                SELECT MAX(id)
                FROM word_history
                WHERE word_id = %s
                GROUP BY DATE(DATE_ADD(modified_at, {tz_interval}))
            )
            ORDER BY modified_date DESC
        """,
            (word_id, word_id),
        )

        history_records = cursor.fetchall()

        # Convert date to string for JSON serialization
        for record in history_records:
            if record["modified_date"]:
                record["modified_date"] = record["modified_date"].strftime("%Y-%m-%d")

        return jsonify(
            {
                "success": True,
                "word_id": word_id,
                "count": len(history_records),
                "history": history_records,
            }
        )

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>", methods=["GET"])
def get_word_details(word_id):
    """
    Get details for a specific word by ID, including uniqueness check
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Get the word details
        cursor.execute(
            """
            SELECT id, word, translation, example_sentence, category, review_count, last_reviewed, image_file, image_file_2, created_at, updated_at, ipa
            FROM words
            WHERE id = %s
        """,
            (word_id,),
        )

        word = cursor.fetchone()

        if not word:
            return jsonify({"success": False, "error": "Word not found"}), 404

        # Check for other occurrences of the word string
        cursor.execute(
            """
            SELECT category
            FROM words
            WHERE word = %s AND id != %s
        """,
            (word["word"], word_id),
        )

        other_occurrences = cursor.fetchall()
        other_categories = [item["category"] for item in other_occurrences]

        return jsonify(
            {
                "success": True,
                "word": word,
                "other_categories": other_categories,
                "is_unique": len(other_categories) == 0,
            }
        )

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>", methods=["PUT"])
def update_word(word_id):
    """
    Update word, translation, or example_sentence for a word

    Args:
        word_id: ID of the word to update (from URL path)

    Request Body (JSON):
        {
            "word": "updated word",                // optional
            "translation": "updated translation",  // optional
            "word": "updated word",                // optional
            "translation": "updated translation",  // optional
            "sample_sentence": "updated sentence", // optional
        }

    Returns:
        JSON response:
        {
            "success": true,
            "message": "Word updated successfully"
        }
    """
    conn = None
    try:
        data = request.get_json()

        if not data:
            return jsonify({"success": False, "error": "No data provided"}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # First, get the current word text, translation, sample_sentence, and category
        cursor.execute(
            "SELECT word, translation, example_sentence, last_sample_review_date, category FROM words WHERE id = %s",
            (word_id,),
        )
        current_word_data = cursor.fetchone()

        if not current_word_data:
            return jsonify({"success": False, "error": "Word not found"}), 404

        current_word_text = current_word_data["word"]
        current_sample = current_word_data.get("example_sentence") or ""
        last_sample_date = current_word_data.get("last_sample_review_date")
        current_category = current_word_data["category"]

        # The review cap and its stored date use one day, in the app timezone
        review_day = review_today()

        # Update fields across ALL instances of this word
        shared_update_fields = []
        shared_params = []

        if "ipa" in data:
            shared_update_fields.append("ipa = %s")
            shared_params.append(data["ipa"])

        if "translation" in data or "example_sentence" in data:
            if "translation" in data:
                shared_update_fields.append("translation = %s")
                shared_params.append(data["translation"])

            if "example_sentence" in data:
                shared_update_fields.append("example_sentence = %s")
                shared_params.append(data["example_sentence"])

            # Correcting either the translation or the sentence counts as a
            # review, capped at one per word per day.
            if edit_counts_as_review(
                data,
                {
                    "translation": current_word_data.get("translation"),
                    "example_sentence": current_sample,
                },
                last_sample_date,
                review_day,
            ):
                shared_update_fields.append("review_count = review_count + 1")
                shared_update_fields.append(f"last_reviewed = DATE_ADD(NOW(), {tz_interval_sql()})")
                shared_update_fields.append("last_sample_review_date = %s")
                shared_params.append(review_day)

        if shared_update_fields:
            # Update ALL rows with the same word text
            shared_params.append(current_word_text)
            shared_update_query = f"""
                UPDATE words
                SET {", ".join(shared_update_fields)}
                WHERE word = %s
            """
            cursor.execute(shared_update_query, shared_params)

        # Update the word text itself only for this specific row
        if "word" in data:
            new_word = data["word"].strip()
            # Check if this new word already exists elsewhere in the same category
            cursor.execute(
                """
                SELECT id, category FROM words
                WHERE word = %s AND category = %s AND id != %s
                """,
                (new_word, current_category, word_id),
            )
            existing = cursor.fetchone()
            if existing:
                return jsonify(
                    {
                        "success": False,
                        "error": f'Word "{new_word}" already exists in category "{existing["category"]}"',
                        "duplicate": True,
                    }
                ), 409

            cursor.execute(
                """
                UPDATE words
                SET word = %s
                WHERE id = %s
            """,
                (new_word, word_id),
            )

        # Get the updated word data for history record
        cursor.execute(
            """
            SELECT word, translation, example_sentence, category, ipa, review_count
            FROM words
            WHERE id = %s
        """,
            (word_id,),
        )
        updated_word = cursor.fetchone()

        # Create history record
        create_history_record(
            cursor,
            word_id,
            updated_word["word"],
            updated_word["translation"],
            updated_word["example_sentence"],
            updated_word["category"],
            "updated",
        )

        # Log daily review activity for edits (AEST timezone, 1 per word per day)
        increment_daily_counter(cursor, word_id)

        conn.commit()

        # review_count lets the page refresh its badge without a reload
        return jsonify(
            {
                "success": True,
                "message": "Word updated successfully",
                "review_count": updated_word["review_count"],
            }
        )

    except Exception as e:
        report_api_error(e)
        if conn:
            conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>/category", methods=["PUT"])
def change_word_category(word_id):
    """
    Move a word to a different category, relabelling the row in place.

    A word may be filed under several categories at once, sharing one
    translation and sample sentence. Moving it to a category it is already
    filed under is therefore not a duplicate to refuse but a merge: the two
    entries collapse into one, so that Move always leaves the word in exactly
    the category asked for. See the merge comment below for which row survives.

    Args:
        word_id: ID of the word to update (from URL path)

    Request Body (JSON):
        {
            "new_category": "AI"
        }

    Returns:
        JSON response with success status and whether a merge took place
    """
    conn = None
    try:
        data = request.get_json()

        if not data or "new_category" not in data:
            return jsonify({"success": False, "error": "new_category is required"}), 400

        new_category = data["new_category"].strip()

        if not new_category:
            return jsonify({"success": False, "error": "Category cannot be empty"}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Whole row, because a merge below may need to read any column of it
        cursor.execute("SELECT * FROM words WHERE id = %s", (word_id,))

        current_word = cursor.fetchone()

        if not current_word:
            return jsonify({"success": False, "error": "Word not found"}), 404

        if current_word["category"] == new_category:
            return jsonify(
                {"success": False, "error": "Word is already in this category"}
            ), 400

        # Is the word already filed under the category it is being moved to?
        cursor.execute(
            "SELECT * FROM words WHERE word = %s AND category = %s",
            (current_word["word"], new_category),
        )

        existing_word = cursor.fetchone()

        # Moving a word onto a category it already occupies has nothing to
        # relabel - the two entries become one. This used to refuse the move,
        # which left the word sitting in both categories and read as though
        # Move had added a category instead of replacing one.
        #
        # The row being moved is the one that survives: its id is what the card
        # on screen, its history and the daily counter all refer to. The
        # duplicate may still be the row holding the image, the IPA or the
        # higher review count, so what it has is folded in before it goes.
        update_values = build_merge_values(current_word, existing_word) if existing_word else {}

        if existing_word:
            # Before the relabel, or the two rows collide on unique_word_category
            cursor.execute("DELETE FROM words WHERE id = %s", (existing_word["id"],))

        # Update category directly to preserve ID and last_daily_activity_date
        ensure_category_row(cursor, new_category)
        update_values["category"] = new_category
        assignments = ", ".join(f"`{column}` = %s" for column in update_values)
        cursor.execute(
            f"UPDATE words SET {assignments} WHERE id = %s",
            (*update_values.values(), word_id),
        )

        # A move counts as a review, once per word per day. The merged values
        # decide the cap, so a review done under either row is not counted twice.
        # Every row sharing the word text is bumped, as an edit does.
        review_day = review_today()
        review_counted = move_counts_as_review(
            {**current_word, **update_values}.get("last_sample_review_date"),
            review_day,
        )
        if review_counted:
            cursor.execute(
                f"""
                UPDATE words
                SET review_count = review_count + 1,
                    last_reviewed = DATE_ADD(NOW(), {tz_interval_sql()}),
                    last_sample_review_date = %s
                WHERE word = %s
                """,
                (review_day, current_word["word"]),
            )

        if existing_word:
            # The absorbed row's images were carried over only where the kept
            # row had none; any that were not are now held by nothing.
            cleanup_orphaned_images(
                cursor,
                [existing_word.get("image_file"), existing_word.get("image_file_2")],
            )

        # Create history record for the moved word, recording what it holds
        # after any merge rather than what it held before
        moved_word = {**current_word, **update_values}
        create_history_record(
            cursor,
            word_id,
            moved_word["word"],
            moved_word["translation"],
            moved_word["example_sentence"],
            new_category,
            "moved",
        )

        conn.commit()

        # Update category counts
        try:
            cursor.callproc("update_category_counts")
            conn.commit()
        except Exception:
            pass  # Non-critical

        message = f'Word moved to category "{new_category}"'
        if existing_word:
            message = (
                f'"{current_word["word"]}" was already in "{new_category}" - '
                f'the two entries were merged into one'
            )

        return jsonify(
            {
                "success": True,
                "message": message,
                "merged": bool(existing_word),
                "review_counted": review_counted,
            }
        )

    except Exception as e:
        report_api_error(e)
        if conn:
            conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>/categories", methods=["POST"])
def add_word_category(word_id):
    """
    File a word under an additional category, keeping the one it is in.

    Where the move endpoint relabels a row, this one copies it. The word ends
    up in both categories, sharing its translation, IPA, sentences, images and
    review progress with itself - every write that matters targets the word
    text rather than a single row.

    There is deliberately no limit on how many categories a word may have.

    Args:
        word_id: ID of the word to copy (from URL path)

    Request Body (JSON):
        {
            "new_category": "Science"
        }

    Returns:
        JSON with the new row's id and every category the word now belongs to
    """
    conn = None
    try:
        data = request.get_json()

        if not data or "new_category" not in data:
            return jsonify({"success": False, "error": "new_category is required"}), 400

        new_category = data["new_category"].strip()

        if not new_category:
            return jsonify({"success": False, "error": "Category cannot be empty"}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT word, translation, example_sentence, category
            FROM words
            WHERE id = %s
        """,
            (word_id,),
        )

        current_word = cursor.fetchone()

        if not current_word:
            return jsonify({"success": False, "error": "Word not found"}), 404

        if current_word["category"] == new_category:
            return jsonify(
                {"success": False, "error": "Word is already in this category"}
            ), 400

        duplicate_response = jsonify(
            {
                "success": False,
                "error": f'Word "{current_word["word"]}" already exists in category "{new_category}"',
                "duplicate": True,
            }
        ), 409

        cursor.execute(
            """
            SELECT id FROM words
            WHERE word = %s AND category = %s
        """,
            (current_word["word"], new_category),
        )

        if cursor.fetchone():
            return duplicate_response

        # The check above is a courtesy, not the guarantee. Two simultaneous
        # adds would both pass it and the second would hit unique_word_category,
        # so the race returns the same 409 as the ordinary case.
        try:
            cursor.execute(
                build_category_copy_sql(fetch_words_columns(cursor)),
                (new_category, word_id),
            )
        except mysql.connector.IntegrityError:
            conn.rollback()
            return duplicate_response

        new_word_id = cursor.lastrowid
        ensure_category_row(cursor, new_category)

        create_history_record(
            cursor,
            new_word_id,
            current_word["word"],
            current_word["translation"],
            current_word["example_sentence"],
            new_category,
            "created",
        )

        conn.commit()

        cursor.execute(
            "SELECT DISTINCT category FROM words WHERE word = %s ORDER BY category",
            (current_word["word"],),
        )
        categories = [row["category"] for row in cursor.fetchall()]

        # Update category counts and log daily activity
        try:
            cursor.callproc("update_category_counts")
            increment_daily_counter(cursor, word_id)
            conn.commit()
        except Exception:
            pass  # Non-critical

        return jsonify(
            {
                "success": True,
                "message": f'Added "{current_word["word"]}" to category "{new_category}"',
                "new_word_id": new_word_id,
                "new_category": new_category,
                "categories": categories,
            }
        )

    except Exception as e:
        report_api_error(e)
        if conn:
            conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>", methods=["DELETE"])
def delete_word(word_id):
    """
    Delete a word from the database

    Query Parameters:
        scope: 'current_category' (default) or 'all_categories'
               - current_category: Delete only from current category
               - all_categories: Delete from all categories
        categories: comma-separated list of category names to delete the
               word from. Takes precedence over `scope` and lets the user
               pick any subset of the categories the word belongs to.

    Args:
        word_id: ID of the word to delete (from URL path)

    Returns:
        JSON response with success status
        If word exists in multiple categories and scope/categories is not
        specified, returns a special response requesting user confirmation
    """
    conn = None
    try:
        scope = request.args.get("scope", None)
        categories_param = request.args.get("categories", None)
        selected_categories = (
            [c for c in categories_param.split(",") if c] if categories_param else None
        )

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # First, get the current word information
        cursor.execute(
            """
            SELECT word, category
            FROM words
            WHERE id = %s
        """,
            (word_id,),
        )

        current_word = cursor.fetchone()

        if not current_word:
            return jsonify({"success": False, "error": "Word not found"}), 404

        # Check if this word exists in other categories
        cursor.execute(
            """
            SELECT category
            FROM words
            WHERE word = %s AND id != %s
        """,
            (current_word["word"], word_id),
        )

        other_categories = cursor.fetchall()

        if selected_categories is not None and len(selected_categories) == 0:
            return jsonify({"success": False, "error": "No category selected for deletion"}), 400

        # If word exists in other categories and no scope/categories specified, ask user
        if other_categories and scope is None and selected_categories is None:
            category_list = [cat["category"] for cat in other_categories]
            return jsonify(
                {
                    "success": False,
                    "requires_confirmation": True,
                    "word": current_word["word"],
                    "current_category": current_word["category"],
                    "other_categories": category_list,
                    "message": f'Word "{current_word["word"]}" also exists in {len(category_list)} other categor{"y" if len(category_list) == 1 else "ies"}',
                }
            ), 200

        # Images held by any row of this word, read before the rows go
        word_images = collect_word_image_files(
            cursor, "word = %s", (current_word["word"],)
        )

        # Perform deletion based on the selected categories/scope
        if selected_categories is not None:
            # Delete from exactly the categories the user selected
            placeholders = ", ".join(["%s"] * len(selected_categories))
            cursor.execute(
                f"DELETE FROM words WHERE word = %s AND category IN ({placeholders})",
                (current_word["word"], *selected_categories),
            )
            rows_affected = cursor.rowcount
            message = f'Word "{current_word["word"]}" deleted from {len(selected_categories)} categor{"y" if len(selected_categories) == 1 else "ies"}'
        elif scope == "all_categories":
            # Delete all instances of this word across all categories
            cursor.execute("DELETE FROM words WHERE word = %s", (current_word["word"],))
            rows_affected = cursor.rowcount
            message = f'Word "{current_word["word"]}" deleted from all categories'
        else:
            # Delete only from current category (default behavior)
            cursor.execute("DELETE FROM words WHERE id = %s", (word_id,))
            rows_affected = cursor.rowcount
            message = f'Word "{current_word["word"]}" deleted from category "{current_word["category"]}"'

        # Deleting the last row of a word leaves its images held by nothing
        cleanup_orphaned_images(cursor, word_images)
        conn.commit()

        # Update category counts and log daily activity
        try:
            cursor.callproc("update_category_counts")
            # Log daily review activity for deletes (AEST timezone, 1 per word per day)
            increment_daily_counter(cursor, word_id)
            conn.commit()
        except Exception:
            pass  # Non-critical

        if rows_affected > 0:
            return jsonify({"success": True, "message": message})
        else:
            return jsonify({"success": False, "error": "Word not found"}), 404

    except Exception as e:
        report_api_error(e)
        if conn:
            conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>/review", methods=["POST"])
def increment_review_counter(word_id):
    """
    Increment the review counter for a word and update last_reviewed and edit time

    Reviewing a word reviews it everywhere it is filed, so this writes every row
    sharing the word text rather than the single row it was called on. A word in
    two categories would otherwise show a stale date and a lower count in one of
    them, and keep coming up as overdue. Translation, IPA and images are shared
    the same way.

    Args:
        word_id: ID of the word to update (from URL path)

    Returns:
        JSON response with updated review_count
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT word FROM words WHERE id = %s", (word_id,))
        target = cursor.fetchone()

        if not target:
            return jsonify({"success": False, "error": "Word not found"}), 404

        # Increment review_count and update last_reviewed and updated_at.
        # updated_at takes the plain current time, the same clock that edits
        # (ON UPDATE CURRENT_TIMESTAMP) and flashcards (NOW()) write. It used to
        # be stamped 10 hours ahead here, which sorted a word reviewed hours ago
        # above one edited just now under "latest edits". last_reviewed keeps
        # the app-timezone shift: it is a display value and nothing sorts across it.
        cursor.execute(
            f"""
            UPDATE words
            SET review_count = review_count + 1,
                last_reviewed = DATE_ADD(CURRENT_TIMESTAMP, {tz_interval_sql()}),
                updated_at = CURRENT_TIMESTAMP
            WHERE word = %s
        """,
            (target["word"],),
        )

        # Get updated word data for history
        cursor.execute(
            """
            SELECT word, translation, example_sentence, category, review_count, last_reviewed
            FROM words
            WHERE id = %s
        """,
            (word_id,),
        )

        result = cursor.fetchone()

        if result:
            # One history entry per word per day: the history dropdown shows
            # one date per day anyway, so only the first review today writes one
            tz_interval = tz_interval_sql()
            cursor.execute(
                f"""
                SELECT 1 FROM word_history
                WHERE word_id = %s
                AND DATE(DATE_ADD(modified_at, {tz_interval}))
                    = DATE(DATE_ADD(CURRENT_TIMESTAMP, {tz_interval}))
                LIMIT 1
            """,
                (word_id,),
            )
            if not cursor.fetchall():
                create_history_record(
                    cursor,
                    word_id,
                    result["word"],
                    result["translation"],
                    result["example_sentence"],
                    result["category"],
                    "updated",
                )

            # Log daily review activity (AEST timezone, 1 per word per day)
            daily_counted = increment_daily_counter(cursor, word_id)

            conn.commit()

            return jsonify(
                {
                    "success": True,
                    "daily_counted": bool(daily_counted),
                    "review_count": result["review_count"],
                    "last_reviewed": str(result["last_reviewed"])
                    if result["last_reviewed"]
                    else None,
                }
            )
        else:
            return jsonify({"success": False, "error": "Word not found"}), 404

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/debt", methods=["GET"])
def get_word_debt():
    """
    Calculate and return total word debt and daily breakdown
    Debt = daily target - review_count for each day (target is a setting, default 100)
    - Days with no activity add the full target to the debt
    - Days exceeding the target get negative debt (surplus)
    - The total can go below 0 (a credit from banked surplus)
    - Today's deficit is not counted until the day ends
    - Debt can be switched off, or counted only from a start date (settings)
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        settings = load_settings(cursor)
        if not settings["debt_enabled"]:
            return jsonify({"success": True, "total_debt": 0, "breakdown": []})

        # Get the earliest date from the database
        cursor.execute("""
            SELECT MIN(date) as earliest_date
            FROM daily_study_log
        """)
        result = cursor.fetchone()

        if not result or not result["earliest_date"]:
            # No records at all
            return jsonify({"success": True, "total_debt": 0, "breakdown": []})

        earliest_date = result["earliest_date"]
        if isinstance(earliest_date, datetime):
            earliest_date = earliest_date.date()

        # Get all daily logs as a dictionary for fast lookup
        cursor.execute("""
            SELECT date, review_count
            FROM daily_study_log
        """)
        logs = cursor.fetchall()

        # Create a lookup dictionary: date -> review_count
        daily_counts = {}
        for log in logs:
            log_date = log["date"]
            if isinstance(log_date, datetime):
                log_date = log_date.date()
            daily_counts[log_date] = log["review_count"]

        today = datetime.now(app_tz()).date()
        total_debt, debt_breakdown = calculate_debt(
            daily_counts,
            earliest_date,
            today,
            settings["daily_target"],
            parse_start_date(settings["debt_start_date"]),
        )

        return jsonify(
            {"success": True, "total_debt": total_debt, "breakdown": debt_breakdown}
        )

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/daily-count", methods=["GET"])
def get_daily_count():
    """
    Get today's word review count from the database
    This ensures the daily counter is consistent across all browsers
    Uses AEST (UTC+10) to match increment_daily_counter logic
    
    Returns:
        JSON response:
        {
            "success": true,
            "count": 45
        }
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        today_aest = datetime.now(app_tz()).strftime("%Y-%m-%d")

        cursor.execute("""
            SELECT review_count
            FROM daily_study_log
            WHERE date = %s
        """, (today_aest,))

        result = cursor.fetchone()

        count = result["review_count"] if result else 0
        target = load_settings(cursor)["daily_target"]

        return jsonify({"success": True, "count": count, "target": target})
    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/settings", methods=["GET"])
def get_settings():
    """Current settings as typed values (defaults fill anything not saved yet)"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        return jsonify({"success": True, "settings": load_settings(cursor)})
    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/settings", methods=["POST"])
def update_settings():
    """
    Save one or more settings. Body: JSON object with any of daily_target,
    debt_enabled, debt_start_date, timezone. Nothing is saved unless every
    given value is valid.
    """
    clean, errors = validate_settings(request.get_json(silent=True))
    if errors:
        first = next(iter(errors.values()))
        return jsonify({"success": False, "error": first, "errors": errors}), 400
    if not clean:
        return jsonify({"success": False, "error": "No settings given"}), 400

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(CREATE_APP_SETTINGS_TABLE_SQL)
        for key, value in clean.items():
            set_setting(key, value, cursor=cursor)
        conn.commit()
        reset_tz_cache()
        return jsonify({"success": True, "settings": load_settings(cursor)})
    except Exception as e:
        if conn:
            conn.rollback()
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/review-history", methods=["GET"])
def get_review_history():
    """
    Daily review counts for the last 7, 30 or 90 days (?days=), oldest first,
    with days that have no log row filled in as 0. Includes the daily target
    so the chart can draw its goal line.
    """
    try:
        days = int(request.args.get("days", 30))
    except ValueError:
        days = None
    if days not in HISTORY_RANGES:
        return jsonify(
            {
                "success": False,
                "error": "days must be one of "
                + ", ".join(str(d) for d in HISTORY_RANGES),
            }
        ), 400

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        today = datetime.now(app_tz()).date()
        since = today - timedelta(days=days - 1)
        cursor.execute(
            """
            SELECT date, review_count
            FROM daily_study_log
            WHERE date >= %s AND date <= %s
            """,
            (since, today),
        )
        rows = cursor.fetchall() or []
        return jsonify(
            {
                "success": True,
                "days": days,
                "target": load_settings(cursor)["daily_target"],
                "history": zero_fill_history(rows, today, days),
            }
        )
    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


import re

# ... existing code ...


def clean_gemini_response(text):
    """
    Remove "Thinking..." blocks from Gemini output.
    Strategy:
    1. Identify the *last* line that looks like a blockquote (>).
    2. Discard everything up to that line.
    3. Also handle cases where only the *Thinking...* header exists without quotes.
    4. If no thinking artifacts found, return original text.
    """
    if not text:
        return ""

    lines = text.strip().split("\n")

    # 1. Find the index of the LAST line that starts with '>'
    last_quote_index = -1
    for i, line in enumerate(lines):
        if line.strip().startswith(">"):
            last_quote_index = i

    # 2. Determine start index for content
    start_index = 0
    if last_quote_index != -1:
        # Content starts after the last quote
        start_index = last_quote_index + 1

    # Extract the candidate content
    candidate_lines = lines[start_index:]

    # 3. Check if the FIRST remaining line is a "Thinking..." header
    # (This handles case where there were no quotes, OR if the Thinking header was somehow after quotes logic??
    # Actually, mainly for case where there are NO quotes but there IS a *Thinking...* line)
    if candidate_lines:
        first_line = candidate_lines[0].strip()
        # Matches *Thinking...*, **Thinking...**, Thinking...
        # Also handle potential italics/bold markers
        if re.match(r"^[\s\*]*Thinking\.\.\.[\s\*]*$", first_line, re.IGNORECASE):
            candidate_lines = candidate_lines[1:]

    # 4. Filter out leading empty lines from the result
    final_lines = []
    has_content_started = False
    for line in candidate_lines:
        if not has_content_started and not line.strip():
            continue
        has_content_started = True
        final_lines.append(line)

    return "\n".join(final_lines).strip()


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

# Gemini clients kept for reuse, one per API key and set of options. A new
# client costs about 0.85 s per call (setting up TLS and connecting to Google);
# a kept one reuses its open connection on later requests to the same instance.
_gemini_clients = {}


def gemini_client(**options):
    """
    The shared Gemini client (OpenAI-compatible) for these options, created on
    first use. Options such as timeout and max_retries go to the client as is.
    """
    openai_class = load_openai()
    # The class is part of the key so a stand-in client (tests) never reuses a real one
    key = (openai_class, app.config["GEMINI_API_KEY"], tuple(sorted(options.items())))
    client = _gemini_clients.get(key)
    if client is None:
        client = openai_class(api_key=app.config["GEMINI_API_KEY"], base_url=GEMINI_BASE_URL, **options)
        _gemini_clients[key] = client
    return client


_CONFIGURED_EFFORT = object()


def create_gemini_completion(client, model, prompt, trace_name, effort=_CONFIGURED_EFFORT):
    """
    Ask Gemini (via the OpenAI SDK) for a short completion.

    Uses the configured reasoning effort for speed. If the model rejects that
    setting, retries once with the model's default so Generate never breaks.

    Args:
        client: OpenAI client pointed at the Gemini endpoint
        model: Gemini model name
        prompt: User prompt text
        trace_name: Label for the call in Langfuse (ignored when it is off)
        effort: reasoning effort to send instead of the configured one; "" sends
            none, so the model uses its own default
    """
    kwargs = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": app.config.get("GEMINI_TEMPERATURE", 0.9),
        **langfuse_kwargs(trace_name),
    }
    if effort is _CONFIGURED_EFFORT:
        effort = app.config.get("GEMINI_REASONING_EFFORT")
    if effort:
        from openai import BadRequestError  # slow to import: see load_openai()

        try:
            return client.chat.completions.create(reasoning_effort=effort, **kwargs)
        except BadRequestError:
            pass  # Model does not support this setting; use its default instead
    return client.chat.completions.create(**kwargs)


# Gemini is asked this many times for a sentence that contains the word.
SAMPLE_SENTENCE_ATTEMPTS = 3


@app.route("/api/generate-sample", methods=["POST"])
def generate_sample_sentence():
    """
    Generate a example sentence using Gemini API (OpenAI-compatible)

    Request Body (JSON):
        {
            "word": "example",
            "existing": ["An example sentence."]  # optional
        }

    "existing" holds the word's current sentences; the new one is asked to
    differ from them.

    Returns:
        JSON response with generated sentence. A sentence without the word is
        never returned: Gemini is asked again, and after
        SAMPLE_SENTENCE_ATTEMPTS misses the response is a 502 error.
    """
    try:
        data = request.get_json()

        if not data or "word" not in data:
            return jsonify({"success": False, "error": "Word is required"}), 400

        word = data["word"].strip()
        # Get model from request, fallback to config default
        model = data.get("model", app.config["GEMINI_MODEL"])

        if not word:
            return jsonify({"success": False, "error": "Word cannot be empty"}), 400

        # Check Gemini API Key
        if not app.config["GEMINI_API_KEY"]:
            return jsonify(
                {
                    "success": False,
                    "error": "Gemini API Key not configured. Please set GOOGLE_API_KEY in .env file.",
                }
            ), 500

        # Shared Gemini client: reuses the open connection (see gemini_client)
        client = gemini_client()

        # The prompt depends on the model: hydrogen explains nouns, others
        # write a plain sentence (see utils/sample_prompts.py)
        prompt = build_sample_prompt(model, word, data.get("existing"))

        # Flash-Lite writes a sentence in about half the time at its own default
        # effort, with no thinking; other models keep the configured one
        effort = "" if model == MODEL_FLASH_LITE else _CONFIGURED_EFFORT

        rejected = ""
        attempt_prompt = prompt
        for _ in range(SAMPLE_SENTENCE_ATTEMPTS):
            # Call Gemini API via OpenAI SDK
            response = create_gemini_completion(
                client, model, attempt_prompt, "generate-sample", effort=effort
            )
            content = response.choices[0].message.content if response.choices else None
            # Clean up potential thinking process output
            sentence = clean_gemini_response((content or "").strip())

            if sentence_uses_word(sentence, word):
                return jsonify({"success": True, "sentence": sentence})
            if sentence:
                rejected = sentence
                attempt_prompt = build_retry_prompt(prompt, word, sentence)

        error = (
            f'Gemini did not use "{word}" in its sentence. Please click Generate again.'
            if rejected
            else "Gemini returned empty response"
        )
        return jsonify({"success": False, "error": error}), 502

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        flush_langfuse()


@app.route("/api/generate-ipa", methods=["POST"])
def generate_ipa():
    """
    The American IPA of an English word or phrase, written by Gemini. Nothing is
    saved here: the page stores the result with PUT /api/words/<id>.

    Request Body (JSON):
        {
            "word": "schedule"
        }

    Returns:
        JSON response with the transcription in the 'ipa' field, or a 502 error
        when Gemini's reply holds none.
    """
    try:
        data = request.get_json()
        word = ((data or {}).get("word") or "").strip()

        if not word:
            return jsonify({"success": False, "error": "Word is required"}), 400
        if not re.search(r"[A-Za-z]", word):
            return jsonify(
                {"success": False, "error": "IPA is only generated for English words"}
            ), 400

        if not app.config["GEMINI_API_KEY"]:
            return jsonify(
                {
                    "success": False,
                    "error": "Gemini API Key not configured. Please set GOOGLE_API_KEY in .env file.",
                }
            ), 500

        response = create_gemini_completion(
            gemini_client(),
            IPA_MODEL,
            build_ipa_prompt(word),
            "generate-ipa",
        )
        content = response.choices[0].message.content if response.choices else None
        ipa = extract_ipa(clean_gemini_response((content or "").strip()))

        if not ipa:
            return jsonify(
                {
                    "success": False,
                    "error": "Gemini did not return IPA. Please click the IPA button again.",
                }
            ), 502
        return jsonify({"success": True, "ipa": ipa})

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        flush_langfuse()


@app.route("/api/generate-image", methods=["POST"])
def generate_word_image():
    """
    A small, realistic picture of a word's meaning, drawn by Gemini. Nothing is
    saved here: the page previews it and, when the user keeps it, sends it to
    POST /api/words/<id>/image like a pasted image.

    Request Body (JSON):
        {
            "word": "waterfall",
            "translation": "瀑布"  # optional, picks the right sense of the word
        }

    Returns:
        JSON with the picture as a JPEG data: URL in the 'image' field, or a 502
        error when Gemini's reply holds no picture.
    """
    try:
        data = request.get_json(silent=True) or {}
        word = (data.get("word") or "").strip()
        translation = (data.get("translation") or "").strip()

        if not word:
            return jsonify({"success": False, "error": "Word is required"}), 400

        if not app.config["GEMINI_API_KEY"]:
            return jsonify(
                {
                    "success": False,
                    "error": "Gemini API Key not configured. Please set GOOGLE_API_KEY in .env file.",
                }
            ), 500

        reply = word_image_gen.request_image(
            app.config["GEMINI_API_KEY"],
            word_image_gen.build_image_prompt(word, translation),
        )
        raw = word_image_gen.extract_image(reply)

        if not raw:
            return jsonify(
                {
                    "success": False,
                    "error": "Gemini did not return a picture. Please click Generate again.",
                }
            ), 502
        return jsonify(
            {
                "success": True,
                "image": word_image_gen.to_data_url(word_image_gen.shrink_image(raw)),
            }
        )

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500


def drop_repeated_translation(text):
    """
    The translation without a repeat: "瀑布，瀑布" -> "瀑布". The prompt asks for
    2 translations separated by a Chinese comma, and gemini-3.5-flash-lite
    sometimes gives the same one twice. Only exact repeats are dropped; a
    variant such as "公顷，公頃" stays.
    """
    kept = []
    for part in text.split("，"):
        if part.strip() and part.strip() in (k.strip() for k in kept):
            continue
        kept.append(part)
    return "，".join(kept)


@app.route("/api/generate-translation", methods=["POST"])
def generate_translation():
    """
    Generate Chinese translation for a word using Gemini API (OpenAI-compatible)
    Also supports reverse generation (Chinese -> English) via 'mode' parameter.

    Request Body (JSON):
        {
            "word": "example",
            "model": "gemini-3.5-flash-lite",  # optional
            "mode": "normal" | "reverse"  # optional, default "normal"
        }

    Returns:
        JSON response with generated text in 'translation' field
    """
    try:
        data = request.get_json()

        if not data or "word" not in data:
            return jsonify({"success": False, "error": "Word/Text is required"}), 400

        word = data["word"].strip()
        # Get model from request, fallback to config default
        model = data.get("model", app.config["GEMINI_MODEL"])
        mode = data.get("mode", "normal")

        if not word:
            return jsonify({"success": False, "error": "Text cannot be empty"}), 400

        # Check Gemini API Key
        if not app.config["GEMINI_API_KEY"]:
            return jsonify(
                {
                    "success": False,
                    "error": "Gemini API Key not configured. Please set GOOGLE_API_KEY in .env file.",
                }
            ), 500

        # Shared Gemini client: reuses the open connection (see gemini_client)
        client = gemini_client()

        # Prepare prompt based on mode
        if mode == "reverse":
            # Chinese -> English
            prompt = f"What is the English translation for the Chinese word '{word}'? Only list the 2 most common English words or short phrases. Separate them with a Chinese comma (，). Do not include any other explanations. Ensure both words begin with lowercase letters."
        else:
            # English -> Chinese
            prompt = f"What's the Chinese translation of '{word}'? Only list the 2 most common translations and ignore others. Both translations must be worded to show the same part of speech as the English word: an adjective ends in 的 (象征的, not 象征着 or 象征), an adverb ends in 地, a verb reads as an action and a noun as a thing. A single word ending in -ed or -ing that can be used as an adjective must be translated as an adjective, not as a verb, so both translations end in 的. Separate them with a Chinese comma (，). Only list the translations in Chinese characters, no other explanations or phonetics are needed."

        # Call Gemini API via OpenAI SDK
        response = create_gemini_completion(
            client, model, prompt, "generate-translation"
        )

        if response.choices and response.choices[0].message.content:
            raw_content = response.choices[0].message.content.strip()
            # Clean up potential thinking process output, then drop a repeated translation
            generated_text = drop_repeated_translation(clean_gemini_response(raw_content))

            return jsonify({"success": True, "translation": generated_text})
        else:
            return jsonify(
                {"success": False, "error": "Gemini returned empty response"}
            ), 500

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        flush_langfuse()


# A quiz question waits at most this long for each try at Gemini's wrong options.
# Gemini answers in 1-2 s or, about half the time on a slow day, 4-5 s. With no
# database fallback a timeout is an error, so this must clear the slow answers.
QUIZ_OPTIONS_TIMEOUT_SECONDS = 8.0
# Gemini is tried this many times before the question fails with an error.
QUIZ_OPTIONS_ATTEMPTS = 2
# The quiz's short answers use gemini-3.5-flash-lite's own default effort: about
# 1.0 s for the wrong options, where the "low" used for translations takes 2.0 s.
QUIZ_REASONING_EFFORT = ""


class QuizOptionsError(Exception):
    """Gemini could not supply the wrong options for a quiz question."""


def generate_quiz_distractors(word, wrong_count):
    """
    The wrong options for a quiz question, written by Gemini in the style of the
    right one: a list of 1 to wrong_count options. There are fewer than
    wrong_count when some were rejected for repeating the answer or having the
    wrong word type.

    Tries Gemini up to QUIZ_OPTIONS_ATTEMPTS times. Raises QuizOptionsError when
    there is no API key, or when no try gave a usable option (timeout, quota
    limit, outage, unreadable reply).
    """
    if not app.config["GEMINI_API_KEY"]:
        raise QuizOptionsError("Gemini API Key not configured. Please set GOOGLE_API_KEY in .env file.")

    last_error = None
    for _ in range(QUIZ_OPTIONS_ATTEMPTS):
        try:
            client = gemini_client(timeout=QUIZ_OPTIONS_TIMEOUT_SECONDS, max_retries=0)
            response = create_gemini_completion(
                client,
                app.config["GEMINI_QUIZ_MODEL"],
                build_options_prompt(
                    word["word"], word["translation"], wrong_count + EXTRA_OPTIONS, word.get("category")
                ),
                "generate-quiz-options",
                effort=QUIZ_REASONING_EFFORT,
            )
            content = response.choices[0].message.content if response.choices else None
            options = parse_options_reply(
                clean_gemini_response(content or ""),
                word["translation"],
                parse_word_types(word["translation"]),
                wrong_count,
            )
            if options:
                return options
            last_error = ValueError("Gemini's quiz options were unreadable or all rejected")
        except Exception as e:
            last_error = e
        finally:
            flush_langfuse()

    report_api_error(last_error)
    raise QuizOptionsError("Couldn't generate the answer options. Please try again.") from last_error


QUIZ_WORD_COLUMNS = (
    "id, word, translation, example_sentence, review_count, category, "
    "next_review_date, srs_interval, image_file, ipa"
)

QUIZ_FILTER_SQL = {
    "image_only": " AND image_file IS NOT NULL AND image_file != ''",
    "ipa_only": " AND ipa IS NOT NULL AND ipa != ''",
}


def quiz_today():
    """The quiz's calendar date, in the app's timezone (the database runs on UTC)"""
    return datetime.now(app_tz()).date()


def pick_scheduled_word(cursor, category, filter_mode, exclude_ids, skip_ids, today):
    """
    The next word of a category on the forgetting-curve schedule: words missed
    last time first, then the other due words, the most likely forgotten first,
    then a few random new ones.

    Args:
        cursor: MySQL cursor with dictionary=True
        category: A scheduled category
        filter_mode: 'none', 'image_only' or 'ipa_only'
        exclude_ids: Words the page has already asked, or is asking now. Their
            answers may not be saved yet, so they also count toward the limits.
        skip_ids: Words to pass over without counting them as asked
        today: The local date

    Returns:
        The word's row, or None when today's quiz is finished
    """
    asked = {}  # word -> whether it was new today
    if exclude_ids:
        marks = ", ".join(["%s"] * len(exclude_ids))
        cursor.execute(
            f"SELECT word, last_quizzed, next_review_date FROM words WHERE id IN ({marks})",
            exclude_ids,
        )
        for row in cursor.fetchall():
            asked[row["word"]] = is_new_word(row)

    cursor.execute(
        """
        SELECT word, MAX(was_new) AS was_new
        FROM quiz_answers
        WHERE quiz_date = %s AND category = %s AND scheduled = 1 AND is_retry = 0
        GROUP BY word
        """,
        (today, category),
    )
    for row in cursor.fetchall():
        asked[row["word"]] = bool(row["was_new"])

    if len(asked) >= DAILY_WORD_LIMIT:
        return None

    query = f"SELECT {QUIZ_WORD_COLUMNS} FROM words WHERE review_count >= 1 AND category = %s"
    query += QUIZ_FILTER_SQL.get(filter_mode, "")
    params = [category]
    if asked:
        query += f" AND word NOT IN ({', '.join(['%s'] * len(asked))})"
        params.extend(asked)
    if skip_ids:
        query += f" AND id NOT IN ({', '.join(['%s'] * len(skip_ids))})"
        params.extend(skip_ids)

    last_answer = "COALESCE(last_quizzed, DATE_SUB(next_review_date, INTERVAL COALESCE(srs_interval, 0) DAY))"
    # A gap of at most a day means the last answer was a miss. Those words keep
    # some strength, so by recall alone the daily limit could cut them off.
    # The rest: days since the last answer / strength, as in recall_estimate.
    cursor.execute(
        query
        + f"""
        AND next_review_date < %s
        ORDER BY
            DATEDIFF(next_review_date, {last_answer}) <= 1 DESC,
            DATEDIFF(%s, {last_answer})
                / GREATEST(COALESCE(srs_interval, 0), 1) DESC,
            next_review_date ASC,
            id ASC
        LIMIT 1
        """,
        [*params, today + timedelta(days=1), today],
    )
    word = cursor.fetchone()
    if word or sum(asked.values()) >= DAILY_NEW_WORDS:
        return word

    cursor.execute(
        query + " AND next_review_date IS NULL AND last_quizzed IS NULL ORDER BY RAND() LIMIT 1",
        params,
    )
    return cursor.fetchone()


def pick_unscheduled_word(cursor, category, filter_mode, mode):
    """The next word where the forgetting-curve schedule is off; None if there is none"""
    query = f"SELECT {QUIZ_WORD_COLUMNS} FROM words WHERE review_count >= 1"
    params = []

    if category and category != "All":
        query += " AND category = %s"
        params.append(category)

    query += QUIZ_FILTER_SQL.get(filter_mode, "")

    if mode == 'quiz':
        # In quiz mode, we want random practice regardless of SRS schedule
        # since we don't update the schedule on completion
        query += " ORDER BY RAND() LIMIT 1"
    else:
        # Flashcard mode: Strict SRS priority
        # Add SRS logic: Prioritize overdue items (next_review_date <= NOW)
        query += " AND (next_review_date <= NOW() OR next_review_date IS NULL)"
        
        # Add ordering and limit
        query += """
            ORDER BY 
                CASE WHEN next_review_date IS NULL THEN 1 ELSE 0 END, -- Null dates last
                next_review_date ASC, -- Overdue first
                updated_at ASC -- Tie breaker
            LIMIT 1
        """

    cursor.execute(query, params)
    return cursor.fetchone()


# What an answer needs to know about the word's schedule
QUIZ_STATE_SQL = "SELECT word, next_review_date, srs_interval, last_quizzed FROM words WHERE id = %s"


def log_quiz_answer(cursor, word_id, state, category, mode, result, today,
                    interval_after, scheduled=False, is_retry=False):
    """Save one answer with the word's schedule as it was before it; returns the row id"""
    cursor.execute(
        """
        INSERT INTO quiz_answers
            (word_id, word, category, mode, result, scheduled, is_retry, was_new, recall_estimate,
             interval_before, due_before, last_quizzed_before, interval_after, quiz_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            word_id, state["word"], category, mode, result, int(scheduled), int(is_retry),
            int(is_new_word(state)), recall_estimate(state, today),
            state["srs_interval"], state["next_review_date"], state["last_quizzed"],
            interval_after, today,
        ),
    )
    return cursor.lastrowid


def save_word_schedule(cursor, word_text, interval, due, today, touch=True):
    """
    Reschedule a word everywhere it is filed, so one in two categories is not
    drilled twice. touch=False keeps updated_at, and so the "latest edits" order.
    """
    updated_at = "NOW()" if touch else "updated_at"
    cursor.execute(
        f"""
        UPDATE words
        SET next_review_date = %s, srs_interval = %s, last_quizzed = %s, updated_at = {updated_at}
        WHERE word = %s
        """,
        (due, interval, today, word_text),
    )


def add_quiz_mark(cursor, today):
    """One more correct multiple-choice answer on today's chart bar"""
    cursor.execute(
        """
        INSERT INTO daily_study_log (date, quiz_score)
        VALUES (%s, 1)
        ON DUPLICATE KEY UPDATE quiz_score = quiz_score + 1
        """,
        (today,),
    )


def record_scheduled_answer(cursor, word_id, state, category, mode, result, today):
    """
    Apply an answer in a scheduled category. A second answer on the same day is
    the repeat of a missed word: it is logged as practice and changes nothing.

    Returns:
        The JSON fields describing what happened
    """
    cursor.execute(
        """
        SELECT 1 FROM quiz_answers
        WHERE word = %s AND quiz_date = %s AND scheduled = 1 AND is_retry = 0
        LIMIT 1
        """,
        (state["word"], today),
    )
    if cursor.fetchone():
        answer_id = log_quiz_answer(
            cursor, word_id, state, category, mode, result, today,
            state["srs_interval"], scheduled=True, is_retry=True,
        )
        return {"answer_id": answer_id, "is_retry": True}

    passed = result in ("remember", "correct")
    interval, due = next_schedule(state, mode, passed, today)
    save_word_schedule(cursor, state["word"], interval, due, today, touch=mode == "flashcard")
    answer_id = log_quiz_answer(
        cursor, word_id, state, category, mode, result, today, interval, scheduled=True
    )
    if mode == "flashcard":
        increment_daily_counter(cursor, word_id)
    elif passed:
        add_quiz_mark(cursor, today)
    return {
        "answer_id": answer_id,
        "is_retry": False,
        "new_interval": interval,
        "next_review_date": due.isoformat(),
    }


@app.route("/api/quiz/next-word", methods=["GET"])
def get_next_quiz_word():
    """
    Get the next word for quiz.
    
    Query Parameters:
        category: Filter by specific category (optional) (default: 'All')
        mode: 'flashcard' or 'quiz' (default: 'flashcard')
        filter: 'none', 'image_only' or 'ipa_only' (default: 'none')
        exclude: Comma-separated ids of words already asked on this page; used
            only by categories on the forgetting-curve schedule
        skip: Comma-separated ids of words whose options could not be generated;
            used only by those categories, with mode 'quiz'

    A scheduled category (SCHEDULED_CATEGORIES) follows pick_scheduled_word in
    both modes, and answers 404 with reason 'daily_done' when today is finished.

    Returns:
        JSON response with word data. 
        If mode='quiz', includes 'options' (list of strings; 4 unless the quiz_choice_count setting says otherwise).
        The wrong options are written by Gemini as other members of the right answer's
        group, in its format; there are fewer than that when some were rejected. If Gemini
        cannot supply any, the answer is a 503 with an error message and the word_id.
    """
    conn = None
    try:
        category = request.args.get("category", "All")
        mode = request.args.get("mode", "flashcard")
        filter_mode = request.args.get("filter", "none")
        # Legacy support: treat image_only=true as filter=image_only
        if filter_mode == "none" and request.args.get("image_only", "false").lower() == "true":
            filter_mode = "image_only"

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        if is_scheduled(category):
            word = pick_scheduled_word(
                cursor, category, filter_mode,
                parse_word_ids(request.args.get("exclude")),
                parse_word_ids(request.args.get("skip")) if mode == "quiz" else [],
                quiz_today(),
            )
            if not word:
                return jsonify(
                    {
                        "success": False,
                        "error": "No more words for today in this category.",
                        "reason": "daily_done",
                        "word": None,
                    }
                ), 404
        else:
            word = pick_unscheduled_word(cursor, category, filter_mode, mode)

        if not word:
            return jsonify(
                {
                    "success": False,
                    "error": "No words found for review in this category.",
                    "word": None,
                }
            ), 404

        # If mode is quiz, generate distractors
        if mode == 'quiz':
            # Wrong answers = the saved choice count (default 4) minus the right one
            wrong_count = load_settings(cursor)["quiz_choice_count"] - 1

            # Gemini writes the wrong answers: other members of the right
            # answer's group, in its format. If it cannot, the question fails
            # with an error rather than showing options from the database.
            try:
                distractors = generate_quiz_distractors(word, wrong_count)
            except QuizOptionsError as err:
                return jsonify({"success": False, "error": str(err), "word_id": word["id"]}), 503

            # Combine and shuffle
            import random
            options = distractors + [word['translation']]
            random.shuffle(options)
            word['options'] = options

        return jsonify({"success": True, "word": word})

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/quiz/result", methods=["POST"])
def submit_quiz_result():
    """
    Submit quiz result for a word.
    
    Request Body:
        {
            "word_id": 123,
            "result": "remember" | "not_remember" | "correct" | "incorrect",
            "mode": "flashcard" | "quiz"  (default: "flashcard"),
            "category": the category selected on the page (default: "All")
        }

    In a scheduled category both modes move the word's schedule. Elsewhere only
    flashcards do, with the older doubling gaps.
    """
    conn = None
    try:
        data = request.get_json()

        if not data or "word_id" not in data or "result" not in data:
            return jsonify(
                {"success": False, "error": "Missing word_id or result"}
            ), 400

        word_id = data["word_id"]
        result = data["result"]
        mode = data.get("mode", "flashcard")
        category = data.get("category") or "All"

        if is_scheduled(category) and result not in RESULTS_BY_MODE.get(mode, ()):
            return jsonify({"success": False, "error": "Invalid result value for this mode"}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Now in the configured timezone
        AEST = app_tz()
        today = quiz_today()

        if is_scheduled(category):
            # Locked, so a double submission is seen as the second answer it is
            cursor.execute(QUIZ_STATE_SQL + " FOR UPDATE", (word_id,))
            state = cursor.fetchone()
            if not state:
                return jsonify({"success": False, "error": "Word not found"}), 404
            outcome = record_scheduled_answer(
                cursor, word_id, state, category, mode, result, today
            )
            conn.commit()
            return jsonify({"success": True, **outcome})

        if mode == 'quiz':
            # In Quiz Mode:
            # 1. We do NOT update SRS / next_review_date
            # 2. We DO update daily quiz_score if correct
            
            if result == 'correct':
                add_quiz_mark(cursor, today)
                conn.commit()

            return jsonify({"success": True, "message": "Quiz result recorded"})

        else:
            # Flashcard Mode (Existing Logic)
            if result not in ["remember", "not_remember"]:
                return jsonify({"success": False, "error": "Invalid result value for flashcard mode"}), 400
            
            # Get current SRS state. Read from the row that was answered; the
            # schedule that follows is written to every row sharing the word.
            cursor.execute(QUIZ_STATE_SQL, (word_id,))
            word = cursor.fetchone()

            if not word:
                return jsonify({"success": False, "error": "Word not found"}), 404

            current_interval = word["srs_interval"]

            # Calculate new interval
            if result == "remember":
                if current_interval == 0:
                    new_interval = 1
                elif current_interval == 1:
                    new_interval = 3
                else:
                    new_interval = int(current_interval * 2)  # Double the interval
            else:  # not_remember
                new_interval = 0  # Reset to 0 (daily review)

            # Calculate next review date (AEST)
            next_date = datetime.now(AEST) + timedelta(days=new_interval)

            save_word_schedule(cursor, word["word"], new_interval, next_date, today)
            answer_id = log_quiz_answer(
                cursor, word_id, word, category, mode, result, today, new_interval
            )

            # Increment daily counter. This was calling
            # increment_daily_counter("reviewed", conn) - a string where the
            # cursor belongs - so every flashcard answer raised AttributeError,
            # was swallowed by the handler below and returned 500 before the
            # schedule was committed. Pre-existing; found while verifying that
            # the new schedule write reaches every category.
            increment_daily_counter(cursor, word_id)

            conn.commit()

            return jsonify(
                {
                    "success": True,
                    "answer_id": answer_id,
                    "new_interval": new_interval,
                    "next_review_date": next_date.strftime("%Y-%m-%d %H:%M:%S"),
                }
            )

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/quiz/undo", methods=["POST"])
def undo_quiz_answer():
    """
    "I was wrong": turn a flashcard's Remember into Not Remember.

    The schedule is worked out again from the word's state before that answer.
    The daily review count stays as it is, because the word was still reviewed.

    Request Body:
        {"answer_id": the id returned by /api/quiz/result}
    """
    conn = None
    try:
        data = request.get_json(silent=True) or {}
        answer_id = data.get("answer_id")
        if not isinstance(answer_id, int):
            return jsonify({"success": False, "error": "Missing answer_id"}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM quiz_answers WHERE id = %s FOR UPDATE", (answer_id,))
        answer = cursor.fetchone()
        if not answer:
            return jsonify({"success": False, "error": "Answer not found"}), 404

        cursor.execute(
            "SELECT 1 FROM quiz_answers WHERE word = %s AND id > %s LIMIT 1",
            (answer["word"], answer_id),
        )
        answered_again = cursor.fetchone()
        if answered_again or answer["is_retry"] or answer["result"] != "remember":
            return jsonify({"success": False, "error": "This answer can no longer be changed"}), 409

        if answer["scheduled"]:
            before = {
                "srs_interval": answer["interval_before"],
                "next_review_date": answer["due_before"],
                "last_quizzed": answer["last_quizzed_before"],
            }
            interval, due = next_schedule(before, answer["mode"], False, answer["quiz_date"])
        else:
            interval, due = 0, datetime.now(app_tz())

        save_word_schedule(cursor, answer["word"], interval, due, answer["quiz_date"])
        cursor.execute(
            """
            UPDATE quiz_answers
            SET result = 'not_remember', corrected = 1, interval_after = %s
            WHERE id = %s
            """,
            (interval, answer_id),
        )
        conn.commit()
        return jsonify({"success": True, "new_interval": interval})

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/open-file-dialog", methods=["GET"])
def open_file_dialog():
    """
    Open a server-side file dialog to select an XML file.
    Only works if the server runs locally with access to the UI.
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
        
        root = tk.Tk()
        root.withdraw() # Hide the main window
        root.attributes('-topmost', True) # Bring to front
        
        default_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
        if not os.path.exists(default_dir):
            default_dir = os.path.expanduser("~")
            
        file_path = filedialog.askopenfilename(
            initialdir=default_dir,
            title="Select XML File",
            filetypes=(("XML files", "*.xml"), ("All files", "*.*"))
        )
        
        root.destroy()
        
        if file_path:
            return jsonify({"success": True, "file_path": file_path})
        else:
            return jsonify({"success": False, "error": "No file selected"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/upload-local", methods=["POST"])
def upload_local_xml():
    """
    Import an XML file directly from a local path
    """
    try:
        data = request.get_json()
        if not data or "file_path" not in data:
            return jsonify({"success": False, "error": "No file path provided"}), 400
            
        filepath = data["file_path"]
        
        if not os.path.exists(filepath):
            return jsonify({"success": False, "error": "File not found at specified path"}), 400
            
        if not filepath.lower().endswith('.xml'):
            return jsonify({"success": False, "error": "Invalid file type. Only XML files are allowed."}), 400

        # Parse and import XML
        conn = None
        try:
            conn = get_db_connection()
            stats = parse_and_import_xml(
                filepath, conn, batch_size=app.config.get("XML_BATCH_SIZE", 500)
            )

            # Build response message
            message = f"Import completed: {stats['added']} words added"
            if stats.get("skipped_duplicates", 0) > 0:
                message += f", {stats['skipped_duplicates']} duplicates skipped"
            if stats.get("errors", 0) > 0:
                message += f", {stats['errors']} errors encountered"

            return jsonify({"success": True, "stats": stats, "message": message})

        except XMLParserError as e:
            return jsonify(
                {"success": False, "error": f"XML parsing error: {str(e)}"}
            ), 400
        finally:
            if conn:
                conn.close()

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500


# ============================================
# Application Initialization
# ============================================


@app.route("/api/words/<int:word_id>/position", methods=["GET"])
def get_word_position(word_id):
    """
    Get the index/position of a word within its category based on sort order

    Query Parameters:
        sort_by: Sort criteria (default: 'updated_at')

    Returns:
        JSON response with index, total_count, and category
    """
    conn = None
    try:
        sort_by = request.args.get("sort_by", "updated_at")

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # First get the word's category
        cursor.execute("SELECT category FROM words WHERE id = %s", (word_id,))
        word_data = cursor.fetchone()

        if not word_data:
            return jsonify({"success": False, "error": "Word not found"}), 404

        category = word_data["category"]

        # Determine sort order
        order_clause = "updated_at DESC, id DESC"
        if sort_by == "review_count":
            order_clause = "review_count DESC, updated_at DESC, id DESC"
        elif sort_by == "updated_at_asc":
            order_clause = "updated_at ASC, id ASC"

        # Get all IDs in this category with the same sort order
        query = f"""
            SELECT id 
            FROM words 
            WHERE category = %s 
            ORDER BY {order_clause}
        """

        cursor.execute(query, (category,))
        all_words = cursor.fetchall()

        # Find index
        index = -1
        for i, w in enumerate(all_words):
            if w["id"] == word_id:
                index = i
                break

        if index == -1:
            return jsonify(
                {"success": False, "error": "Word not found in category list"}
            ), 500

        return jsonify(
            {
                "success": True,
                "index": index,
                "total_count": len(all_words),
                "category": category,
            }
        )

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>/image", methods=["POST"])
def upload_word_image(word_id):
    """
    Upload and process an image for a specific word

    1. Compresses image to JPEG under 500KB
    2. Saves the bytes to the word_images table under a unique filename
    3. Points words.image_file / image_file_2 at that filename

    Accepts an optional 'slot' form field (1 or 2). Absent means slot 1, which
    keeps every caller written before the second slot existed working.
    """
    conn = None
    try:
        if "image" not in request.files:
            return jsonify({"success": False, "error": "No image file provided"}), 400

        file = request.files["image"]

        if file.filename == "":
            return jsonify({"success": False, "error": "No selected file"}), 400

        slot = parse_image_slot(request.form.get("slot"))
        if slot is None:
            return jsonify({"success": False, "error": "Invalid image slot"}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT word, image_file, image_file_2 FROM words WHERE id = %s",
            (word_id,),
        )
        word_data = cursor.fetchone()

        if not word_data:
            return jsonify({"success": False, "error": "Word not found"}), 404

        # Slot 1 is always filled before slot 2, so a word with no first image
        # cannot be given a second one. Checked before compression so a rejected
        # upload does no work.
        if slot == 2 and not word_data["image_file"]:
            return jsonify(
                {
                    "success": False,
                    "error": "Cannot fill slot 2 while slot 1 is empty",
                }
            ), 409

        # Process image using Pillow
        try:
            # Open image from stream
            img = Image.open(file.stream)

            # Convert to RGB (required for JPEG)
            if img.mode != "RGB":
                img = img.convert("RGB")

            # Compress to ensure size < 500KB without resizing dimensions
            output_buffer = io.BytesIO()
            quality = 95
            img.save(output_buffer, format="JPEG", quality=quality)

            while output_buffer.tell() > 500 * 1024 and quality > 10:
                output_buffer.seek(0)
                output_buffer.truncate()
                quality -= 5
                img.save(output_buffer, format="JPEG", quality=quality)

            # The slot is part of the filename because time.time() is
            # second-resolution: two images for one word saved in the same
            # second would otherwise collide and silently overwrite.
            timestamp = int(time.time())
            filename = f"img_{word_id}_{slot}_{timestamp}.jpg"

            # The bytes go in the same transaction as the words UPDATE below,
            # so a rejected upload (the 409 paths) leaves no stray image behind.
            cursor.execute(
                "INSERT INTO word_images (filename, mime_type, data) "
                "VALUES (%s, %s, %s) "
                "ON DUPLICATE KEY UPDATE mime_type = VALUES(mime_type), "
                "data = VALUES(data)",
                (filename, "image/jpeg", output_buffer.getvalue()),
            )

            # Replacing an occupied slot orphans the image it held. Remember
            # what every row of this word held, to clean up after the UPDATE.
            cursor.execute(
                "SELECT image_file, image_file_2 FROM words WHERE word = %s",
                (word_data["word"],),
            )
            previous_files = [
                f for row in cursor.fetchall() for f in (row["image_file"], row["image_file_2"])
            ]

            # slot has been validated to 1 or 2, so this is not user input.
            column = "image_file" if slot == 1 else "image_file_2"

            # The early guard above can go stale: another request may empty slot 1
            # while this one is still compressing. Re-assert the precondition in the
            # UPDATE itself so the invariant cannot be broken by interleaving.
            # Evaluated per row, so compaction holds on every row it touches.
            guard = (
                " AND image_file IS NOT NULL AND image_file != ''" if slot == 2 else ""
            )
            # An image belongs to the word, not to one of its categories, so
            # this writes every row sharing the word text - as removal, the
            # translation and the IPA already do.
            cursor.execute(
                f"UPDATE words SET {column} = %s WHERE word = %s{guard}",
                (filename, word_data["word"]),
            )

            if cursor.rowcount == 0:
                conn.rollback()  # discards the image bytes inserted above
                return jsonify(
                    {
                        "success": False,
                        "error": "Cannot fill slot 2 while slot 1 is empty",
                    }
                ), 409

            delete_unreferenced_image_blobs(cursor, previous_files)
            conn.commit()

            # Re-read after commit so the response is server truth, matching
            # delete_word_image(). Composing it from the pre-compression read
            # could report an image another request has since removed.
            cursor.execute(
                "SELECT image_file, image_file_2 FROM words WHERE id = %s", (word_id,)
            )
            updated = cursor.fetchone()
            image_file = updated["image_file"]
            image_file_2 = updated["image_file_2"]

            return jsonify(
                {
                    "success": True,
                    "message": "Image uploaded and processed",
                    "filename": filename,
                    "image_file": image_file,
                    "image_file_2": image_file_2,
                }
            )

        except Exception as e:
            report_api_error(e)
            return jsonify(
                {"success": False, "error": f"Image processing failed: {str(e)}"}
            ), 500

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/api/words/<int:word_id>/image/<int:slot>", methods=["DELETE"])
def delete_word_image(word_id, slot):
    """
    Remove one image slot from a word and restore the compaction invariant.

    Scope matches the existing shared-field behaviour of PUT /api/words/<id>:
    every row carrying the same word text is updated, exactly as translation
    and ipa already are.

    Returns both slot values after the change, so the client can re-render
    from server truth rather than computing compaction itself.
    """
    conn = None
    try:
        if slot not in VALID_IMAGE_SLOTS:
            return jsonify({"success": False, "error": "Invalid image slot"}), 400

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            "SELECT word, image_file, image_file_2 FROM words WHERE id = %s",
            (word_id,),
        )
        word_data = cursor.fetchone()

        if not word_data:
            return jsonify({"success": False, "error": "Word not found"}), 404

        # slot has been validated, so this key is not user input.
        column = "image_file" if slot == 1 else "image_file_2"
        if not word_data[column]:
            return jsonify({"success": False, "error": "No image in that slot"}), 404

        # Rows sharing the word text may hold different images, so gather
        # candidates from all of them before the UPDATE changes the slots.
        cursor.execute(
            "SELECT image_file, image_file_2 FROM words WHERE word = %s",
            (word_data["word"],),
        )
        previous_files = [
            f for row in cursor.fetchall() for f in (row["image_file"], row["image_file_2"])
        ]

        cursor.execute(build_image_removal_sql(slot), (word_data["word"],))
        # Drop the bytes nothing points at any more, in the same transaction.
        delete_unreferenced_image_blobs(cursor, previous_files)
        conn.commit()

        cursor.execute(
            "SELECT image_file, image_file_2 FROM words WHERE id = %s", (word_id,)
        )
        updated = cursor.fetchone()

        return jsonify(
            {
                "success": True,
                "image_file": updated["image_file"],
                "image_file_2": updated["image_file_2"],
            }
        )

    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


def create_app():
    """
    Application factory function

    Returns:
        Configured Flask application instance
    """
    Config.init_app(app)
    init_db_pool()
    ensure_image_file_column()
    ensure_image_file_2_column()
    ensure_word_images_table()
    ensure_app_settings_table()
    ensure_ipa_column()
    ensure_quiz_schedule_schema()
    return app


@app.route("/api/quiz/stats", methods=["GET"])
def get_quiz_stats():
    """
    Get quiz stats for the last 7 days.
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        query = """
            SELECT date, quiz_score 
            FROM daily_study_log 
            ORDER BY date DESC 
            LIMIT 7
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        
        # Sort back to ascending for chart
        rows.sort(key=lambda x: x['date'])
        
        # Format dates as strings
        stats = []
        for row in rows:
            stats.append({
                "date": row['date'].strftime("%Y-%m-%d"),
                "score": row['quiz_score']
            })
            
        return jsonify({"success": True, "stats": stats})
        
    except Exception as e:
        report_api_error(e)
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


def ensure_daily_score_column():
    """
    Ensure quiz_score column exists in daily_study_log table
    """
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Check if column exists
        cursor.execute("SHOW COLUMNS FROM daily_study_log LIKE 'quiz_score'")
        if not cursor.fetchone():
            print("  + Adding quiz_score column to daily_study_log...")
            cursor.execute(
                "ALTER TABLE daily_study_log ADD COLUMN quiz_score INT DEFAULT 0"
            )
            conn.commit()
            print("[OK] Daily score column check completed")

    except Exception as e:
        print(f"[ERROR] Error checking daily score column: {e}")
    finally:
        if conn:
            conn.close()


# ============================================
# Main Execution
# ============================================

if __name__ == "__main__":
    # Create uploads directory if it doesn't exist
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Initialize database connection pool
    init_db_pool()
    ensure_word_history_table()
    ensure_image_file_column()
    ensure_image_file_2_column()
    ensure_word_images_table()
    ensure_app_settings_table()
    ensure_ipa_column()
    ensure_srs_columns()
    ensure_quiz_schedule_schema()
    ensure_daily_score_column()


    print(f"[START] Easy Vocab application starting on {platform.system()}...")

    # Run Flask development server
    print("\n" + "=" * 50)
    print("  Easy Vocab Vocabulary Web Application")
    print("=" * 50)
    print(f"  [URL] Server running on: http://localhost:5001")
    print(f"  [DB] Database: {app.config['DB_NAME']}")
    print(f"  [DEBUG] Debug mode: {app.config['DEBUG']}")
    print("=" * 50 + "\n")

    # The server listens on the network (for phone testing), so the debugger,
    # which can run code on this PC, stays off. Auto-reload still follows DEBUG.
    app.run(host="0.0.0.0", port=5001, debug=app.config["DEBUG"], use_debugger=False)
