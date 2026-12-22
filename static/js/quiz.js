/**
 * BKDict Quiz Application - Flashcard & Multiple Choice
 */

// Global state
let currentWord = null;
let currentMode = 'flashcard'; // 'flashcard' or 'quiz'
let quizChartInstance = null;
// Session length from the Settings page: 0 = no limit (the behaviour before it existed)
let sessionLimit = 0;
let sessionAnswered = 0;
// A multiple-choice question fetched ahead: the next one while the current one
// is answered, or, in flashcard mode, the first one for when the toggle is
// switched. {url, result} where result is a promise of {status, data}, or null
// if it failed
let prefetchedQuestion = null;

// Categories on the forgetting-curve schedule (utils/quiz_schedule.py)
const SCHEDULED_CATEGORIES = JSON.parse(document.body.dataset.scheduledCategories || '[]');
// A missed word comes back once after this many other words
const RETRY_AFTER_WORDS = 5;
// Missed words waiting to come back: {word, url, readyAt}
let retryQueue = [];
// Whether the word on screen is one of those, so its answer is only practice
let isRetry = false;
// Scheduled words answered on this page today, so none is asked again before
// its answer is saved
let answeredIds = new Set();
let answeredDay = '';
// Scheduled words Gemini gave no options for: passed over until the others are done
const skippedIds = new Set();
// The last answer being saved: a promise of the server's reply, or of null
let lastSubmission = Promise.resolve(null);
// How the word on screen was answered, or null while it is not. {result}, plus
// choice (the option picked), answerId (once saved) and changed (after "I was wrong")
let currentAnswer = null;

// The unfinished session, so leaving the page (Edit in Vocabulary, Exit Quiz,
// Settings, refresh) does not lose it. sessionStorage: for this tab only
const SESSION_KEY = 'bkdict-quiz-session';
// The category, mode and filter last chosen on this device
const PREFERENCES_KEY = 'bkdict-quiz-preferences';

// DOM Elements
const quizLoading = document.getElementById('quizLoading');
const quizError = document.getElementById('quizError');
const quizErrorText = document.getElementById('quizErrorText');
const quizEmpty = document.getElementById('quizEmpty');
const quizSessionDone = document.getElementById('quizSessionDone');
const quizSessionDoneText = document.getElementById('quizSessionDoneText');
const newSessionBtn = document.getElementById('newSessionBtn');
const quizCard = document.getElementById('quizCard');
const categorySelect = document.getElementById('categorySelect');
const modeToggle = document.getElementById('modeToggle');
const quizFilterSelect = document.getElementById('quizFilterSelect');

// Card Elements
const wordDisplay = document.getElementById('wordDisplay');
const sentencesDisplay = document.getElementById('sentencesDisplay');
const translationDisplay = document.getElementById('translationDisplay');
const actionButtons = document.getElementById('actionButtons');

// Areas
const flashcardArea = document.getElementById('flashcardArea');
const quizArea = document.getElementById('quizArea');
const choicesContainer = document.getElementById('choicesContainer');
const feedbackArea = document.getElementById('feedbackArea');
const chartContainer = document.getElementById('chartContainer');
const quizImageContainer = document.getElementById('quizImageContainer');
const quizImage = document.getElementById('quizImage');
const quizIpaDisplay = document.getElementById('quizIpaDisplay');

// Buttons
const rememberBtn = document.getElementById('rememberBtn');
const notRememberBtn = document.getElementById('notRememberBtn');
const nextBtn = document.getElementById('nextBtn');
const retryBtn = document.getElementById('retryBtn');
const editWordBtn = document.getElementById('editWordBtn');
const undoBtn = document.getElementById('undoBtn');

/**
 * Initialize quiz on page load
 */
document.addEventListener('DOMContentLoaded', async () => {
    // Initialize Theme. 'bkdict-theme' is the key the vocab page uses, so
    // dark mode is one setting shared by both pages.
    const savedTheme = localStorage.getItem('bkdict-theme') || 'light';
    if (savedTheme === 'dark') {
        document.body.classList.add('dark-mode');
    }

    // Theme Toggle
    const themeToggle = document.getElementById('themeToggle');
    if (themeToggle) {
        themeToggle.addEventListener('click', () => {
            document.body.classList.toggle('dark-mode');
            const newTheme = document.body.classList.contains('dark-mode') ? 'dark' : 'light';
            localStorage.setItem('bkdict-theme', newTheme);
            if (quizChartInstance) {
                quizChartInstance.options.scales.x.ticks.color = newTheme === 'dark' ? '#fff' : '#666';
                quizChartInstance.options.scales.y.ticks.color = newTheme === 'dark' ? '#fff' : '#666';
                quizChartInstance.update();
            }
        });
    }

    // A session's own choices come first: another tab may have changed the saved ones
    const session = readSavedSession();
    const choices = session || readStored(localStorage, PREFERENCES_KEY) || {};
    modeToggle.checked = choices.mode === 'quiz';
    applyMode();
    if (quizFilterSelect && choices.filter) {
        selectIfListed(quizFilterSelect, choices.filter);
    }

    // Mode Toggle
    modeToggle.addEventListener('change', () => {
        applyMode();
        saveChoices();
        // Reload word for new mode
        loadNextWord();
    });

    const categoriesLoaded = await loadCategories();
    if (choices.category) {
        // The list failed to load: keep the category rather than fall back to All
        if (!categoriesLoaded && choices.category !== 'All') {
            categorySelect.add(new Option(choices.category, choices.category));
        }
        selectIfListed(categorySelect, choices.category);
    }
    await loadQuizPreferences();
    if (!(session && await resumeSession(session))) loadNextWord();
    keepSessionOnLeave();

    // Event listeners
    rememberBtn.addEventListener('click', () => handleResult('remember'));
    notRememberBtn.addEventListener('click', () => handleResult('not_remember'));
    nextBtn.addEventListener('click', loadNextWord);
    undoBtn.addEventListener('click', undoRemember);
    retryBtn.addEventListener('click', loadNextWord);
    if (newSessionBtn) {
        newSessionBtn.addEventListener('click', () => {
            sessionAnswered = 0;
            loadNextWord();
        });
    }
    if (editWordBtn) {
        // Same tab, so Quiz Me there comes back to this session
        editWordBtn.addEventListener('click', async () => {
            if (!currentWord) return;
            const wordId = currentWord.id;
            editWordBtn.disabled = true;
            await lastSubmission; // its answer id is needed for "I was wrong" on return
            window.location.href = `/?word_id=${encodeURIComponent(wordId)}`;
        });
    }

    // Right arrow = "Next Word", only once the answer is revealed
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'ArrowRight' || e.repeat) return;
        if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
        if (e.target.closest('select, input, textarea')) return;
        if (nextBtn.style.display === 'none' || nextBtn.disabled) return;
        e.preventDefault();
        loadNextWord();
    });

    document.addEventListener('visibilitychange', dropQuestionFetchedAhead);

    // Category change listener
    categorySelect.addEventListener('change', () => {
        saveChoices();
        loadNextWord();
    });

    // Quiz Filter Dropdown
    if (quizFilterSelect) {
        quizFilterSelect.addEventListener('change', () => {
            saveChoices();
            loadNextWord();
        });
    }
});

/** Show the flashcard or multiple-choice layout, as the toggle is set */
function applyMode() {
    currentMode = modeToggle.checked ? 'quiz' : 'flashcard';
    if (currentMode === 'quiz') {
        flashcardArea.style.display = 'none';
        quizArea.style.display = 'block';
        chartContainer.style.display = 'block';
        loadQuizStats();
    } else {
        flashcardArea.style.display = 'block';
        quizArea.style.display = 'none';
        chartContainer.style.display = 'none';
    }
}

/** Select a value, unless it is no longer in the list (e.g. a renamed category) */
function selectIfListed(select, value) {
    if ([...select.options].some(option => option.value === value)) select.value = value;
}

/** Parsed JSON from localStorage or sessionStorage, or null */
function readStored(storage, key) {
    try {
        return JSON.parse(storage.getItem(key));
    } catch (error) {
        console.error('Could not read the saved quiz state:', error);
        return null;
    }
}

function store(storage, key, value) {
    try {
        storage.setItem(key, JSON.stringify(value));
    } catch (error) {
        console.error('Could not save the quiz state:', error);
    }
}

function currentChoices() {
    return {
        category: categorySelect.value,
        mode: currentMode,
        filter: quizFilterSelect ? quizFilterSelect.value : 'none'
    };
}

function saveChoices() {
    store(localStorage, PREFERENCES_KEY, currentChoices());
}

/** The session left earlier today in this tab, or null; a new day starts afresh */
function readSavedSession() {
    const session = readStored(sessionStorage, SESSION_KEY);
    return session && session.day === new Date().toDateString() ? session : null;
}

function saveSession() {
    // Coming back after "Session complete" starts another one
    const finished = quizSessionDone.style.display === 'block';
    store(sessionStorage, SESSION_KEY, {
        ...currentChoices(),
        answeredIds: [...idsAnsweredToday()],
        day: answeredDay,
        word: currentWord,
        answer: currentAnswer,
        isRetry,
        retryQueue,
        sessionAnswered: finished ? 0 : sessionAnswered
    });
}

/** Save the session whenever the page is left or hidden (phones may close a hidden tab) */
function keepSessionOnLeave() {
    let outdated = false;
    const save = () => {
        if (!outdated) saveSession();
    };
    window.addEventListener('pagehide', save);
    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') save();
    });
    // The browser's Back button can show this page as it was when left, missing
    // later answers and edits. Reload it from the saved session instead.
    window.addEventListener('pageshow', (e) => {
        if (!e.persisted) return;
        outdated = true;
        window.location.reload();
    });
}

/**
 * Continue a saved session, showing its word as it was left with any edits
 * made since.
 *
 * @returns {Promise<boolean>} false if there is no word to show again
 */
async function resumeSession(session) {
    answeredDay = session.day;
    answeredIds = new Set(session.answeredIds);
    retryQueue = session.retryQueue;
    sessionAnswered = session.sessionAnswered;

    const { word, answer } = session;
    // The category may have been renamed or emptied meanwhile
    if (!word || categorySelect.value !== session.category) return false;
    if (!await refreshWord(word)) return false;

    currentWord = word;
    isRetry = session.isRetry;
    resetCard();
    displayWord(word);
    if (answer) {
        currentAnswer = answer;
        lastSubmission = Promise.resolve({ answer_id: answer.answerId });
        if (currentMode === 'quiz') {
            showChoiceResult();
        } else {
            showFlashcardAnswer();
            // Without its id the answer can't be changed
            if (!answer.answerId) undoBtn.style.display = 'none';
        }
    }
    prefetchToggleQuestion();
    prefetchNextQuestion(nextWordUrl());
    return true;
}

/**
 * Load categories for dropdown
 *
 * @returns {Promise<boolean>} whether the list was loaded
 */
async function loadCategories() {
    try {
        const response = await fetch('/api/categories');
        const data = await response.json();

        if (data.success && data.categories) {
            while (categorySelect.options.length > 1) {
                categorySelect.remove(1);
            }

            // Empty categories stay listed on the vocab page, but a quiz on
            // them has nothing to ask, so they are left out here.
            data.categories.filter(cat => cat.word_count > 0).forEach(cat => {
                const option = document.createElement('option');
                option.value = cat.name;
                option.textContent = `${cat.name} (${cat.word_count})`;
                categorySelect.appendChild(option);
            });
            return true;
        }
    } catch (error) {
        console.error('Error loading categories:', error);
    }
    return false;
}

/**
 * Read the quiz session length from the saved settings. Any failure leaves
 * it at 0 (no limit), so the quiz works exactly as before.
 */
async function loadQuizPreferences() {
    try {
        const response = await fetch('/api/settings');
        const data = await response.json();
        if (data.success && Number.isInteger(data.settings.quiz_session_size)) {
            sessionLimit = data.settings.quiz_session_size;
        }
    } catch (error) {
        console.error('Could not load quiz settings:', error);
    }
}

/**
 * Show the end-of-session card
 */
function showSessionDone() {
    currentWord = null;
    quizLoading.style.display = 'none';
    quizError.style.display = 'none';
    quizEmpty.style.display = 'none';
    quizCard.style.display = 'none';
    quizSessionDoneText.textContent = `You reviewed ${sessionAnswered} words this session.`;
    quizSessionDone.style.display = 'block';
}

/** URL of the request for the next word, from the current category and filter and the given mode */
function nextWordUrl(mode = currentMode) {
    const category = categorySelect.value;
    const filter = quizFilterSelect ? quizFilterSelect.value : 'none';
    return `/api/quiz/next-word?category=${encodeURIComponent(category)}&mode=${mode}&filter=${filter}`;
}

function isScheduledCategory() {
    return SCHEDULED_CATEGORIES.includes(categorySelect.value);
}

/** Ids of the scheduled words answered today; a page left open overnight starts afresh */
function idsAnsweredToday() {
    const day = new Date().toDateString();
    if (day !== answeredDay) {
        answeredDay = day;
        answeredIds = new Set();
    }
    return answeredIds;
}

/**
 * Fetch one question: {status, data}. In a scheduled category the request also
 * names the words not to ask: those answered today, onScreenId (the word being
 * answered now) and, for multiple choice, those without options.
 */
async function fetchQuestion(url, onScreenId = null) {
    if (isScheduledCategory()) {
        const ids = new Set(idsAnsweredToday());
        if (onScreenId !== null) ids.add(onScreenId);
        if (ids.size > 0) url += `&exclude=${[...ids].join(',')}`;
        if (skippedIds.size > 0) url += `&skip=${[...skippedIds].join(',')}`;
    }
    const scheduled = isScheduledCategory();
    const response = await fetch(url);
    const data = await response.json();
    // The schedule would pick the same word again, so Retry must pass it over
    if (scheduled && response.status === 503 && data.word_id) skippedIds.add(data.word_id);
    return { status: response.status, data };
}

/**
 * Multiple-choice mode: start fetching the next question now, while this one
 * is being answered, so Gemini writing its wrong options does not make the
 * next question wait. Not done in flashcard mode, where the next word depends
 * on how this one is answered, nor for the last question of a session.
 */
function prefetchNextQuestion(url) {
    if (currentMode !== 'quiz') return;
    if (sessionLimit > 0 && sessionAnswered + 1 >= sessionLimit) return;
    // Still there when a missed word was shown instead of it
    if (prefetchedQuestion && prefetchedQuestion.url === url) return;
    // A failed prefetch is not an error: the question is requested again on Next
    const result = fetchQuestion(url, currentWord.id).catch(() => null);
    prefetchedQuestion = { url, result };
}

/**
 * Flashcard mode: fetch the first multiple-choice question for the current
 * category and filter in the background, so switching the toggle shows it at
 * once instead of waiting about a second for Gemini. Called on every flashcard
 * load; it fetches again only when the category or filter changed. Not done
 * once the session is finished.
 */
function prefetchToggleQuestion() {
    if (currentMode !== 'flashcard') return;
    if (sessionLimit > 0 && sessionAnswered >= sessionLimit) return;
    // On a schedule every flashcard answer changes which question comes next, so
    // one would be fetched per card for nothing. The switch then takes a second.
    if (isScheduledCategory() && idsAnsweredToday().size > 0) return;
    const url = nextWordUrl('quiz');
    if (prefetchedQuestion && prefetchedQuestion.url === url) return;
    // A failed prefetch is not an error: the question is requested again on the switch
    const result = fetchQuestion(url).catch(() => null);
    prefetchedQuestion = { url, result };
}

/**
 * Coming back to this tab (for example after an edit in another one): a question fetched
 * ahead may show a meaning changed meanwhile, so it is dropped. In flashcard
 * mode a fresh one is fetched for the toggle; in multiple-choice mode the
 * next question is fetched again when Next is clicked.
 */
function dropQuestionFetchedAhead() {
    if (document.visibilityState !== 'visible' || !prefetchedQuestion) return;
    prefetchedQuestion = null;
    prefetchToggleQuestion();
}

/** Have a missed word come back later in this session (scheduled categories only) */
function queueRetry(word, url) {
    retryQueue.push({ word, url, readyAt: idsAnsweredToday().size + RETRY_AFTER_WORDS });
}

/**
 * Show a missed word again. Its options are reused in a new order, so
 * no new ones are generated.
 *
 * @param {string} url - only words missed in this category, mode and filter
 * @param {boolean} nothingElse - true when no other word is left to wait for
 * @returns {Promise<boolean>} false if there is no word to show yet
 */
async function showMissedWord(url, nothingElse) {
    const index = retryQueue.findIndex(item =>
        item.url === url && (nothingElse || idsAnsweredToday().size >= item.readyAt));
    if (index === -1) return false;
    const missed = retryQueue[index];
    const { word } = missed;
    showLoading();
    resetCard();
    // The first answer must be saved before this one, or this one would count
    await lastSubmission;
    await refreshWord(word);
    if (word.options) shuffle(word.options);
    // Only now, so leaving the page while it loads does not lose the word
    retryQueue = retryQueue.filter(item => item !== missed);
    currentWord = word;
    currentAnswer = null;
    isRetry = true;
    displayWord(word);
    return true;
}

/**
 * Pick up edits made since the word was fetched; on failure it stays as it was
 *
 * @returns {Promise<boolean>} false if the word has been deleted
 */
async function refreshWord(word) {
    try {
        const response = await fetch(`/api/words/${word.id}`);
        if (response.status === 404) return false;
        const data = await response.json();
        if (!data.success) return true;
        if (word.options) {
            word.options = word.options.map(option =>
                option === word.translation ? data.word.translation : option);
        }
        Object.assign(word, data.word);
    } catch (error) {
        console.error('Could not refresh the word:', error);
    }
    return true;
}

function shuffle(items) {
    for (let i = items.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [items[i], items[j]] = [items[j], items[i]];
    }
}

/**
 * Load the next word for review
 */
async function loadNextWord() {
    try {
        const sessionOver = sessionLimit > 0 && sessionAnswered >= sessionLimit;
        if (await showMissedWord(nextWordUrl(), sessionOver)) return;
        if (sessionOver) {
            showSessionDone();
            return;
        }
        showLoading();
        resetCard();

        const url = nextWordUrl();
        // Use the question fetched in the background while the last one was
        // being answered, if the category, filter and mode are unchanged.
        const early = prefetchedQuestion && prefetchedQuestion.url === url ? prefetchedQuestion.result : null;
        // A question for another URL is kept: in flashcard mode it is the one
        // waiting for the toggle, and a flashcard click must not throw it away.
        if (early) prefetchedQuestion = null;
        prefetchToggleQuestion();
        let result = early ? await early : null;
        // A prefetch that failed (network error, 500, 503 from Gemini) is not
        // shown as an error: ask again, as every Next click did before prefetching.
        if (!result || !(result.status === 404 || result.data.success)) {
            result = await fetchQuestion(url);
        }
        // Nothing else is left: give the words passed over another try
        if (result.status === 404 && currentMode === 'quiz' && skippedIds.size > 0) {
            skippedIds.clear();
            result = await fetchQuestion(url);
        }
        const { status, data } = result;

        if (status === 404) {
            if (await showMissedWord(url, true)) return;
            showEmpty(data.reason === 'daily_done');
            return;
        }

        if (!data.success) {
            showError(data.error || 'Failed to load word');
            return;
        }

        currentWord = data.word;
        currentAnswer = null;
        isRetry = false;
        displayWord(currentWord);
        prefetchNextQuestion(url);

    } catch (error) {
        console.error('Error loading word:', error);
        showError('Network error. Please try again.');
    }
}

/**
 * Display the word on the card
 */
function displayWord(word) {
    quizLoading.style.display = 'none';
    quizError.style.display = 'none';
    quizEmpty.style.display = 'none';
    quizCard.style.display = 'flex';

    wordDisplay.textContent = word.word;

    // sentences
    if (word.example_sentence) {
        // One <p> per line, set as text: sentences are typed in or written by
        // Gemini, so they must never be parsed as HTML.
        sentencesDisplay.replaceChildren(...word.example_sentence.split('\n').map(sentence => {
            const p = document.createElement('p');
            p.textContent = sentence;
            return p;
        }));
    } else {
        sentencesDisplay.innerHTML = '<p><em>No example sentence available.</em></p>';
    }

    // The sentences could give the meaning away, so they wait for the answer
    // (handleResult, handleChoiceSelection)
    sentencesDisplay.style.display = 'none';

    if (currentMode === 'flashcard') {
        translationDisplay.textContent = word.translation;
    } else {
        // Quiz Mode: Render Choices
        renderChoices(word.options);
    }
}

/**
 * Render Multiple Choice Options
 */
function renderChoices(options) {
    choicesContainer.innerHTML = '';
    
    if (!options || options.length === 0) {
        choicesContainer.innerHTML = '<p>Error: No options available.</p>';
        return;
    }

    options.forEach(optionText => {
        const btn = document.createElement('button');
        btn.className = 'quiz-choice-btn';
        btn.textContent = optionText;
        btn.onclick = () => handleChoiceSelection(optionText);
        choicesContainer.appendChild(btn);
    });
}

/**
 * Handle Choice Selection (Quiz Mode)
 */
function handleChoiceSelection(selectedText) {
    const result = selectedText === currentWord.translation ? 'correct' : 'incorrect';
    currentAnswer = { result, choice: selectedText };
    showChoiceResult();
    // Only 'correct' scores
    submitResult(result);
}

/**
 * Mark the picked option and the correct one, and reveal the rest of the card
 */
function showChoiceResult() {
    const isCorrect = currentAnswer.result === 'correct';

    choicesContainer.querySelectorAll('button').forEach(b => {
        b.disabled = true;
        if (b.textContent === currentWord.translation) {
            b.classList.add('correct');
        } else if (b.textContent === currentAnswer.choice) {
            b.classList.add('incorrect');
        }
    });

    if (isCorrect) {
        feedbackArea.textContent = isRetry ? "Correct!" : "Correct! +1 Mark";
        feedbackArea.style.color = "#10b981";
    } else {
        feedbackArea.textContent = `Incorrect. The correct answer is: ${currentWord.translation}`;
        feedbackArea.style.color = "#ef4444";
    }

    sentencesDisplay.style.display = '';
    feedbackArea.style.display = 'block';
    nextBtn.style.display = 'block';
    nextBtn.focus();
    showWordImage();
    showIpa();
}

/**
 * Handle user result (Flashcard Mode)
 */
async function handleResult(result) {
    if (!currentWord) return;
    try {
        // Optimistic UI update: shown before the answer is saved
        currentAnswer = { result };
        showFlashcardAnswer();

        await submitResult(result);

    } catch (error) {
        console.error('Error saving result:', error);
    }
}

/**
 * Show example sentences and translation, and "I was wrong" after Remember
 */
function showFlashcardAnswer() {
    sentencesDisplay.style.display = '';
    translationDisplay.style.display = 'block';
    actionButtons.style.display = 'none';
    nextBtn.style.display = 'block';
    nextBtn.focus();
    showWordImage();
    showIpa();
    if (currentAnswer.result === 'remember' && !isRetry) {
        undoBtn.disabled = false;
        undoBtn.style.display = 'block';
    }
    if (currentAnswer.changed) showAnswerChanged();
}

function showAnswerChanged() {
    feedbackArea.textContent = 'Changed to Not Remember.';
    feedbackArea.style.color = '';
    feedbackArea.style.display = 'block';
}

/**
 * "I was wrong": change the Remember just clicked to Not Remember
 */
async function undoRemember() {
    const word = currentWord;
    const url = nextWordUrl();
    const scheduled = isScheduledCategory();
    undoBtn.disabled = true;
    nextBtn.disabled = true; // the change decides whether the word comes back
    editWordBtn.disabled = true; // leaving now could lose the change
    let changed = false;
    try {
        const saved = await lastSubmission;
        if (saved && saved.answer_id) {
            const response = await fetch('/api/quiz/undo', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ answer_id: saved.answer_id })
            });
            changed = (await response.json()).success;
        }
    } catch (error) {
        console.error('Error changing the answer:', error);
    }
    nextBtn.disabled = false;
    editWordBtn.disabled = false;
    if (changed && scheduled) queueRetry(word, url);
    if (currentWord !== word) return;

    undoBtn.disabled = false;
    if (changed) {
        currentAnswer = { result: 'not_remember', changed: true };
        showAnswerChanged();
        undoBtn.style.display = 'none';
    } else {
        feedbackArea.textContent = "Couldn't change the answer. Please try again.";
        feedbackArea.style.color = '#ef4444';
        feedbackArea.style.display = 'block';
    }
    nextBtn.focus();
}

/**
 * Submit result to API
 */
function submitResult(result) {
    if (!isRetry) {
        sessionAnswered++;
        if (isScheduledCategory()) {
            idsAnsweredToday().add(currentWord.id);
            // The question waiting for the toggle was chosen before this answer
            if (currentMode === 'flashcard') prefetchedQuestion = null;
            if (result === 'not_remember' || result === 'incorrect') {
                queueRetry(currentWord, nextWordUrl());
            }
        }
    }
    const answer = currentAnswer;
    lastSubmission = sendResult(result).then(data => {
        if (data && data.answer_id) answer.answerId = data.answer_id;
        return data;
    });
    return lastSubmission;
}

/** Save an answer; resolves to the server's reply, or null if it was not saved */
async function sendResult(result) {
    const mode = currentMode;
    try {
        const response = await fetch('/api/quiz/result', {
            method: 'POST',
            keepalive: true, // still sent if the page is left right after answering
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                word_id: currentWord.id,
                result: result,
                mode: mode,
                category: categorySelect.value
            })
        });

        const data = await response.json();
        if (!data.success) {
            console.error('Failed to save result:', data.error);
            return null;
        }
        if (mode === 'quiz' && result === 'correct') {
            // Update chart if we got a point
            loadQuizStats();
        }
        return data;
    } catch (error) {
        console.error('Error submitting result:', error);
        return null;
    }
}

/**
 * Reset card state for next word
 */
function resetCard() {
    translationDisplay.style.display = 'none';
    actionButtons.style.display = 'flex';
    nextBtn.style.display = 'none';
    undoBtn.style.display = 'none';
    feedbackArea.style.display = 'none';
    wordDisplay.textContent = '';
    sentencesDisplay.innerHTML = '';
    translationDisplay.textContent = '';
    choicesContainer.innerHTML = '';
    
    if (quizImageContainer) {
        quizImageContainer.style.display = 'none';
        quizImage.src = '';
    }

    if (quizIpaDisplay) {
        quizIpaDisplay.style.display = 'none';
        quizIpaDisplay.textContent = '';
    }
}

/**
 * Show word image if available
 */
function showWordImage() {
    if (currentWord && currentWord.image_file && quizImageContainer && quizImage) {
        quizImage.src = `/api/word-image/${encodeURIComponent(currentWord.image_file)}`;
        quizImageContainer.style.display = 'block';
        // Smooth scroll to the next button to ensure it and the image are visible
        nextBtn.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
}

/**
 * Show IPA pronunciation if available for the current word
 */
function showIpa() {
    if (currentWord && currentWord.ipa && currentWord.ipa.trim() && quizIpaDisplay) {
        quizIpaDisplay.textContent = currentWord.ipa.trim();
        quizIpaDisplay.style.display = 'inline-block';
    }
}

/**
 * Show loading state
 */
function showLoading() {
    // Leaving now must not save the previous word under a newly chosen category or mode
    currentWord = null;
    if (quizSessionDone) quizSessionDone.style.display = 'none';
    quizLoading.style.display = 'block';
    quizError.style.display = 'none';
    quizEmpty.style.display = 'none';
    quizCard.style.display = 'none';
}

/**
 * Show error state
 */
function showError(message) {
    quizLoading.style.display = 'none';
    quizError.style.display = 'block';
    quizEmpty.style.display = 'none';
    quizCard.style.display = 'none';
    quizErrorText.textContent = message;
}

/**
 * Show empty state (no more words)
 *
 * @param {boolean} dailyDone - true when a scheduled category is finished for today
 */
function showEmpty(dailyDone = false) {
    document.getElementById('quizEmptyNone').style.display = dailyDone ? 'none' : 'block';
    document.getElementById('quizEmptyDaily').style.display = dailyDone ? 'block' : 'none';
    quizLoading.style.display = 'none';
    quizError.style.display = 'none';
    quizEmpty.style.display = 'block';
    quizCard.style.display = 'none';
}

/**
 * Load and Render Chart
 */
async function loadQuizStats() {
    try {
        const response = await fetch('/api/quiz/stats');
        const data = await response.json();
        
        if (data.success && data.stats) {
            renderChart(data.stats);
        }
    } catch (error) {
        console.error("Error loading stats", error);
    }
}

function renderChart(stats) {
    const ctx = document.getElementById('quizChart').getContext('2d');
    
    // Destroy previous instance if exists
    if (quizChartInstance) {
        quizChartInstance.destroy();
    }
    
    const labels = stats.map(s => s.date);
    const values = stats.map(s => s.score);

    // Detect theme
    const isDark = document.body.classList.contains('dark-mode');
    const textColor = isDark ? '#fff' : '#666';

    quizChartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Daily Marks',
                data: values,
                backgroundColor: 'rgba(54, 162, 235, 0.6)',
                borderColor: 'rgba(54, 162, 235, 1)',
                borderWidth: 1
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: { color: textColor, precision: 0 },
                    grid: { color: isDark ? 'rgba(255,255,255,0.1)' : 'rgba(0,0,0,0.1)' }
                },
                x: {
                    ticks: { color: textColor },
                    grid: { display: false }
                }
            },
            plugins: {
                legend: { labels: { color: textColor } }
            }
        }
    });
}
