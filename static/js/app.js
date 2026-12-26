/**
 * BKDict Vocabulary App - Frontend JavaScript
 * Handles all client-side interactions, API calls, and UI updates
 */

// ============================================
// Global State Management
// ============================================
const AppState = {
    currentCategory: null,
    currentIndex: 0,
    currentWord: null,
    totalInCategory: 0,
    currentSortBy: 'updated_at',  // Default sort by recent edits
    isEditingTranslation: false,
    isEditingSample: false,
    isEditingWord: false,
    ipaPending: new Set(), // ids of words whose IPA is being generated
    categories: [], // Store categories globally
    wordHistory: [],  // Store modification history for current word
    dailyProgress: 0,  // Daily activity counter (resets at midnight)
    dailyTarget: 100,  // Daily goal; replaced by the saved setting from /api/daily-count
    dailyDataLoaded: false,  // True once the daily count and word debt have been read
    countedWordIds: new Set(),  // Track which words were counted today (max 1 per word per day)
    totalDebt: 0,
    debtBreakdown: [],
    currentLocalFilePath: null
};

// ============================================
// DOM Elements (cached for performance)
// ============================================
const Elements = {
    // Category selection
    categorySelect: null,
    categoryInfo: null,
    deleteCategoryBtn: null,
    sortSelect: null,

    // Word card
    wordCard: null,
    wordDisplay: null,
    wordEdit: null,
    wordInput: null,
    editWordBtn: null,
    saveWordBtn: null,
    cancelWordBtn: null,
    positionInfo: null,
    reviewCounter: null,
    reviewCount: null,

    // Word actions
    changeCategorySelect: null,
    moveCategoryBtn: null,
    addCategoryBtn: null,
    deleteWordBtn: null,

    // Delete Word Modal
    deleteWordModal: null,
    deleteWordMessage: null,
    deleteCategoryList: null,
    closeDeleteWordBtn: null,
    cancelDeleteWordBtn: null,
    confirmDeleteWordBtn: null,

    wordCategories: null,

    // Toast
    toast: null,

    // Notice popup (showError)
    noticePopup: null,
    noticeText: null,
    noticeOkBtn: null,

    // Translation elements
    translationDisplay: null,
    translationEdit: null,
    translationInput: null,
    saveTransBtn: null,
    cancelTransBtn: null,
    generateTransBtn: null,

    // Sample sentence elements (simplified)
    sampleDisplay: null,
    sampleEdit: null,
    sampleInput: null,
    saveSampleBtn: null,
    cancelSampleBtn: null,
    generateSampleBtn: null,

    // Navigation
    prevBtn: null,
    nextBtn: null,

    // Import section
    importBtn: null,
    importPanel: null,
    browseFileBtn: null,
    selectedFilePath: null,
    uploadBtn: null,
    cancelUploadBtn: null,
    uploadStatus: null,

    // Add Word Modal
    addWordBtn: null,
    addWordModal: null,
    closeModalBtn: null,
    cancelModalBtn: null,
    submitWordBtn: null,
    newWord: null,
    newTranslation: null,
    newCategory: null,
    newSample: null,
    generateNewSampleBtn: null,
    generateNewTransBtn: null,
    addWordStatus: null,

    // Search
    searchInput: null,
    searchBtn: null,
    clearSearchBtn: null,
    searchResults: null,
    searchResultsCount: null,
    searchResultsList: null,

    // History
    historySelect: null,

    // Daily Counter
    dailyCounter: null,

    // Word Debt
    wordDebtBtn: null,
    wordDebtDropdown: null,

    // Messages
    welcomeMessage: null,
    loadingIndicator: null,
    errorMessage: null,
    errorText: null,

    // Theme Toggle
    themeToggle: null,

    // GUI Theme Switcher
    themeSwitcher: null,

    // Header Controls (theme switcher + dark mode toggle)
    headerControls: null,

    // Image Feature
    wordImageBtn: null,
    // Selection Modal
    imageSelectionModal: null,
    closeImageSelectionBtn: null,
    cancelImageSelectionBtn: null,
    imageList: null,
    // Display Modal
    imageDisplayModal: null,
    closeImageDisplayBtn: null,
    closeImageDisplayFooterBtn: null,
    imageScrollPane: null,
    addAnotherImageBtn: null,
    imageDisplayTitle: null,

    // Add Word Image Attachment
    attachScreenshotBtn: null,
    generateScreenshotBtn: null,
    removeScreenshotBtn: null
};

// ============================================
// Initialization
// ============================================
document.addEventListener('DOMContentLoaded', function () {
    console.log('🚀 Easy Vocab Application Initializing...');

    // Cache DOM elements
    cacheDOMElements();

    // Setup event listeners
    setupEventListeners();

    // Initialize theme from localStorage
    initializeTheme();

    // Initialize GUI theme from localStorage
    initializeGuiTheme();

    // The daily count and word debt load with the first word (loadDailyData),
    // since the welcome page doesn't show them
    scheduleMidnightReset();

    // Load categories, then jump straight to a word if we were sent here
    // from the quiz page's "Edit in Vocabulary" button (?word_id=123)
    loadCategories().then(() => applyWordIdFromUrl());

    console.log('✅ Initialization complete');
});

/**
 * Initialize theme from localStorage
 */
function initializeTheme() {
    const savedTheme = localStorage.getItem('bkdict-theme');
    if (savedTheme === 'dark') {
        document.body.classList.add('dark-mode');
    }
    console.log(`🎨 Theme initialized: ${savedTheme || 'light'}`);
}

/**
 * Toggle between light and dark mode
 */
function toggleTheme() {
    const isDark = document.body.classList.toggle('dark-mode');
    localStorage.setItem('bkdict-theme', isDark ? 'dark' : 'light');
    console.log(`🌓 Theme switched to: ${isDark ? 'dark' : 'light'}`);
}

/**
 * Initialize GUI theme from localStorage
 */
function initializeGuiTheme() {
    const savedGuiTheme = localStorage.getItem('bkdict-gui-theme') || 'default';
    applyGuiTheme(savedGuiTheme);
    if (Elements.themeSwitcher) {
        Elements.themeSwitcher.value = savedGuiTheme;
    }
    console.log(`🎨 GUI theme initialized: ${savedGuiTheme}`);
}

/**
 * Switch GUI theme and persist selection
 */
function switchGuiTheme(themeName) {
    applyGuiTheme(themeName);
    localStorage.setItem('bkdict-gui-theme', themeName);
    console.log(`🎨 GUI theme switched to: ${themeName}`);
}

/**
 * Apply a GUI theme by setting the theme stylesheet href
 */
function applyGuiTheme(themeName) {
    const themeLink = document.getElementById('themeStylesheet');
    if (!themeLink) return;

    if (themeName === 'default') {
        themeLink.href = '';
    } else {
        // ?v=<content hash> from the page lets the file be cached for a long
        // time and still refresh when it is edited. No hash, no ?v=.
        let version = '';
        try {
            version = (JSON.parse(themeLink.dataset.versions || '{}'))[themeName] || '';
        } catch (error) {
            version = '';
        }
        const query = version ? `?v=${version}` : '';
        themeLink.href = `/static/css/themes/theme-${themeName}.css${query}`;
    }
}

/**
 * Cache all DOM elements for efficient access
 */
function cacheDOMElements() {
    // Category
    Elements.categorySelect = document.getElementById('categorySelect');
    Elements.categoryInfo = document.getElementById('categoryInfo');
    Elements.deleteCategoryBtn = document.getElementById('deleteCategoryBtn');
    Elements.sortSelect = document.getElementById('sortSelect');

    // Word card
    Elements.wordCard = document.getElementById('wordCard');
    Elements.wordDisplay = document.getElementById('wordDisplay');
    Elements.wordEdit = document.getElementById('wordEdit');
    Elements.wordInput = document.getElementById('wordInput');
    Elements.editWordBtn = document.getElementById('editWordBtn');
    Elements.saveWordBtn = document.getElementById('saveWordBtn');
    Elements.cancelWordBtn = document.getElementById('cancelWordBtn');
    Elements.positionInfo = document.getElementById('positionInfo');
    Elements.reviewCounter = document.getElementById('reviewCounter');
    Elements.reviewCount = document.getElementById('reviewCount');

    // Word actions
    Elements.changeCategorySelect = document.getElementById('changeCategorySelect');
    Elements.moveCategoryBtn = document.getElementById('moveCategoryBtn');
    Elements.addCategoryBtn = document.getElementById('addCategoryBtn');
    Elements.deleteWordBtn = document.getElementById('deleteWordBtn');

    Elements.wordCategories = document.getElementById('wordCategories');

    // Toast
    Elements.toast = document.getElementById('toast');

    // Notice popup (showError)
    Elements.noticePopup = document.getElementById('noticePopup');
    Elements.noticeText = document.getElementById('noticeText');
    Elements.noticeOkBtn = document.getElementById('noticeOkBtn');

    // Translation
    Elements.translationDisplay = document.getElementById('translationDisplay');
    Elements.translationEdit = document.getElementById('translationEdit');
    Elements.translationInput = document.getElementById('translationInput');
    Elements.saveTransBtn = document.getElementById('saveTransBtn');
    Elements.cancelTransBtn = document.getElementById('cancelTransBtn');
    Elements.generateTransBtn = document.getElementById('generateTransBtn');

    // Sample (simplified - single textarea)
    Elements.sampleDisplay = document.getElementById('sampleDisplay');
    Elements.sampleEdit = document.getElementById('sampleEdit');
    Elements.sampleInput = document.getElementById('sampleInput');
    Elements.saveSampleBtn = document.getElementById('saveSampleBtn');
    Elements.cancelSampleBtn = document.getElementById('cancelSampleBtn');
    Elements.generateSampleBtn = document.getElementById('generateSampleBtn');

    // Navigation
    Elements.prevBtn = document.getElementById('prevBtn');
    Elements.nextBtn = document.getElementById('nextBtn');

    // Import
    Elements.importBtn = document.getElementById('importBtn');
    Elements.importPanel = document.getElementById('importPanel');
    Elements.browseFileBtn = document.getElementById('browseFileBtn');
    Elements.selectedFilePath = document.getElementById('selectedFilePath');
    Elements.uploadBtn = document.getElementById('uploadBtn');
    Elements.cancelUploadBtn = document.getElementById('cancelUploadBtn');
    Elements.uploadStatus = document.getElementById('uploadStatus');

    // Add Word Modal
    Elements.addWordBtn = document.getElementById('addWordBtn');
    Elements.addWordModal = document.getElementById('addWordModal');
    Elements.closeModalBtn = document.getElementById('closeModalBtn');
    Elements.cancelModalBtn = document.getElementById('cancelModalBtn');
    Elements.submitWordBtn = document.getElementById('submitWordBtn');
    Elements.newWord = document.getElementById('newWord');
    Elements.newTranslation = document.getElementById('newTranslation');
    Elements.newCategory = document.getElementById('newCategory');
    Elements.newCategoryInput = document.getElementById('newCategoryInput');
    Elements.toggleCategoryBtn = document.getElementById('toggleCategoryBtn');
    Elements.newSample = document.getElementById('newSample');
    Elements.generateNewSampleBtn = document.getElementById('generateNewSampleBtn');
    Elements.generateNewTransBtn = document.getElementById('generateNewTransBtn');
    Elements.addWordStatus = document.getElementById('addWordStatus');

    // Search
    Elements.searchInput = document.getElementById('searchInput');
    Elements.searchBtn = document.getElementById('searchBtn');
    Elements.clearSearchBtn = document.getElementById('clearSearchBtn');

    // IPA Elements
    Elements.ipaWordBtn = document.getElementById('ipaWordBtn');
    Elements.ipaEditDropdown = document.getElementById('ipaEditDropdown');
    Elements.ipaInput = document.getElementById('ipaInput');
    Elements.wordIpaDisplay = document.getElementById('wordIpaDisplay');

    Elements.searchResults = document.getElementById('searchResults');
    Elements.searchResultsCount = document.getElementById('searchResultsCount');
    Elements.searchResultsList = document.getElementById('searchResultsList');
    Elements.closeSearchResultsBtn = document.getElementById('closeSearchResultsBtn');

    // History
    Elements.historySelect = document.getElementById('historySelect');

    // Daily Counter
    Elements.dailyCounter = document.getElementById('dailyCounter');

    // Word Debt
    Elements.wordDebtBtn = document.getElementById('wordDebtBtn');
    Elements.wordDebtDropdown = document.getElementById('wordDebtDropdown');

    // Messages
    Elements.welcomeMessage = document.getElementById('welcomeMessage');
    Elements.loadingIndicator = document.getElementById('loadingIndicator');
    Elements.errorMessage = document.getElementById('errorMessage');
    Elements.errorText = document.getElementById('errorText');

    // Theme Toggle
    Elements.themeToggle = document.getElementById('themeToggle');

    // GUI Theme Switcher
    Elements.themeSwitcher = document.getElementById('themeSwitcher');
    Elements.headerControls = document.querySelector('.header-controls');

    // Image Feature
    Elements.wordImageBtn = document.getElementById('wordImageBtn');

    // Paste Modal
    Elements.pasteImageModal = document.getElementById('pasteImageModal');
    Elements.closePasteImageBtn = document.getElementById('closePasteImageBtn');
    Elements.cancelPasteBtn = document.getElementById('cancelPasteBtn');
    Elements.pasteArea = document.getElementById('pasteArea');
    Elements.pastePreview = document.getElementById('pastePreview');
    Elements.uploadImageBtn = document.getElementById('uploadImageBtn');
    Elements.generateImageBtn = document.getElementById('generateImageBtn');
    Elements.pasteStatus = document.getElementById('pasteStatus');

    // Display Modal
    Elements.imageDisplayModal = document.getElementById('imageDisplayModal');
    Elements.closeImageDisplayBtn = document.getElementById('closeImageDisplayBtn');
    Elements.closeImageDisplayFooterBtn = document.getElementById('closeImageDisplayFooterBtn');
    Elements.imageScrollPane = document.getElementById('imageScrollPane');
    Elements.addAnotherImageBtn = document.getElementById('addAnotherImageBtn');
    Elements.imageDisplayTitle = document.getElementById('imageDisplayTitle');

    // Add Word Image Attachment
    Elements.attachScreenshotBtn = document.getElementById('attachScreenshotBtn');
    Elements.generateScreenshotBtn = document.getElementById('generateScreenshotBtn');
    Elements.removeScreenshotBtn = document.getElementById('removeScreenshotBtn');

    // Delete Word Modal
    Elements.deleteWordModal = document.getElementById('deleteWordModal');
    Elements.deleteWordMessage = document.getElementById('deleteWordMessage');
    Elements.deleteCategoryList = document.getElementById('deleteCategoryList');
    Elements.closeDeleteWordBtn = document.getElementById('closeDeleteWordBtn');
    Elements.cancelDeleteWordBtn = document.getElementById('cancelDeleteWordBtn');
    Elements.confirmDeleteWordBtn = document.getElementById('confirmDeleteWordBtn');
}

/**
 * Setup all event listeners
 */
function setupEventListeners() {
    // Notice popup first, so a failure in the wiring below can still be shown
    setupNoticePopup();

    // Category selection
    Elements.categorySelect.addEventListener('change', handleCategoryChange);
    Elements.deleteCategoryBtn.addEventListener('click', deleteCurrentCategory);
    Elements.changeCategorySelect.addEventListener('change', (event) => updateDeleteCategoryButton(event.target.value));

    // Sort selection
    Elements.sortSelect.addEventListener('change', handleSortChange);

    // Word editing
    Elements.editWordBtn.addEventListener('click', () => toggleEditMode('word', true));
    Elements.saveWordBtn.addEventListener('click', () => saveWord());
    Elements.cancelWordBtn.addEventListener('click', () => toggleEditMode('word', false));

    // Translation editing - click on display to edit
    Elements.translationDisplay.addEventListener('click', () => toggleEditMode('translation', true));
    Elements.saveTransBtn.addEventListener('click', () => saveTranslation());
    Elements.cancelTransBtn.addEventListener('click', () => toggleEditMode('translation', false));
    Elements.generateTransBtn.addEventListener('click', () => generateTranslation());

    // Sample sentence editing - click on display to edit
    Elements.sampleDisplay.addEventListener('click', () => toggleEditMode('sample', true));
    Elements.saveSampleBtn.addEventListener('click', () => saveSample());
    Elements.cancelSampleBtn.addEventListener('click', () => toggleEditMode('sample', false));
    Elements.generateSampleBtn.addEventListener('click', () => generateSampleSentence());

    // Navigation buttons
    Elements.prevBtn.addEventListener('click', () => navigateWord(-1));
    Elements.nextBtn.addEventListener('click', () => navigateWord(1));

    // Keyboard navigation (Arrow keys)
    document.addEventListener('keydown', handleKeyboardNavigation);

    // App title: click (or Enter/Space when focused) returns to the welcome page
    const appTitle = document.getElementById('appTitle');
    if (appTitle) {
        appTitle.addEventListener('click', goToWelcomePage);
        appTitle.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                goToWelcomePage();
            }
        });
    }

    // Swipe navigation on the word card (touch and pen)
    setupSwipeNavigation();

    // The word row re-centres when the card changes width, taking the word's
    // left edge with it, so the pill row has to be re-measured.
    window.addEventListener('resize', alignWordCategories);

    // Word actions
    Elements.reviewCounter.addEventListener('click', () => incrementReviewCounter());
    Elements.moveCategoryBtn.addEventListener('click', () => changeWordCategory());
    Elements.addCategoryBtn.addEventListener('click', () => addWordToCategory());
    Elements.deleteWordBtn.addEventListener('click', () => deleteCurrentWord());

    // Delete Word Modal
    Elements.closeDeleteWordBtn.addEventListener('click', () => closeDeleteWordModal());
    Elements.cancelDeleteWordBtn.addEventListener('click', () => closeDeleteWordModal());

    // Import functionality
    Elements.importBtn.addEventListener('click', toggleImportPanel);
    Elements.browseFileBtn.addEventListener('click', openBackendFileDialog);
    Elements.uploadBtn.addEventListener('click', uploadXMLFile);
    Elements.cancelUploadBtn.addEventListener('click', toggleImportPanel);

    // Add Word Modal
    Elements.addWordBtn.addEventListener('click', openAddWordModal);
    Elements.closeModalBtn.addEventListener('click', closeAddWordModal);
    Elements.cancelModalBtn.addEventListener('click', closeAddWordModal);
    Elements.submitWordBtn.addEventListener('click', submitNewWord);
    Elements.generateNewSampleBtn.addEventListener('click', generateNewWordSample);
    Elements.generateNewTransBtn.addEventListener('click', generateNewWordTranslation);
    Elements.toggleCategoryBtn.addEventListener('click', toggleNewCategoryInput);
    Elements.attachScreenshotBtn.addEventListener('click', openNewWordPasteModal);
    Elements.generateScreenshotBtn.addEventListener('click', generateNewWordImage);
    Elements.removeScreenshotBtn.addEventListener('click', clearNewWordImage);

    // Search functionality

    Elements.searchBtn.addEventListener('click', performSearch);
    Elements.clearSearchBtn.addEventListener('click', clearSearch);
    Elements.closeSearchResultsBtn.addEventListener('click', closeSearchResults);
    // Click selects the whole word. On touch screens that only happens on the tap that
    // focuses the box; later taps must be left alone so the cursor can be placed.
    let searchWasFocusedBeforeTap = false;
    Elements.searchInput.addEventListener('pointerdown', function() {
        searchWasFocusedBeforeTap = document.activeElement === this;
    });
    Elements.searchInput.addEventListener('click', function() {
        const isTouch = window.matchMedia('(pointer: coarse)').matches;
        if (isTouch && searchWasFocusedBeforeTap) return;
        if (this.value.length > 0) {
            this.select();
            this.setSelectionRange(0, 9999); // Ensures it works on mobile devices
        }
    });
    Elements.searchInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            performSearch();
        }
    });

    // IPA Events
    Elements.ipaWordBtn.addEventListener('click', handleIpaButtonClick);
    Elements.ipaInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') saveIpa();
    });
    setupIpaNextKey();
    // Close dropdown when clicking outside
    document.addEventListener('click', (e) => {
        if (Elements.ipaEditDropdown && Elements.ipaEditDropdown.style.display === 'block' &&
            !Elements.ipaWordBtn.contains(e.target) && !Elements.ipaEditDropdown.contains(e.target)) {
            Elements.ipaEditDropdown.style.display = 'none';
        }
    });

    // History functionality
    Elements.historySelect.addEventListener('change', handleHistoryChange);

    // Word Debt functionality
    Elements.wordDebtBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleDebtDropdown();
    });

    // Close dropdown when clicking outside
    document.addEventListener('click', (e) => {
        if (Elements.wordDebtDropdown &&
            Elements.wordDebtDropdown.style.display === 'block' &&
            !Elements.wordDebtBtn.contains(e.target) &&
            !Elements.wordDebtDropdown.contains(e.target)) {
            Elements.wordDebtDropdown.style.display = 'none';
            Elements.wordDebtDropdown.classList.remove('show');
        }
    });

    // Theme toggle
    Elements.themeToggle.addEventListener('click', toggleTheme);

    // GUI Theme Switcher
    if (Elements.themeSwitcher) {
        Elements.themeSwitcher.addEventListener('change', (e) => {
            switchGuiTheme(e.target.value);
        });
    }

    // Image Feature
    Elements.wordImageBtn.addEventListener('click', handleImageButtonClick);

    // Paste Modal
    Elements.closePasteImageBtn.addEventListener('click', () => togglePasteModal(false));
    Elements.cancelPasteBtn.addEventListener('click', () => togglePasteModal(false));
    Elements.uploadImageBtn.addEventListener('click', uploadPastedImage);
    Elements.generateImageBtn.addEventListener('click', generateImage);

    // Paste Event Listeners
    Elements.pasteArea.addEventListener('paste', handlePasteEvent);
    // Phones: the area is editable (see togglePasteModal) so a long press shows
    // the system Paste bubble. Refuse typing; only the paste event is wanted.
    Elements.pasteArea.addEventListener('beforeinput', (e) => {
        if (e.inputType !== 'insertFromPaste') e.preventDefault();
    });
    // Also listen on window when modal is open, for better UX
    window.addEventListener('paste', (e) => {
        if (Elements.pasteImageModal.style.display === 'block') {
            handlePasteEvent(e);
        }
    });

    // Display Modal
    Elements.closeImageDisplayBtn.addEventListener('click', () => toggleImageDisplayModal(false));
    Elements.closeImageDisplayFooterBtn.addEventListener('click', () => toggleImageDisplayModal(false));
    Elements.addAnotherImageBtn.addEventListener('click', () => {
        // Slot 1 fills first, so the free slot is 2 only once slot 1 is taken.
        const freeSlot = AppState.currentWord.image_file ? 2 : 1;
        toggleImageDisplayModal(false);
        openPasteModal(freeSlot);
    });
}

// ============================================
// Helper Functions
// ============================================

/**
 * Load first category automatically (triggered by book icon click)
 */
function loadFirstCategory() {
    // Wait a moment for categories to be loaded if they haven't been yet
    setTimeout(() => {
        if (Elements.categorySelect.options.length > 1) {
            Elements.categorySelect.selectedIndex = 1; // Skip "-- Select a Category --"
            Elements.categorySelect.dispatchEvent(new Event('change'));
        }
    }, 100);
}

/**
 * Switch between the welcome page and the word view. On the welcome page the
 * header controls (theme switcher & dark mode toggle) are hidden, and the
 * body gets the "welcome" class, which hides Import XML and Settings in the
 * control panel (style.css). Visible / removed when viewing words.
 */
function setHeaderControlsVisible(visible) {
    if (Elements.headerControls) {
        Elements.headerControls.style.display = visible ? '' : 'none';
    }
    document.body.classList.toggle('welcome', !visible);
}

/**
 * Show/hide loading indicator
 */
function showLoading(show) {
    Elements.loadingIndicator.style.display = show ? 'block' : 'none';
}

// How long a notice stays up when nobody touches it.
const NOTICE_TIMEOUT_MS = 2000;

// Timer for the notice on screen; a new notice or a hover restarts it.
let noticeTimer = null;

/**
 * Show a message in a centered popup with an OK button.
 *
 * Replaces the browser's alert(), which a page cannot close by itself. The
 * popup fades out after NOTICE_TIMEOUT_MS unless the pointer is on it (mouse
 * hover on desktop, a finger down on a phone); the countdown starts again when
 * the pointer leaves. OK or Escape closes it at once. It does not block the
 * page, so callers must not rely on code after showError() waiting for it.
 */
function showError(message) {
    if (!Elements.noticePopup) {
        // Elements not cached yet (or markup missing): fall back to a plain alert
        alert(message);
        return;
    }

    Elements.noticeText.textContent = message;
    Elements.noticePopup.classList.add('visible');
    startNoticeTimer();
}

function startNoticeTimer() {
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(hideNotice, NOTICE_TIMEOUT_MS);
}

function pauseNoticeTimer() {
    clearTimeout(noticeTimer);
    noticeTimer = null;
}

function hideNotice() {
    pauseNoticeTimer();
    Elements.noticePopup.classList.remove('visible');
}

function setupNoticePopup() {
    const popup = Elements.noticePopup;
    if (!popup) return;

    Elements.noticeOkBtn.addEventListener('click', hideNotice);

    // Pointer events cover both: a mouse enters on hover, a finger on touch-down
    popup.addEventListener('pointerenter', () => {
        if (popup.classList.contains('visible')) pauseNoticeTimer();
    });
    popup.addEventListener('pointerleave', () => {
        if (popup.classList.contains('visible')) startNoticeTimer();
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && popup.classList.contains('visible')) {
            hideNotice();
        }
    });
}

// Timer for the toast currently on screen, so a second toast replaces the
// first instead of inheriting its countdown.
let toastTimer = null;

/**
 * Show a transient confirmation that fades itself out.
 *
 * For confirmations the user need not acknowledge; errors and warnings use
 * showError()'s centered popup instead. Deliberately generic so other call
 * sites can adopt it.
 */
function showToast(message) {
    if (!Elements.toast) return;

    Elements.toast.textContent = message;
    Elements.toast.classList.add('visible');

    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
        Elements.toast.classList.remove('visible');
    }, 3000);
}

/**
 * Hide error message
 */
function hideError() {
    Elements.errorMessage.style.display = 'none';
}

/**
 * Toggle import panel visibility
 */
function toggleImportPanel() {
    const isVisible = Elements.importPanel.style.display === 'block';
    Elements.importPanel.style.display = isVisible ? 'none' : 'block';
    Elements.uploadStatus.textContent = '';
    Elements.uploadStatus.className = 'upload-status';

    if (!isVisible) {
        AppState.currentLocalFilePath = null;
        Elements.selectedFilePath.textContent = 'No file chosen';
    }
}

/**
 * Open file dialog via backend
 */
async function openBackendFileDialog() {
    try {
        Elements.browseFileBtn.disabled = true;
        Elements.browseFileBtn.textContent = 'Opening...';
        
        const response = await fetch('/api/open-file-dialog');
        const data = await response.json();
        
        if (data.success && data.file_path) {
            AppState.currentLocalFilePath = data.file_path;
            Elements.selectedFilePath.textContent = data.file_path;
        } else if (!data.success && data.error !== 'No file selected') {
            showError(data.error);
        }
    } catch (error) {
        console.error('Error opening file dialog:', error);
        showError('Network error while opening file dialog');
    } finally {
        Elements.browseFileBtn.disabled = false;
        Elements.browseFileBtn.textContent = 'Choose File';
    }
}

// ============================================
// Image Feature Functions
// ============================================

let currentPastedFile = null;

// Which flow the shared paste modal is serving:
//   'existing' - upload straight away to the word on screen
//   'newWord'  - hold the image until the new word has been created
let pasteModalMode = 'existing';

// Which slot the paste modal will write to, in 'existing' mode.
let pasteTargetSlot = 1;

/**
 * Handle Image Button Click
 */
function handleImageButtonClick() {
    const currentImage = AppState.currentWord.image_file;

    if (currentImage) {
        openImageDisplayModal();
    } else {
        openPasteModal();
    }
}

/**
 * Toggle Paste Modal
 */
function togglePasteModal(show) {
    Elements.pasteImageModal.style.display = show ? 'block' : 'none';
    // A picture still being drawn belongs to the modal as it was: drop it.
    imageGenerationRun += 1;
    if (show) {
        Elements.generateImageBtn.disabled = false;
        Elements.generateImageBtn.textContent = imageButtonLabel(GENERATE_IMAGE_LABEL);
        // Reset state
        currentPastedFile = null;
        Elements.pastePreview.src = '';
        Elements.pastePreview.style.display = 'none';
        Elements.pasteArea.querySelector('.paste-placeholder').style.display = 'flex';
        Elements.uploadImageBtn.disabled = true;
        Elements.uploadImageBtn.textContent = pasteConfirmLabel();
        Elements.pasteStatus.textContent = '';

        // A phone has no Ctrl+V, and a plain div gets no long-press Paste
        // bubble. An editable one does, and the bubble works over http too.
        // inputmode=none keeps the soft keyboard from opening.
        const isPhone = window.matchMedia('(max-width: 768px)').matches;
        Elements.pasteArea.contentEditable = isPhone ? 'true' : 'false';
        Elements.pasteArea.setAttribute('inputmode', 'none');
        Elements.pasteArea.focus();
    }
}

/**
 * Label for the paste modal's confirm button, which differs by mode:
 * nothing is saved to the server yet when adding a new word.
 */
function pasteConfirmLabel() {
    return pasteModalMode === 'newWord' ? 'Attach Image' : 'Save Image';
}

/**
 * Open Paste Modal
 */
function openPasteModal(slot = 1) {
    pasteModalMode = 'existing';
    pasteTargetSlot = slot;
    togglePasteModal(true);
}

/**
 * Handle Paste Event
 */
function handlePasteEvent(event) {
    // Prevent default paste behavior
    event.preventDefault();

    const items = (event.clipboardData || event.originalEvent.clipboardData).items;
    let foundImage = false;

    for (const item of items) {
        // Copied text arrives as kind 'string' and is never a file. A file
        // copied in Explorer is kind 'file' but carries its own MIME type,
        // so the allowlist is what rejects a .pdf or an SVG.
        if (item.kind !== 'file') continue;
        if (!NEW_WORD_IMAGE_TYPES.includes(item.type)) continue;

        const blob = item.getAsFile();
        if (!blob) continue;

        showPastedImage(blob);
        foundImage = true;
        break;
    }

    if (!foundImage) showPasteError('❌ No image found in clipboard.');
}

/**
 * Keep an image as the modal's pending file and show its preview.
 * Called from handlePasteEvent, for Ctrl+V and for the phone's long-press Paste.
 */
function showPastedImage(blob) {
    currentPastedFile = blob;

    const reader = new FileReader();
    reader.onload = function (e) {
        Elements.pastePreview.src = e.target.result;
        Elements.pastePreview.style.display = 'block';
        Elements.pasteArea.querySelector('.paste-placeholder').style.display = 'none';
        Elements.uploadImageBtn.disabled = false;
        Elements.pasteStatus.textContent = '';
    };
    reader.readAsDataURL(blob);
}

function showPasteError(message) {
    Elements.pasteStatus.textContent = message;
    Elements.pasteStatus.style.color = 'var(--error)';
    setTimeout(() => Elements.pasteStatus.textContent = '', 3000);
}

// Generate Image: Gemini draws the picture, the paste modal previews it, and
// the modal's own Save / Attach button keeps it, exactly like a pasted image.
const GENERATE_IMAGE_LABEL = '✨ Generate';
const REGENERATE_IMAGE_LABEL = '🔄 Regenerate';

/**
 * A Generate / Regenerate label as the paste modal shows it. Phones drop the
 * leading icon, so the modal's three buttons fit one row.
 */
function imageButtonLabel(label) {
    const isPhone = window.matchMedia('(max-width: 768px)').matches;
    return isPhone ? label.replace(/^\S+ /, '') : label;
}

// Bumped each time the paste modal opens or closes. A picture that arrives
// for an older run is dropped, so it never lands in a later modal.
let imageGenerationRun = 0;

/**
 * The word, and its translation, that the paste modal is adding a picture to:
 * the Add New Word form in 'newWord' mode, otherwise the word on screen.
 */
function imageSubject() {
    if (pasteModalMode === 'newWord') {
        return {
            word: Elements.newWord.value.trim(),
            translation: Elements.newTranslation.value.trim()
        };
    }
    const current = AppState.currentWord || {};
    return {
        word: (current.word || '').trim(),
        translation: (current.translation || '').trim()
    };
}

/**
 * A data: URL as a File, so a generated picture uploads like a pasted one.
 */
function dataUrlToFile(dataUrl, name) {
    const [header, base64] = dataUrl.split(',');
    const type = header.slice(5).split(';')[0];
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return new File([bytes], name, { type });
}

/**
 * Ask Gemini for a picture of the word and show it in the paste modal's
 * preview. Nothing is saved: the user keeps it with Save / Attach, draws
 * another with Regenerate, or drops it with Cancel.
 */
async function generateImage() {
    const { word, translation } = imageSubject();
    if (!word) {
        showPasteError('⚠️ Please enter a word first');
        return;
    }

    const run = ++imageGenerationRun;
    Elements.generateImageBtn.disabled = true;
    Elements.generateImageBtn.textContent = 'Generating...';
    Elements.uploadImageBtn.disabled = true;
    Elements.pasteStatus.textContent = `⏳ Drawing "${word}"...`;
    Elements.pasteStatus.style.color = '';

    let error = null;
    try {
        const response = await fetch('/api/generate-image', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ word, translation })
        });
        const data = await response.json();
        if (run !== imageGenerationRun) return;

        if (data.success && data.image) {
            showPastedImage(dataUrlToFile(data.image, 'generated.jpg'));
        } else {
            error = data.error || 'Could not generate a picture';
        }
    } catch (e) {
        if (run !== imageGenerationRun) return;
        console.error('Error generating image:', e);
        error = 'Network error while generating the picture';
    }

    Elements.generateImageBtn.disabled = false;
    Elements.generateImageBtn.textContent = imageButtonLabel(
        currentPastedFile ? REGENERATE_IMAGE_LABEL : GENERATE_IMAGE_LABEL);
    Elements.uploadImageBtn.disabled = !currentPastedFile;
    if (error) showPasteError(`❌ ${error}`);
}

/**
 * Upload Pasted Image
 */
async function uploadPastedImage() {
    if (!currentPastedFile) return;

    // A new word has no id yet, so hold the image and upload it in
    // submitNewWord() once the word has actually been created.
    if (pasteModalMode === 'newWord') {
        attachPastedImageToNewWord();
        return;
    }

    try {
        Elements.uploadImageBtn.disabled = true;
        Elements.uploadImageBtn.textContent = 'Uploading...';

        const formData = new FormData();
        formData.append('image', currentPastedFile);
        formData.append('slot', pasteTargetSlot);

        const response = await fetch(`/api/words/${AppState.currentWord.id}/image`, {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (data.success) {
            console.log('✅ Image uploaded:', data.filename);

            applyImageState(data);
            togglePasteModal(false);

            // Show display modal to confirm
            setTimeout(() => openImageDisplayModal(), 300);
        } else {
            Elements.pasteStatus.textContent = `❌ Error: ${data.error}`;
            Elements.pasteStatus.style.color = 'var(--error)';
            Elements.uploadImageBtn.disabled = false;
        }

    } catch (error) {
        console.error('Error uploading image:', error);
        Elements.pasteStatus.textContent = '❌ Network error';
        Elements.pasteStatus.style.color = 'var(--error)';
        Elements.uploadImageBtn.disabled = false;
    } finally {
        Elements.uploadImageBtn.textContent = pasteConfirmLabel();
    }
}

/**
 * Toggle Image Display Modal
 */
function toggleImageDisplayModal(show) {
    Elements.imageDisplayModal.style.display = show ? 'block' : 'none';
}

/**
 * Adopt the server's view of both image slots.
 *
 * The client never computes the post-compaction state itself, so image 2
 * sliding up into slot 1 after a removal needs no shuffling logic here.
 *
 * @param {Object} data - any response carrying image_file / image_file_2
 */
function applyImageState(data) {
    AppState.currentWord.image_file = data.image_file || null;
    AppState.currentWord.image_file_2 = data.image_file_2 || null;
    updateImageButtonState(AppState.currentWord.image_file);
}

/**
 * Swap one image for a newly pasted one, leaving the other slot alone.
 *
 * @param {number} slot - 1 or 2
 */
function replaceImageSlot(slot) {
    toggleImageDisplayModal(false);
    openPasteModal(slot);
}

/**
 * Remove one image. The server compacts, so removing slot 1 while slot 2 is
 * filled leaves the word with the second image in first position.
 *
 * @param {number} slot - 1 or 2
 */
async function removeImageSlot(slot) {
    if (!confirm('Are you sure you want to remove this image?')) return;

    try {
        showLoading(true);

        const response = await fetch(
            `/api/words/${AppState.currentWord.id}/image/${slot}`,
            { method: 'DELETE' }
        );

        const data = await response.json();

        if (!data.success) {
            showError(data.error || 'Failed to remove image');
            return;
        }

        applyImageState(data);

        if (AppState.currentWord.image_file) {
            renderImageBlocks();
        } else {
            toggleImageDisplayModal(false);
        }
    } catch (error) {
        console.error('Error removing image:', error);
        showError('Network error while removing image');
    } finally {
        showLoading(false);
    }
}

/**
 * Rebuild the scroll pane from the word currently on screen.
 *
 * Blocks are built from state rather than toggled in markup, so no stale
 * <img> from a previously viewed word can linger in the DOM.
 */
function renderImageBlocks() {
    const filled = [
        { slot: 1, file: AppState.currentWord.image_file },
        { slot: 2, file: AppState.currentWord.image_file_2 }
    ].filter(entry => entry.file);

    Elements.imageScrollPane.innerHTML = '';

    filled.forEach(entry => {
        const block = document.createElement('div');
        block.className = 'image-block';
        block.dataset.slot = entry.slot;

        const img = document.createElement('img');
        img.className = 'word-image-large';
        img.alt = `Image ${entry.slot}`;
        // Served from MySQL behind login. A replaced image gets a new filename,
        // so the browser can safely cache each URL.
        img.src = `/api/word-image/${encodeURIComponent(entry.file)}`;

        const actions = document.createElement('div');
        actions.className = 'image-block-actions';

        const replaceBtn = document.createElement('button');
        replaceBtn.type = 'button';
        replaceBtn.className = 'btn btn-secondary btn-sm';
        replaceBtn.textContent = 'Replace';
        replaceBtn.addEventListener('click', () => replaceImageSlot(entry.slot));

        const removeBtn = document.createElement('button');
        removeBtn.type = 'button';
        removeBtn.className = 'btn btn-delete btn-sm';
        removeBtn.textContent = 'Remove';
        removeBtn.addEventListener('click', () => removeImageSlot(entry.slot));

        actions.append(replaceBtn, removeBtn);
        block.append(img, actions);
        Elements.imageScrollPane.append(block);
    });

    // The two-image cap enforces itself: no free slot, no add button.
    Elements.addAnotherImageBtn.style.display =
        filled.length < 2 ? 'inline-flex' : 'none';
}

/**
 * Open Image Display Modal
 */
function openImageDisplayModal() {
    Elements.imageDisplayTitle.textContent = AppState.currentWord.word;
    renderImageBlocks();
    toggleImageDisplayModal(true);
}

// ============================================
// Add Word Screenshot Functions
// ============================================

// Clipboard image types accepted for a new word's screenshot.
// SVG is deliberately excluded: it would pass an "image/" prefix test but
// Pillow cannot decode it, so it would fail server-side with a 500 only
// after the word had already been created.
const NEW_WORD_IMAGE_TYPES = [
    'image/png',
    'image/jpeg',
    'image/gif',
    'image/webp',
    'image/bmp'
];

// The attach button carries its own state in its label.
const ATTACH_LABEL_IDLE = 'Attach Image';
const ATTACH_LABEL_ATTACHED = '✅ Image Attached';

// Image pending for the Add New Word modal, uploaded once the word exists.
// currentPastedFile stays the paste modal's transient buffer; this is where
// the image is kept after the modal is confirmed and closed.
let newWordImageFile = null;

/**
 * Open the shared paste modal to attach an image to the new word
 *
 * Same popup as the image button on the word card, in 'newWord' mode.
 */
function openNewWordPasteModal() {
    pasteModalMode = 'newWord';
    togglePasteModal(true);
}

/**
 * The Add New Word modal's Generate Image button: open the image popup and
 * start drawing straight away.
 */
async function generateNewWordImage() {
    if (!Elements.newWord.value.trim()) {
        Elements.addWordStatus.textContent = '⚠️ Please enter a word first';
        Elements.addWordStatus.className = 'form-status error';
        return;
    }
    openNewWordPasteModal();
    await generateImage();
}

/**
 * Keep the pasted image against the pending new word
 *
 * Nothing is sent to the server here: the word does not exist yet.
 */
function attachPastedImageToNewWord() {
    newWordImageFile = currentPastedFile;
    Elements.attachScreenshotBtn.textContent = ATTACH_LABEL_ATTACHED;
    Elements.removeScreenshotBtn.style.display = 'inline-block';
    togglePasteModal(false);
}

/**
 * Clear any pending image and reset the button to its idle state
 */
function clearNewWordImage() {
    newWordImageFile = null;
    Elements.attachScreenshotBtn.textContent = ATTACH_LABEL_IDLE;
    Elements.removeScreenshotBtn.style.display = 'none';
}

/**
 * Upload the pending screenshot to a newly created word
 *
 * @param {number} wordId - ID returned by POST /api/words
 * @returns {Promise<boolean>} true if the image was stored
 */
async function uploadNewWordImage(wordId) {
    try {
        const formData = new FormData();
        formData.append('image', newWordImageFile);

        const response = await fetch(`/api/words/${wordId}/image`, {
            method: 'POST',
            body: formData
        });

        const data = await response.json();
        return data.success === true;
    } catch (error) {
        console.error('Error uploading new word screenshot:', error);
        return false;
    }
}

// ============================================
// API Functions
// ============================================

// Words from a deleted category are moved here. Mirrors UNGROUPED_CATEGORY in app.py.
const UNGROUPED_CATEGORY = '未分组单词';

/**
 * Show the Delete Category button only when a real category is selected in the Move dropdown
 * @param {string|null} category - The category selected in the Move dropdown
 */
function updateDeleteCategoryButton(category) {
    if (!Elements.deleteCategoryBtn) return;
    const deletable = !!category && category !== 'All' && category !== UNGROUPED_CATEGORY;
    Elements.deleteCategoryBtn.style.display = deletable ? '' : 'none';
}

/**
 * Delete the category selected in the Move dropdown. Its words move to UNGROUPED_CATEGORY.
 * Categories otherwise persist, even after their last word is deleted.
 */
async function deleteCurrentCategory() {
    const category = Elements.changeCategorySelect.value;
    if (!category || category === 'All' || category === UNGROUPED_CATEGORY) return;

    const entry = AppState.categories.find(cat => cat.name === category);
    const count = entry ? entry.word_count : 0;
    const detail = count > 0
        ? `Its ${count} word${count === 1 ? '' : 's'} will move to "${UNGROUPED_CATEGORY}".`
        : 'It has no words.';
    if (!confirm(`Delete category "${category}"? ${detail}`)) return;

    try {
        const response = await fetch(`/api/categories/${encodeURIComponent(category)}`, { method: 'DELETE' });
        const data = await response.json();

        if (!data.success) {
            showError(data.error || 'Failed to delete category');
            return;
        }

        // Reloading rebuilds both dropdowns. If the category on screen was the one
        // deleted, the view goes back to the welcome screen.
        await loadCategories();
        showToast(data.message);
    } catch (error) {
        console.error('Error deleting category:', error);
        showError('Network error while deleting category');
    }
}

/**
 * Load all categories from the server
 */
async function loadCategories() {
    try {
        showLoading(true);

        const response = await fetch('/api/categories');
        const data = await response.json();

        if (data.success && data.categories) {
            populateCategoryDropdown(data.categories);
            console.log(`✅ Loaded ${data.categories.length} categories`);
        } else {
            showError('Failed to load categories');
        }

    } catch (error) {
        console.error('Error loading categories:', error);
        showError('Network error while loading categories');
    } finally {
        showLoading(false);
    }
}

// Counts loadWord() calls, so a response can tell whether it is still wanted
let latestWordRequestId = 0;

/**
 * Load a specific word from a category by index
 */
async function loadWord(category, index) {
    if (!dailyDataRequest) loadDailyData();

    // Holding an arrow key starts many loads at once, and their responses can
    // arrive out of order. Only the most recent request may update the card;
    // an older response landing late would put back a word already passed.
    const requestId = ++latestWordRequestId;
    const isLatest = () => requestId === latestWordRequestId;

    try {
        showLoading(true);
        hideError();

        const response = await fetch(`/api/words-query?category=${encodeURIComponent(category)}&index=${index}&sort_by=${AppState.currentSortBy}`);
        const data = await response.json();

        if (!isLatest()) return;

        if (data.success && data.word) {
            displayWord(data.word);
            console.log(`✅ Loaded word: ${data.word.word}`);
        } else {
            showError(data.error || 'Failed to load word');
        }

    } catch (error) {
        if (!isLatest()) return;
        console.error('Error loading word:', error);
        showError('Network error while loading word');
    } finally {
        // A newer request is still loading, so the indicator is its to hide
        if (isLatest()) showLoading(false);
    }
}

/**
 * If we were opened with ?word_id=123 (e.g. from the quiz page's
 * "Edit in Vocabulary" button), jump straight to that word.
 */
async function applyWordIdFromUrl() {
    const params = new URLSearchParams(window.location.search);
    const wordId = params.get('word_id');
    if (!wordId) return;

    // Strip the param immediately so refreshing the page doesn't re-jump
    window.history.replaceState({}, '', window.location.pathname);

    try {
        const response = await fetch(`/api/words/${wordId}/position?sort_by=${AppState.currentSortBy}`);
        const data = await response.json();

        if (data.success) {
            AppState.currentCategory = data.category;
            Elements.categorySelect.value = data.category;
            await loadWord(data.category, data.index);
            console.log(`✅ Jumped to word ${wordId} from quiz`);
        } else {
            showError(data.error || 'Failed to locate that word');
        }
    } catch (error) {
        console.error('Error jumping to word from quiz:', error);
        showError('Network error while loading word from quiz');
    }
}

/**
 * Update word, translation, or sample sentence
 */
async function updateWord(wordId, updates) {
    try {
        showLoading(true);

        const response = await fetch(`/api/words/${wordId}`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(updates)
        });

        const data = await response.json();

        if (data.success) {
            console.log('✅ Word updated successfully');

            // Update local state instead of reloading to keep word on screen
            // (reloading would change position due to updated_at timestamp change)
            if ('word' in updates) {
                AppState.currentWord.word = updates.word;
                Elements.wordDisplay.textContent = updates.word;
            }
            if ('translation' in updates) {
                AppState.currentWord.translation = updates.translation;
                Elements.translationDisplay.textContent = updates.translation;
            }
            if ('example_sentence' in updates) {
                AppState.currentWord.example_sentence = updates.example_sentence;
                // Redisplay samples with updated content
                displaySampleSentences(updates.example_sentence);
            }
            if ('ipa' in updates) {
                AppState.currentWord.ipa = updates.ipa;
                // No direct display element, but button state might change
            }

            // The server decides whether this edit counted as a review, so
            // mirror its count and pulse the badge only when it moved
            if (typeof data.review_count === 'number') {
                const previous = AppState.currentWord.review_count || 0;
                AppState.currentWord.review_count = data.review_count;
                Elements.reviewCount.textContent = data.review_count;
                if (data.review_count !== previous) {
                    pulseReviewCounter();
                }
            }

            // Reload history after update
            loadWordHistory(AppState.currentWord.id);

            return true;
        } else {
            showError(data.error || 'Failed to update word');
            return false;
        }

    } catch (error) {
        console.error('Error updating word:', error);
        showError('Network error while updating word');
        return false;
    } finally {
        showLoading(false);
    }
}

// ============================================
// UI Update Functions
// ============================================

/**
 * Update sample sentence display
 */
function displaySampleSentences(sampleText) {
    if (sampleText && sampleText.trim()) {
        // Parse sentences and display as numbered list
        const sentences = sampleText
            .split('\n')
            .map(s => s.trim())
            .filter(s => s.length > 0);

        if (sentences.length > 0) {
            const ol = document.createElement('ol');
            ol.className = 'sentences-display-list';
            sentences.forEach(sentence => {
                const li = document.createElement('li');
                li.textContent = sentence;
                li.className = 'sentence-item';
                ol.appendChild(li);
            });
            Elements.sampleDisplay.innerHTML = '';
            Elements.sampleDisplay.appendChild(ol);
            Elements.sampleDisplay.classList.remove('empty');
        } else {
            Elements.sampleDisplay.innerHTML = '<p class="empty-hint">No sample sentences yet. Click Generate to add some.</p>';
            Elements.sampleDisplay.classList.add('empty');
        }
    } else {
        Elements.sampleDisplay.innerHTML = '<p class="empty-hint">No sample sentences yet. Click Generate to add some.</p>';
        Elements.sampleDisplay.classList.add('empty');
    }

    // Update sample input textarea
    Elements.sampleInput.value = sampleText || '';
}

/**
 * Populate category dropdown with fetched categories
 */
function populateCategoryDropdown(categories) {
    // Sort categories by word count (descending - most words first, so empty ones sit last)
    const sortedCategories = [...categories].sort((a, b) => b.word_count - a.word_count);

    // Save to AppState for other components (like Add Word modal), empty categories included
    AppState.categories = sortedCategories;

    // Calculate total word count
    const totalWords = categories.reduce((sum, cat) => sum + (cat.word_count || 0), 0);

    // Remember what is on screen, since rebuilding the selector clears it
    const previous = AppState.currentCategory;

    // Main selector: only categories with at least one word
    const nonEmpty = sortedCategories.filter(cat => cat.word_count > 0);

    Elements.categorySelect.innerHTML = '<option value="">-- Select a Category --</option>';

    // Add "All" option
    const allOption = document.createElement('option');
    allOption.value = 'All';
    allOption.textContent = `All (${totalWords})`;
    Elements.categorySelect.appendChild(allOption);

    nonEmpty.forEach(cat => {
        const option = document.createElement('option');
        option.value = cat.name;
        option.textContent = `${cat.name} (${cat.word_count})`;
        Elements.categorySelect.appendChild(option);
    });

    // Move dropdown: every category, including empty ones (shown as (0))
    Elements.changeCategorySelect.innerHTML = '<option value="">-- Select Category --</option>';

    sortedCategories.forEach(cat => {
        const option = document.createElement('option');
        option.value = cat.name;
        option.textContent = `${cat.name} (${cat.word_count})`;
        Elements.changeCategorySelect.appendChild(option);
    });

    // Restore the view. If the category on screen still has words, keep it selected.
    // If it has been emptied or deleted, return to the welcome screen.
    if (previous) {
        const stillListed = previous === 'All' || nonEmpty.some(cat => cat.name === previous);
        if (stillListed) {
            Elements.categorySelect.value = previous;
        } else {
            handleCategoryChange({ target: Elements.categorySelect });
        }
    }

    updateDeleteCategoryButton(null);
}

/**
 * Render the row of category pills under the word.
 *
 * Informational only - nothing here is clickable. The row is rendered even for
 * a word in a single category: .word-section carries a fixed min-height to stop
 * the card resizing between words, and a row that came and went would put that
 * jitter straight back.
 *
 * @param {string[]} categories - every category the word is filed under
 */
function renderWordCategories(categories) {
    if (!Elements.wordCategories) return;

    // A missing list clears the row rather than throwing, so a cached app.js
    // talking to a server that does not send it degrades to a blank row.
    const list = Array.isArray(categories) ? categories : [];

    Elements.wordCategories.innerHTML = list
        .map(name => `<span class="word-category-tag">${escapeHTML(name)}</span>`)
        .join('');

    alignWordCategories();
}

/**
 * Centre the category pills on the word itself.
 *
 * The stylesheet centres them within the row, but that is the centre of the
 * card, not of the word: the word row also carries the edit, IPA and review
 * controls to the word's right, which pull its midpoint across. The offset
 * depends on the length of the word and the width of the card, so it has to be
 * measured rather than written in CSS.
 *
 * Padding on one side moves the content box's centre by half its width, so
 * closing a gap of n takes 2n of padding on the far side.
 */
function alignWordCategories() {
    if (!Elements.wordCategories || !Elements.wordDisplay) return;

    // While the word is being edited its container is display:none, so every
    // measurement reads zero. A resize in that state would read the word as
    // sitting at x=0 and pad the row by about its own width, squeezing the
    // pills until the label wraps one character per line. Keep the last good
    // alignment instead; toggleEditMode() re-measures when editing ends.
    if (Elements.wordDisplay.getClientRects().length === 0) return;

    // Measure from a known zero. Leaving the previous word's padding in place
    // would bake it into the reading and walk the row further each time.
    Elements.wordCategories.style.paddingLeft = '0px';
    Elements.wordCategories.style.paddingRight = '0px';

    const word = Elements.wordDisplay.getBoundingClientRect();
    const row = Elements.wordCategories.getBoundingClientRect();

    const shift = (word.left + word.width / 2) - (row.left + row.width / 2);
    const padding = `${Math.round(Math.abs(shift) * 2)}px`;

    // Pad the side the pills need to move away from.
    if (shift >= 0) {
        Elements.wordCategories.style.paddingLeft = padding;
    } else {
        Elements.wordCategories.style.paddingRight = padding;
    }
}

// The Settings page's "Vocabulary" link reads this key (settings.js) so it can
// reopen the word you were on. sessionStorage: it lasts for this tab only, so
// a fresh visit to the app still opens on the Welcome message.
const LAST_WORD_KEY = 'bkdict-last-word-id';

function rememberLastWord(wordId) {
    try {
        sessionStorage.setItem(LAST_WORD_KEY, String(wordId));
    } catch (e) { /* storage blocked: the link just goes to the Welcome page */ }
}

function forgetLastWord() {
    try {
        sessionStorage.removeItem(LAST_WORD_KEY);
    } catch (e) { /* nothing to clear */ }
}

/**
 * Display word data in the UI
 */
function displayWord(wordData) {
    // Update app state
    AppState.currentWord = wordData;
    rememberLastWord(wordData.id);
    AppState.currentIndex = wordData.current_index;
    AppState.totalInCategory = wordData.total_in_category;

    // Show word card, hide welcome message
    Elements.wordCard.style.display = 'block';
    Elements.welcomeMessage.style.display = 'none';
    setHeaderControlsVisible(true);

    // Set word content
    Elements.wordDisplay.textContent = wordData.word;

    renderIpaButton();
    Elements.ipaInput.value = wordData.ipa || '';
    showWordIpa(wordData.ipa);

    // Display review count
    const reviewCount = wordData.review_count || 0;
    Elements.reviewCount.textContent = reviewCount;

    // Display every category this word is filed under
    renderWordCategories(wordData.categories);

    // Display translation
    Elements.translationDisplay.textContent = wordData.translation;
    Elements.translationInput.value = wordData.translation;

    // Display sample sentences using helper function
    displaySampleSentences(wordData.example_sentence);

    // Update word input
    Elements.wordInput.value = wordData.word;



    // Update navigation button states
    updateNavigationButtons();

    // Load modification history for this word
    loadWordHistory(wordData.id);

    // Update Image Button State
    updateImageButtonState(wordData.image_file);
}

/**
 * Update Image Button State based on whether image exists
 */
function updateImageButtonState(imageFile) {
    if (imageFile) {
        Elements.wordImageBtn.textContent = 'Display Image';
        Elements.wordImageBtn.className = 'btn btn-view-image';
    } else {
        Elements.wordImageBtn.textContent = 'Add Image';
        Elements.wordImageBtn.className = 'btn btn-image';
    }
    // Always show button if it was hidden
    Elements.wordImageBtn.style.display = 'inline-flex';
}

/**
 * Update navigation button enabled/disabled states
 */
function updateNavigationButtons() {
    Elements.prevBtn.disabled = AppState.currentIndex === 0;
    Elements.nextBtn.disabled = AppState.currentIndex >= AppState.totalInCategory - 1;
}

/**
 * Toggle edit mode for word, translation, or sample sentence
 */
function toggleEditMode(type, isEditing) {
    if (type === 'word') {
        AppState.isEditingWord = isEditing;
        document.getElementById('wordDisplayContainer').style.display = isEditing ? 'none' : 'flex';
        Elements.wordEdit.style.display = isEditing ? 'flex' : 'none';

        if (isEditing) {
            // Sync input value from current word state before entering edit mode
            Elements.wordInput.value = AppState.currentWord?.word || '';
            Elements.wordInput.focus();
            Elements.wordInput.select();
        } else {
            // The word may have changed or the window resized while editing
            // (alignWordCategories skips hidden words), so centre the pills again.
            alignWordCategories();
        }
    } else if (type === 'translation') {
        AppState.isEditingTranslation = isEditing;
        Elements.translationDisplay.style.display = isEditing ? 'none' : 'block';
        Elements.translationEdit.style.display = isEditing ? 'block' : 'none';

        if (isEditing) {
            // Sync input value from current word state before entering edit mode
            Elements.translationInput.value = AppState.currentWord?.translation || '';
            Elements.translationInput.focus();
        }
    } else if (type === 'sample') {
        AppState.isEditingSample = isEditing;
        Elements.sampleDisplay.style.display = isEditing ? 'none' : 'block';
        Elements.sampleEdit.style.display = isEditing ? 'block' : 'none';

        if (isEditing) {
            // Sync input value from current word state before entering edit mode
            Elements.sampleInput.value = AppState.currentWord?.example_sentence || '';
            Elements.sampleInput.focus();
        }
    }
}

// ============================================
// Event Handlers
// ============================================

/**
 * Handle category selection change
 */
function handleCategoryChange(event) {
    const category = event.target.value;

    if (category) {
        AppState.currentCategory = category;
        AppState.currentIndex = 0;
        loadWord(category, 0);

        console.log(`📂 Category selected: ${category}`);
    } else {
        // No category selected - show welcome message
        Elements.wordCard.style.display = 'none';
        Elements.welcomeMessage.style.display = 'block';
        setHeaderControlsVisible(false);
        AppState.currentCategory = null;
        forgetLastWord();
    }
}

/**
 * Handle sort method change
 */
function handleSortChange(event) {
    const sortBy = event.target.value;

    if (AppState.currentCategory) {
        AppState.currentSortBy = sortBy;
        AppState.currentIndex = 0;  // Reset to first word in new sort order
        loadWord(AppState.currentCategory, 0);

        console.log(`🔄 Sort changed to: ${sortBy}`);
    }
}

/**
 * Handle word navigation (prev/next)
 */
async function navigateWord(direction) {
    if (!AppState.currentCategory) return;

    // Auto-save translation if editing
    if (AppState.isEditingTranslation) {
        await saveTranslation();
    }

    const newIndex = AppState.currentIndex + direction;

    // Check bounds
    if (newIndex < 0 || newIndex >= AppState.totalInCategory) return;

    AppState.currentIndex = newIndex;
    loadWord(AppState.currentCategory, newIndex);
}

/**
 * Handle keyboard navigation (arrow keys)
 */
function handleKeyboardNavigation(event) {
    // Welcome screen: Enter does the same as clicking its "Enter" button
    if (event.key === 'Enter' && shouldEnterFromWelcome(event)) {
        event.preventDefault();
        loadFirstCategory();
        return;
    }

    // Ignore if user is typing in an input field
    if (event.target.tagName === 'TEXTAREA' || event.target.tagName === 'INPUT') {
        return;
    }

    // Ignore if no category selected
    if (!AppState.currentCategory) return;

    if (event.key === 'ArrowLeft') {
        event.preventDefault();
        navigateWord(-1);
    } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        navigateWord(1);
    }
}

// Elements that already handle Enter themselves (or take typed text), so the
// welcome-screen shortcut must leave them alone.
const WELCOME_ENTER_IGNORE_SELECTOR =
    'input, textarea, select, button, a, [role="button"], [contenteditable="true"]';

/** True while any modal (.modal) is displayed. */
function isAnyModalOpen() {
    return Array.from(document.querySelectorAll('.modal'))
        .some(el => window.getComputedStyle(el).display !== 'none');
}

/**
 * Go back to the welcome screen (clicking the app title): the same state as a
 * fresh launch. Closes the dropdowns and search results, then clears the
 * category so handleCategoryChange() shows the welcome message. Does nothing
 * while a modal is open.
 */
function goToWelcomePage() {
    if (isAnyModalOpen()) return;

    if (Elements.ipaEditDropdown) Elements.ipaEditDropdown.style.display = 'none';
    if (Elements.wordDebtDropdown) Elements.wordDebtDropdown.classList.remove('show');
    if (Elements.searchResults) Elements.searchResults.style.display = 'none';

    Elements.categorySelect.value = '';
    handleCategoryChange({ target: Elements.categorySelect });
}

/**
 * True when a plain Enter key press should leave the welcome screen.
 *
 * Only while the welcome screen is visible, never for held-down key repeats,
 * modified keys, text entry or a focused button/link (which the browser
 * already activates on Enter), and never while a modal, dropdown or the
 * search results sit on top of the page.
 */
function shouldEnterFromWelcome(event) {
    if (event.repeat || event.ctrlKey || event.altKey || event.metaKey || event.shiftKey) {
        return false;
    }

    const welcome = Elements.welcomeMessage;
    if (!welcome || window.getComputedStyle(welcome).display === 'none') return false;

    if (event.target instanceof Element && event.target.closest(WELCOME_ENTER_IGNORE_SELECTOR)) {
        return false;
    }

    const isShown = (el) => el && window.getComputedStyle(el).display !== 'none';
    const overlayOpen =
        isAnyModalOpen() ||
        isShown(Elements.ipaEditDropdown) ||
        isShown(document.getElementById('searchResults')) ||
        (Elements.wordDebtDropdown && Elements.wordDebtDropdown.classList.contains('show'));

    return !overlayOpen;
}

// Swipe navigation. A swipe must travel this far, and be clearly more
// horizontal than vertical, so scrolling the page never changes the word.
const SWIPE_MIN_DISTANCE = 60;
const SWIPE_HORIZONTAL_DOMINANCE = 1.5;
// Starting a swipe on one of these would fight text editing or a tap target.
const SWIPE_IGNORE_SELECTOR = 'input, textarea, select, button, a, [contenteditable="true"]';

/**
 * Turn a finger movement into a navigation direction.
 *
 * Swiping left moves forward (like turning a page), swiping right goes back.
 *
 * @param {number} dx - horizontal movement in px (negative = leftwards)
 * @param {number} dy - vertical movement in px
 * @returns {number} 1 for next word, -1 for previous word, 0 for no swipe
 */
function getSwipeDirection(dx, dy) {
    if (Math.abs(dx) < SWIPE_MIN_DISTANCE) return 0;
    if (Math.abs(dx) < Math.abs(dy) * SWIPE_HORIZONTAL_DOMINANCE) return 0;
    return dx < 0 ? 1 : -1;
}

/**
 * Let a horizontal swipe on the word card move to the next or previous word.
 *
 * Uses pointer events so one handler serves phones and a Windows touchscreen.
 * Mouse input is ignored: dragging with a mouse stays free for selecting text.
 * Goes through navigateWord(), so it behaves exactly like the Previous/Next
 * buttons, including auto-saving an open translation edit and the bounds check.
 */
function setupSwipeNavigation() {
    const card = Elements.wordCard;
    if (!card) return;

    let tracking = null; // { id, x, y } of the one pointer being followed

    card.addEventListener('pointerdown', (event) => {
        if (event.pointerType === 'mouse') return;
        // A second finger (pinch) cancels the swipe instead of starting one.
        if (tracking) {
            tracking = null;
            return;
        }
        if (event.target.closest(SWIPE_IGNORE_SELECTOR)) return;
        tracking = { id: event.pointerId, x: event.clientX, y: event.clientY };
    });

    card.addEventListener('pointerup', (event) => {
        if (!tracking || event.pointerId !== tracking.id) return;
        const dx = event.clientX - tracking.x;
        const dy = event.clientY - tracking.y;
        tracking = null;

        // Dragging text-selection handles also moves sideways; leave that alone.
        const selection = window.getSelection();
        if (selection && selection.toString().length > 0) return;

        const direction = getSwipeDirection(dx, dy);
        if (direction !== 0) navigateWord(direction);
    });

    card.addEventListener('pointercancel', () => {
        tracking = null;
    });
}

/**
 * Save word changes
 */
async function saveWord() {
    const newWord = Elements.wordInput.value.trim();

    if (!newWord) {
        showError('Word cannot be empty');
        return;
    }

    const success = await updateWord(AppState.currentWord.id, {
        word: newWord
    });

    if (success) {
        toggleEditMode('word', false);
    }
}

/**
 * Save translation changes
 */
async function saveTranslation() {
    const newTranslation = Elements.translationInput.value.trim();

    if (!newTranslation) {
        showError('Translation cannot be empty');
        return;
    }

    const success = await updateWord(AppState.currentWord.id, {
        translation: newTranslation
    });

    if (success) {
        toggleEditMode('translation', false);
        // Increment daily progress counter (max once per word per day)
        incrementDailyCounter(AppState.currentWord.id);
    }
}

/**
 * Save sample sentence changes (simplified - single textarea)
 */
async function saveSample() {
    // Get textarea value directly (each line is a separate sentence)
    const newSample = Elements.sampleInput.value.trim();

    const success = await updateWord(AppState.currentWord.id, {
        example_sentence: newSample
    });

    if (success) {
        toggleEditMode('sample', false);
        // Increment daily progress counter (max once per word per day)
        incrementDailyCounter(AppState.currentWord.id);
    }
}

/**
 * Toggle the visibility of the IPA dropdown
 */
function toggleIpaDropdown() {
    const isVisible = Elements.ipaEditDropdown.style.display === 'block';
    
    // Position dropdown below the button dynamically via CSS or adjusting here if needed.
    // CSS handles top offset currently.
    Elements.ipaEditDropdown.style.display = isVisible ? 'none' : 'block';
    
    if (!isVisible) {
        // Automatically fetch current ipa value to input
        Elements.ipaInput.value = AppState.currentWord?.ipa || '';
        Elements.ipaInput.focus();
    }
}

/**
 * Show the word's IPA as saved, next to the word. Empty text hides it
 * (`.word-ipa:empty` is display: none).
 */
function showWordIpa(ipa) {
    Elements.wordIpaDisplay.textContent = (ipa || '').trim();
    // The IPA sits beside the word and moves it, so the category pills follow
    alignWordCategories();
}

/**
 * Draw the IPA button for the word on screen: green when it has IPA, busy while
 * its IPA is being generated.
 */
function renderIpaButton() {
    const button = Elements.ipaWordBtn;
    const ipa = (AppState.currentWord?.ipa || '').trim();
    const busy = AppState.ipaPending.has(AppState.currentWord?.id);

    // Hold the width while the label is "…", so the button keeps its size
    if (!busy) {
        button.style.width = '';
    } else if (!button.disabled) {
        button.style.width = `${button.offsetWidth}px`;
    }
    button.disabled = busy;
    button.textContent = busy ? '…' : 'IPA';
    button.classList.toggle('btn-ipa-has-content', Boolean(ipa));
    button.title = ipa ? `IPA: ${ipa}` : 'Generate IPA';
}

/**
 * The IPA button: generates IPA for a word that has none, and opens the edit box
 * for a word that has some (it never overwrites saved IPA).
 */
async function handleIpaButtonClick() {
    if (!AppState.currentWord) return;

    if ((AppState.currentWord.ipa || '').trim()) {
        toggleIpaDropdown();
    } else {
        await generateIpa();
    }
}

/**
 * Generate and save IPA for the word on screen. The result belongs to the word
 * that was clicked, even if another one is showing by the time it arrives.
 */
async function generateIpa() {
    const { id, word } = AppState.currentWord;
    if (AppState.ipaPending.has(id)) return;

    AppState.ipaPending.add(id);
    renderIpaButton();

    try {
        const response = await fetch('/api/generate-ipa', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ word })
        });
        const generated = await response.json();
        if (!generated.success) {
            showError(generated.error || 'Failed to generate IPA');
            return;
        }

        // Renamed while we waited: this IPA is for the old spelling
        if (AppState.currentWord?.id === id && AppState.currentWord.word !== word) return;

        const saveResponse = await fetch(`/api/words/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ipa: generated.ipa })
        });
        const saved = await saveResponse.json();
        if (!saved.success) {
            showError(saved.error || 'Failed to save IPA');
            return;
        }

        if (AppState.currentWord?.id === id) {
            AppState.currentWord.ipa = generated.ipa;
            Elements.ipaInput.value = generated.ipa;
            showWordIpa(generated.ipa);
            loadWordHistory(id);
        }
    } catch (error) {
        console.error('Error generating IPA:', error);
        showError('Network error while generating IPA');
    } finally {
        AppState.ipaPending.delete(id);
        renderIpaButton();
    }
}

/**
 * Save the IPA when a phone keyboard shows "Next" instead of "Go". Next sends no
 * Enter, it only moves the focus to another field, so on touch screens leaving
 * the box without a tap counts as Enter. A tap outside still discards the edit.
 */
function setupIpaNextKey() {
    let tappedOutside = false;
    document.addEventListener('pointerdown', (e) => {
        tappedOutside = !Elements.ipaEditDropdown.contains(e.target);
    }, true);
    // A scroll starts like a tap but never moves the focus
    document.addEventListener('pointercancel', () => { tappedOutside = false; }, true);
    Elements.ipaInput.addEventListener('focus', () => { tappedOutside = false; });

    Elements.ipaInput.addEventListener('blur', (e) => {
        const nextField = e.relatedTarget; // null when the app or tab is left
        if (!nextField || tappedOutside) return;
        if (!window.matchMedia('(pointer: coarse)').matches) return;
        if (Elements.ipaEditDropdown.style.display !== 'block') return;

        saveIpa();
        // Don't leave the keyboard open on the field it jumped to
        setTimeout(() => nextField.blur(), 0);
    });
}

/**
 * Save IPA changes
 */
async function saveIpa() {
    if (!AppState.currentWord) return;

    const newIpa = Elements.ipaInput.value.trim();

    const success = await updateWord(AppState.currentWord.id, {
        ipa: newIpa
    });

    if (success) {
        // Hide dropdown
        Elements.ipaEditDropdown.style.display = 'none';
        
        // Update local state
        AppState.currentWord.ipa = newIpa;
        showWordIpa(newIpa);

        renderIpaButton();
    }
}

/** The stored example sentences, one per line, as a list. */
function splitSentences(text) {
    return (text || '').split('\n').map(line => line.trim()).filter(Boolean);
}

/**
 * Generate sample sentence using Ollama AI
 */
async function generateSampleSentence() {
    if (!AppState.currentWord) return;

    try {
        // Disable button during generation
        Elements.generateSampleBtn.disabled = true;
        Elements.generateSampleBtn.textContent = 'Generating...';

        // Get selected model from dropdown
        const modelSelect = document.getElementById('modelSelect');
        const selectedModel = modelSelect ? modelSelect.value : 'gemini-3.5-flash-lite';

        const response = await fetch('/api/generate-sample', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                word: AppState.currentWord.word,
                model: selectedModel,
                existing: splitSentences(AppState.currentWord.example_sentence)
            })
        });

        const data = await response.json();

        if (data.success && data.sentence) {
            // Get current sample sentences
            const currentSample = AppState.currentWord.example_sentence || '';

            // Add new sentence to existing ones (on new line if there are existing sentences)
            let updatedSample;
            if (currentSample.trim()) {
                updatedSample = currentSample + '\n' + data.sentence;
            } else {
                updatedSample = data.sentence;
            }

            // Update the word with new sample sentence
            const success = await updateWord(AppState.currentWord.id, {
                example_sentence: updatedSample
            });

            if (success) {
                console.log('✅ Sample sentence generated and saved');
            }
        } else {
            showError(data.error || 'Failed to generate sample sentence');
        }

    } catch (error) {
        console.error('Error generating sample sentence:', error);
        showError('Network error while generating sample sentence');
    } finally {
        // Re-enable button
        Elements.generateSampleBtn.disabled = false;
        Elements.generateSampleBtn.textContent = '✨ Generate';
    }
}

/**
 * Generate Chinese translation using AI
 */
async function generateTranslation() {
    if (!AppState.currentWord) return;

    try {
        // Disable button during generation
        Elements.generateTransBtn.disabled = true;
        Elements.generateTransBtn.textContent = 'Generating...';

        // Get selected model from translation dropdown
        const modelSelect = document.getElementById('transModelSelect');
        const selectedModel = modelSelect ? modelSelect.value : 'gemini-3.5-flash-lite';

        const response = await fetch('/api/generate-translation', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                word: AppState.currentWord.word,
                model: selectedModel
            })
        });

        const data = await response.json();

        if (data.success && data.translation) {
            // Get current translation
            const currentTranslation = AppState.currentWord.translation || '';

            // Format the generated translation: replace newlines with ，
            const formattedTranslation = data.translation.replace(/\n/g, '，');

            // Append new translation to existing (with ， separator if there's existing content)
            let updatedTranslation;
            if (currentTranslation.trim()) {
                updatedTranslation = currentTranslation + '，' + formattedTranslation;
            } else {
                updatedTranslation = formattedTranslation;
            }

            // Enter edit mode and populate textarea with updated translation
            // This allows user to review, modify, then Save or Cancel
            toggleEditMode('translation', true);
            Elements.translationInput.value = updatedTranslation;

            console.log('✅ Translation generated - ready for review');
        } else {
            showError(data.error || 'Failed to generate translation');
        }

    } catch (error) {
        console.error('Error generating translation:', error);
        showError('Network error while generating translation');
    } finally {
        // Re-enable button
        Elements.generateTransBtn.disabled = false;
        Elements.generateTransBtn.textContent = '✨ Generate';
    }
}

/**
 * Upload XML file
 */
async function uploadXMLFile() {
    const filePath = AppState.currentLocalFilePath;

    if (!filePath) {
        Elements.uploadStatus.textContent = '⚠️ Please select a file first';
        Elements.uploadStatus.className = 'upload-status error';
        return;
    }

    try {
        Elements.uploadStatus.textContent = '⏳ Uploading and processing...';
        Elements.uploadStatus.className = 'upload-status';
        Elements.uploadBtn.disabled = true;

        const response = await fetch('/api/upload-local', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ file_path: filePath })
        });

        const data = await response.json();

        if (data.success) {
            Elements.uploadStatus.textContent = `✅ ${data.message}`;
            Elements.uploadStatus.className = 'upload-status success';

            // Reload categories to show updated counts
            setTimeout(() => {
                loadCategories();
                toggleImportPanel();
            }, 2000);

            console.log('✅ Import successful:', data.stats);
        } else {
            Elements.uploadStatus.textContent = `❌ ${data.error}`;
            Elements.uploadStatus.className = 'upload-status error';
        }

    } catch (error) {
        console.error('Error uploading file:', error);
        Elements.uploadStatus.textContent = '❌ Network error during upload';
        Elements.uploadStatus.className = 'upload-status error';
    } finally {
        Elements.uploadBtn.disabled = false;
    }
}

// ============================================
// Add Word Modal Functions
// ============================================

/**
 * Open the Add Word modal and populate category dropdown
 */
async function openAddWordModal() {
    // Clear previous values
    Elements.newWord.value = '';
    Elements.newTranslation.value = '';
    Elements.newSample.value = '';
    Elements.addWordStatus.textContent = '';
    Elements.addWordStatus.className = 'form-status';
    clearNewWordImage();

    // Check if categories need to be fetched
    if (!AppState.categories || AppState.categories.length === 0) {
        console.log('📂 Categories not loaded, fetching now...');
        await loadCategories();
    }

    // Populate category dropdown
    Elements.newCategory.innerHTML = '<option value="">-- Select Category --</option>';

    // Use stored categories from AppState
    if (AppState.categories && AppState.categories.length > 0) {
        AppState.categories.forEach(cat => {
            const option = document.createElement('option');
            option.value = cat.name;
            option.textContent = `${cat.name} (${cat.word_count})`;
            Elements.newCategory.appendChild(option);
        });
    } else {
        // If still no categories after fetching, show an error message
        console.error('❌ Failed to load categories even after retry');
        Elements.addWordStatus.textContent = '⚠️ Could not load categories. Please check your connection.';
        Elements.addWordStatus.className = 'form-status error';
    }


    // Show modal
    Elements.addWordModal.style.display = 'flex';

    // Auto-focus the word input
    Elements.newWord.focus();
}


/**
 * Close the Add Word modal
 */
function closeAddWordModal() {
    Elements.addWordModal.style.display = 'none';
}

/**
 * Close the Add Word modal and open a word by id, in its own category.
 * Called by the "Go to Word" button in the duplicate error, and after a word
 * is added from the welcome page
 * @param {string} category - The category of the existing word
 * @param {number} wordId - The ID of the existing word
 */
async function navigateToExistingWord(category, wordId) {
    // Close the Add Word modal immediately
    closeAddWordModal();

    try {
        // Go through loadWord() like a search result does, so the card is
        // fully refreshed (category pills, index for Next/Prev) instead of
        // patched field by field and left showing the previous word's pills.
        const response = await fetch(`/api/words/${wordId}/position?sort_by=${AppState.currentSortBy}`);
        const data = await response.json();

        if (data.success) {
            AppState.currentCategory = data.category;
            Elements.categorySelect.value = data.category;
            await loadWord(data.category, data.index);
            console.log(`✅ Navigated to existing word ${wordId} in "${data.category}"`);
        } else {
            showError(data.error || 'Failed to load the existing word');
        }
    } catch (error) {
        console.error('Error navigating to existing word:', error);
        showError('Network error while navigating to word');
    }
}

/** POST a Generate request and read the JSON reply. */
async function postGeneration(url, body) {
    const response = await fetch(url, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(body)
    });
    return response.json();
}

/** The reply fetched early if it succeeded, else a fresh request. */
async function generationReply(early, url, body) {
    const data = await early;
    return data && data.success ? data : postGeneration(url, body);
}

/**
 * A search found nothing: start what clicking Add would generate, so it is
 * ready, or on its way, when the Add Word card opens.
 */
function prefetchNewWord(query) {
    const word = query.trim();
    const early = (url, body) => postGeneration(url, body).catch(() => null);
    const translate = mode => early('/api/generate-translation', {
        word: word,
        model: document.getElementById('transModelSelect')?.value || 'gemini-3.5-flash-lite',
        mode: mode
    });

    if (isChineseWord(word)) return { translation: translate('reverse') };
    if (!isEnglishWord(word)) return {};
    return {
        translation: translate('normal'),
        sample: early('/api/generate-sample', { word: word, existing: [] })
    };
}

/**
 * Generate sample sentence for new word using Gemini
 */
async function generateNewWordSample({ quiet = false, early = null } = {}) {
    const word = Elements.newWord.value.trim();
    const setStatus = (text, className) => {
        if (quiet) return;
        Elements.addWordStatus.textContent = text;
        Elements.addWordStatus.className = className;
    };

    // Validate word is entered
    if (!word) {
        setStatus('⚠️ Please enter a word first', 'form-status error');
        return { ok: false, error: 'Please enter a word first' };
    }

    try {
        // Disable button during generation
        Elements.generateNewSampleBtn.disabled = true;
        Elements.generateNewSampleBtn.textContent = 'Generating...';
        setStatus('⏳ Generating sample sentence...', 'form-status');

        const data = await generationReply(early, '/api/generate-sample',
            { word: word, existing: splitSentences(Elements.newSample.value) });

        if (data.success && data.sentence) {
            // Get current sample sentences
            const currentSample = Elements.newSample.value.trim();

            // Add new sentence to existing ones (on new line if there are existing sentences)
            if (currentSample) {
                Elements.newSample.value = currentSample + '\n' + data.sentence;
            } else {
                Elements.newSample.value = data.sentence;
            }

            setStatus('✅ Sample sentence generated!', 'form-status success');

            console.log('✅ Sample sentence generated for new word');
            return { ok: true };
        }

        const error = data.error || 'Failed to generate sample sentence';
        setStatus(`❌ ${error}`, 'form-status error');
        return { ok: false, error };

    } catch (error) {
        console.error('Error generating sample sentence:', error);
        const message = 'Network error while generating sample sentence';
        setStatus(`❌ ${message}`, 'form-status error');
        return { ok: false, error: message };
    } finally {
        // Re-enable button
        Elements.generateNewSampleBtn.disabled = false;
        Elements.generateNewSampleBtn.textContent = '✨ Generate';
    }
}

/**
 * Check whether text looks like an English word or phrase: Latin-script
 * letters (accents allowed) with spaces, digits, hyphens, apostrophes or
 * periods, and no Chinese or other non-Latin characters.
 */
function isEnglishWord(text) {
    const value = text.trim();
    return /\p{Script=Latin}/u.test(value) &&
        /^[\p{Script=Latin}\d\s'’.\-]+$/u.test(value);
}

/**
 * Check whether text is Chinese (traditional or simplified): it contains Han
 * characters and no Japanese kana. Anything else is treated as non-Chinese.
 */
function isChineseWord(text) {
    const value = text.trim();
    return /\p{Script=Han}/u.test(value) &&
        !/[\p{Script=Hiragana}\p{Script=Katakana}]/u.test(value);
}

/**
 * Generate Chinese translation for new word using Gemini
 * Also supports reverse generation (Chinese -> English) if Word is empty and Translation is filled
 */
async function generateNewWordTranslation({ quiet = false, early = null } = {}) {
    const word = Elements.newWord.value.trim();
    const setStatus = (text, className) => {
        if (quiet) return;
        Elements.addWordStatus.textContent = text;
        Elements.addWordStatus.className = className;
    };
    const translation = Elements.newTranslation.value.trim();

    // Determine generation mode
    let sourceText = word;
    let mode = 'normal'; // normal (En->Zh) or reverse (Zh->En)

    // If Word is empty but Translation is provided, switch to reverse mode
    if (!word && translation) {
        mode = 'reverse';
        sourceText = translation;
    } else if (!word) {
        // Both empty
        setStatus('⚠️ Please enter a word (or translation for reverse lookup) first', 'form-status error');
        return { ok: false, error: 'Please enter a word first' };
    }

    try {
        // Disable button during generation
        Elements.generateNewTransBtn.disabled = true;
        Elements.generateNewTransBtn.textContent = 'Generating...';
        setStatus(mode === 'normal'
            ? '⏳ Generating translation...'
            : '⏳ Generating English matching words...', 'form-status');

        // Get selected model from translation dropdown or default to gemini-3.5-flash-lite
        const modelSelect = document.getElementById('transModelSelect');
        const selectedModel = modelSelect ? modelSelect.value : 'gemini-3.5-flash-lite';

        const data = await generationReply(early, '/api/generate-translation', {
            word: sourceText,
            model: selectedModel,
            mode: mode
        });

        if (data.success && data.translation) {

            if (mode === 'normal') {
                // Normal flow: Fill Translation field

                // Format the generated translation: replace newlines with ，
                const formattedTranslation = data.translation.replace(/\n/g, '，');

                // Get current translation
                const currentTranslation = Elements.newTranslation.value.trim();

                // Append new translation to existing (with ， separator if there's existing content)
                if (currentTranslation) {
                    Elements.newTranslation.value = currentTranslation + '，' + formattedTranslation;
                } else {
                    Elements.newTranslation.value = formattedTranslation;
                }

                setStatus('✅ Translation generated!', 'form-status success');
            } else {
                // Reverse flow: Fill Word field
                // Ensure we handle potential multiple lines/formats nicely, though the prompt asks for Chinese commas
                const formattedWord = data.translation.replace(/\n/g, ', ');
                Elements.newWord.value = formattedWord;

                setStatus('✅ English word generated!', 'form-status success');
            }

            console.log(`✅ Generation complete (Mode: ${mode})`);
            return { ok: true };
        }

        const error = data.error || 'Failed to generate';
        setStatus(`❌ ${error}`, 'form-status error');
        return { ok: false, error };

    } catch (error) {
        console.error('Error generating:', error);
        setStatus('❌ Network error while generating', 'form-status error');
        return { ok: false, error: 'Network error while generating' };
    } finally {
        // Re-enable button
        Elements.generateNewTransBtn.disabled = false;
        Elements.generateNewTransBtn.textContent = '✨ Generate';
    }
}

/**
 * Auto-fill a new English word: generate the Chinese translation and one
 * example sentence at the same time. They are independent, so a failure of one
 * keeps the other; the status line reports both together.
 */
async function generateNewWordTranslationAndSample(prefetch = {}) {
    Elements.addWordStatus.textContent = '⏳ Generating translation and sample sentence...';
    Elements.addWordStatus.className = 'form-status';

    const [translation, sample] = await Promise.all([
        generateNewWordTranslation({ quiet: true, early: prefetch.translation }),
        generateNewWordSample({ quiet: true, early: prefetch.sample })
    ]);

    if (translation.ok && sample.ok) {
        Elements.addWordStatus.textContent = '✅ Translation and sample sentence generated!';
        Elements.addWordStatus.className = 'form-status success';
        return;
    }

    const parts = [];
    if (translation.ok) parts.push('✅ Translation generated');
    else parts.push(`❌ Translation: ${translation.error}`);
    if (sample.ok) parts.push('✅ Sample sentence generated');
    else parts.push(`❌ Sample sentence: ${sample.error}`);
    Elements.addWordStatus.textContent = parts.join(' · ');
    Elements.addWordStatus.className = 'form-status error';
}

/**
 * Toggle between Select and Input for Category
 */
function toggleNewCategoryInput() {
    const isSelectVisible = Elements.newCategory.style.display !== 'none';

    if (isSelectVisible) {
        // Switch to Input
        Elements.newCategory.style.display = 'none';
        Elements.newCategoryInput.style.display = 'block';
        Elements.newCategoryInput.focus();
        Elements.toggleCategoryBtn.textContent = 'Select Existing';
        Elements.toggleCategoryBtn.classList.replace('btn-secondary', 'btn-primary');
    } else {
        // Switch to Select
        Elements.newCategory.style.display = 'block';
        Elements.newCategoryInput.style.display = 'none';
        Elements.newCategoryInput.value = ''; // Clear input
        Elements.toggleCategoryBtn.textContent = '+ New Category';
        Elements.toggleCategoryBtn.classList.replace('btn-primary', 'btn-secondary');
    }
}

/**
 * Submit new word to backend
 */
async function submitNewWord() {
    // Get values
    const word = Elements.newWord.value.trim();
    const translation = Elements.newTranslation.value.trim();

    // Determine category source
    let category;
    if (Elements.newCategory.style.display !== 'none') {
        category = Elements.newCategory.value.trim();
    } else {
        category = Elements.newCategoryInput.value.trim();
    }

    const sample = Elements.newSample.value.trim();

    // Validate required fields
    if (!word) {
        Elements.addWordStatus.textContent = '⚠️ Word is required';
        Elements.addWordStatus.className = 'form-status error';
        return;
    }

    if (!translation) {
        Elements.addWordStatus.textContent = '⚠️ Translation is required';
        Elements.addWordStatus.className = 'form-status error';
        return;
    }

    if (!category) {
        Elements.addWordStatus.textContent = '⚠️ Category is required';
        Elements.addWordStatus.className = 'form-status error';
        return;
    }

    try {
        Elements.submitWordBtn.disabled = true;
        Elements.addWordStatus.textContent = '⏳ Adding word...';
        Elements.addWordStatus.className = 'form-status';

        const response = await fetch('/api/words', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                word: word,
                translation: translation,
                category: category,
                example_sentence: sample
            })
        });

        const data = await response.json();

        if (data.success) {
            let imageFailed = false;

            // Attach the pending screenshot to the word that was just created.
            // Awaited here so the outcome is known before the close timer starts.
            if (newWordImageFile && data.word_id) {
                Elements.addWordStatus.textContent = '⏳ Uploading screenshot...';
                Elements.addWordStatus.className = 'form-status';
                imageFailed = !(await uploadNewWordImage(data.word_id));
            }

            if (imageFailed) {
                Elements.addWordStatus.textContent = '⚠️ Word added, but screenshot failed to upload';
                Elements.addWordStatus.className = 'form-status error';
            } else {
                Elements.addWordStatus.textContent = `✅ ${data.message}`;
                Elements.addWordStatus.className = 'form-status success';
            }

            // Increment daily counter for the new word
            if (data.word_id) {
                incrementDailyCounter(data.word_id);
            }

            // Reload categories to update counts
            await loadCategories();

            // Close modal after a short delay, held longer when the screenshot
            // warning needs to stay readable
            setTimeout(() => {
                closeAddWordModal();

                // Added from the welcome page: leave it and open the new word.
                // If the word was added to current category, reload it
                if (!AppState.currentCategory && data.word_id) {
                    navigateToExistingWord(category, data.word_id);
                } else if (AppState.currentCategory === category) {
                    loadWord(category, 0);  // Load first word (the newly added one if sorted by recent edits)
                }
            }, imageFailed ? 4000 : 1500);

            console.log(`✅ Word "${word}" added successfully`);
        } else {
            if (data.duplicate) {
                // Show error message with "Go to Word" button for duplicates.
                // Built as DOM nodes, not an HTML string: the message quotes
                // the word and category, which may hold < or ' characters.
                const goToWordBtn = document.createElement('button');
                goToWordBtn.type = 'button';
                goToWordBtn.className = 'btn btn-sm btn-primary';
                goToWordBtn.style.marginLeft = '10px';
                goToWordBtn.textContent = 'Go to Word';
                goToWordBtn.addEventListener('click', () => {
                    navigateToExistingWord(data.existing_category, data.existing_word_id);
                });
                Elements.addWordStatus.replaceChildren(`⚠️ ${data.error} `, goToWordBtn);
            } else {
                Elements.addWordStatus.textContent = `❌ ${data.error}`;
            }
            Elements.addWordStatus.className = 'form-status error';
        }

    } catch (error) {
        console.error('Error adding word:', error);
        Elements.addWordStatus.textContent = '❌ Network error while adding word';
        Elements.addWordStatus.className = 'form-status error';
    } finally {
        Elements.submitWordBtn.disabled = false;
    }
}

// ============================================
// Search Functions
// ============================================

/**
 * Perform word search
 */
async function performSearch() {
    const query = Elements.searchInput.value.trim();

    if (!query) {
        showError('Please enter a search query');
        return;
    }

    if (query.length < 1) {
        showError('Search query must be at least 1 character');
        return;
    }

    try {
        hideError();
        showLoading(true);

        const response = await fetch(`/api/words/search?q=${encodeURIComponent(query)}`);
        const data = await response.json();

        if (data.success) {
            displaySearchResults(data);
            Elements.clearSearchBtn.style.display = 'inline-block';
            console.log(`✅ Found ${data.count} results for "${query}"`);

            // Auto-scroll to search results
            setTimeout(() => {
                Elements.searchResults.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }, 100);
        } else {
            showError(data.error || 'Search failed');
        }

    } catch (error) {
        console.error('Error searching:', error);
        showError('Network error during search');
    } finally {
        showLoading(false);
    }
}

/**
 * Close search results and return to word view
 */
function closeSearchResults() {
    Elements.searchResults.style.display = 'none';
    Elements.wordCard.style.display = 'block';
    // Optional: Clear search input if desired, but keeping it might be better for context
    // clearSearch(); 
}

/**
 * Display search results
 */
function displaySearchResults(data) {
    // Show search results panel
    Elements.searchResults.style.display = 'flex'; // Use flex for modal centering

    // Update header
    // data.query comes back without the quotes that switched on exact mode
    const matchLabel = data.exact ? ' (exact match)' : '';
    Elements.searchResultsCount.textContent = `Found ${data.count} result${data.count !== 1 ? 's' : ''} for "${data.query}"${matchLabel}`;

    // Clear previous results
    Elements.searchResultsList.innerHTML = '';

    if (data.count === 0) {
        Elements.searchResultsList.innerHTML = `
            <div class="search-no-results">
                <p>No words found ${data.exact ? 'with the exact word' : 'containing'} "${escapeHTML(data.query)}"</p>
                <div style="margin-top: 15px;">
                    <button id="addSearchWordBtn" class="btn btn-primary" style="padding: 0.5rem 1rem;">
                        ✨ Add "${escapeHTML(data.query)}"
                    </button>
                </div>
            </div>
        `;

        const prefetch = prefetchNewWord(data.query);

        // Add event listener for the new button
        setTimeout(() => {
            const addBtn = document.getElementById('addSearchWordBtn');
            if (addBtn) {
                addBtn.addEventListener('click', () => {
                    closeSearchResults();
                    openAddWordModal();
                    if (isChineseWord(data.query)) {
                        // Chinese query goes into Translation; AI fills the English Word
                        Elements.newTranslation.value = data.query;
                        generateNewWordTranslation({ early: prefetch.translation });
                    } else {
                        // Pre-fill word
                        Elements.newWord.value = data.query;
                        // Auto-generate the translation and an example sentence
                        // only for English words
                        if (isEnglishWord(Elements.newWord.value)) {
                            generateNewWordTranslationAndSample(prefetch);
                        }
                    }
                });
            }
        }, 0);
        return;
    }

    // Display results
    data.results.forEach(result => {
        const item = document.createElement('div');
        item.className = 'search-result-item';
        item.innerHTML = `
            <div class="search-result-word">${escapeHTML(result.word)}</div>
            <div class="search-result-translation">${escapeHTML(result.translation)}</div>
            <div class="search-result-meta">
                <span class="search-result-category">${escapeHTML(result.category)}</span>
                <span>Reviews: ${result.review_count}</span>
            </div>
        `;

        // Click to view word details
        item.addEventListener('click', () => {
            viewSearchResult(result);
        });

        Elements.searchResultsList.appendChild(item);
    });
}

/**
 * View a search result (load the word in its category)
 */
async function viewSearchResult(result) {
    try {
        // Set category
        AppState.currentCategory = result.category;
        Elements.categorySelect.value = result.category;

        // Hide search results
        Elements.searchResults.style.display = 'none';
        Elements.wordCard.style.display = 'block';

        // Fetch the position of this word in its category based on current sort
        const response = await fetch(`/api/words/${result.id}/position?sort_by=${AppState.currentSortBy}`);
        const data = await response.json();

        if (data.success) {
            // Set category
            AppState.currentCategory = data.category;
            Elements.categorySelect.value = data.category;

            // Hide search results
            Elements.searchResults.style.display = 'none';
            Elements.wordCard.style.display = 'block';

            // Load the specific word by index
            // This ensures navigation (Next/Prev) works correctly
            await loadWord(data.category, data.index);

            console.log(`✅ Viewing "${result.word}" at index ${data.index} in category "${data.category}"`);
        } else {
            showError(data.error || 'Failed to find word position');
        }

    } catch (error) {
        console.error('Error viewing search result:', error);
        showError('Failed to load word details');
    }
}

/**
 * Clear search and return to category view
 */
function clearSearch() {
    Elements.searchInput.value = '';
    Elements.clearSearchBtn.style.display = 'none';
    Elements.searchResults.style.display = 'none';

    // Show welcome or current category
    if (AppState.currentCategory) {
        Elements.wordCard.style.display = 'block';
    } else {
        Elements.welcomeMessage.style.display = 'block';
        setHeaderControlsVisible(false);
    }
}

// ============================================
// Word History Functions
// ============================================

/**
 * Load modification history for current word
 */
async function loadWordHistory(wordId) {
    try {
        const response = await fetch(`/api/words/${wordId}/history`);
        const data = await response.json();

        if (data.success && data.history && data.history.length > 0) {
            // Clear existing options
            Elements.historySelect.innerHTML = '';

            // Add latest version option (using the first record's date since sorted DESC)
            const latestRecord = data.history[0];
            const latestOption = document.createElement('option');
            latestOption.value = '';
            latestOption.textContent = latestRecord.modified_date;
            Elements.historySelect.appendChild(latestOption);

            // Add remaining history options (skip first one since it's already shown as Latest)
            data.history.slice(1).forEach((record) => {
                const option = document.createElement('option');
                option.value = record.id;
                option.textContent = record.modified_date;
                option.dataset.historyData = JSON.stringify(record);

                Elements.historySelect.appendChild(option);
            });

            // Store history data in AppState for easy access
            AppState.wordHistory = data.history;
        }
    } catch (error) {
        console.error('Error loading word history:', error);
    }
}

/**
 * Handle history dropdown selection change
 */
function handleHistoryChange() {
    const selectedOption = Elements.historySelect.options[Elements.historySelect.selectedIndex];

    if (!selectedOption.value) {
        // "Latest" selected - reload current word
        if (AppState.currentWord) {
            loadWord(AppState.currentCategory, AppState.currentIndex);
        }
    } else {
        // Historical version selected
        const historyData = JSON.parse(selectedOption.dataset.historyData);
        displayHistoricalVersion(historyData);
    }
}

/**
 * Display a historical version of the word (read-only view)
 */
function displayHistoricalVersion(historyRecord) {
    // Update display with historical data
    Elements.wordDisplay.textContent = historyRecord.word;
    Elements.translationDisplay.textContent = historyRecord.translation;

    // Display sample sentence (handle multiple lines)
    if (historyRecord.sample_sentence && historyRecord.sample_sentence.trim()) {
        Elements.sampleDisplay.classList.remove('empty');
        const sentences = historyRecord.sample_sentence.split('\n').filter(s => s.trim());

        if (sentences.length > 0) {
            Elements.sampleDisplay.innerHTML = '';
            sentences.forEach(sentence => {
                const p = document.createElement('p');
                p.textContent = sentence;
                Elements.sampleDisplay.appendChild(p);
            });
        } else {
            Elements.sampleDisplay.innerHTML = '<p class="empty-hint">No sample sentences in this version.</p>';
            Elements.sampleDisplay.classList.add('empty');
        }
    } else {
        Elements.sampleDisplay.innerHTML = '<p class="empty-hint">No sample sentences in this version.</p>';
        Elements.sampleDisplay.classList.add('empty');
    }

    // Note: Historical versions are read-only, so we don't update editable states
    console.log(`📜 Viewing historical version from ${historyRecord.modified_date}`);
}

// ============================================
// Daily Progress Counter Functions
// ============================================

// Resolves when the latest loadDailyData() is done; null until the first one
let dailyDataRequest = null;

/**
 * Load the daily count and word debt. A call made while an earlier one is
 * running reads them again afterwards, so the newest numbers are shown.
 */
function loadDailyData() {
    dailyDataRequest = Promise.resolve(dailyDataRequest)
        .then(() => Promise.all([initializeDailyCounter(), loadDebtData()]))
        .then(() => { AppState.dailyDataLoaded = true; });
}

/**
 * Initialize daily progress counter from the database
 * This ensures the counter is consistent across all browsers
 */
async function initializeDailyCounter() {
    try {
        // Fetch the authoritative count from the database
        const response = await fetch('/api/daily-count');
        const data = await response.json();

        if (data.success) {
            AppState.dailyProgress = data.count;
            if (Number.isInteger(data.target) && data.target > 0) {
                AppState.dailyTarget = data.target;
            }
            console.log(`📊 Daily count from database: ${data.count}`);
        } else {
            console.error('Failed to fetch daily count:', data.error);
            AppState.dailyProgress = 0;
        }
    } catch (error) {
        console.error('Error fetching daily count:', error);
        AppState.dailyProgress = 0;
    }

    updateDailyCounterDisplay();
}

/**
 * Increment daily progress counter (max once per word per day)
 */
function incrementDailyCounter(wordId) {
    if (!wordId) return;

    // Check if this word has already been counted today
    if (AppState.countedWordIds.has(wordId)) {
        console.log(`📊 Word ${wordId} already counted today`);
        return;
    }

    // Add word to counted set and increment counter
    AppState.countedWordIds.add(wordId);

    // Totals not loaded yet (such as a word added from the welcome page): the
    // server has already counted this word, so read its totals, don't add one
    if (!AppState.dailyDataLoaded) {
        loadDailyData();
        return;
    }

    AppState.dailyProgress++;

    // If user has exceeded the daily target, decrement total debt (it may go
    // below 0; the server reports it the same way)
    if (AppState.dailyProgress > AppState.dailyTarget) {
        AppState.totalDebt--;
        updateDebtDisplay();
        console.log('📉 Debt reduced by 1 due to extra review!');
    }

    saveDailyProgress();
    updateDailyCounterDisplay();
    console.log(`📊 Daily progress: ${AppState.dailyProgress} (word ${wordId})`);
}

/**
 * Show the server's count after an action it has just counted (or not, if the
 * word was already counted today), rather than guessing in the browser.
 */
function refreshDailyCounter(wordId) {
    AppState.countedWordIds.add(wordId);
    loadDailyData();
}

/**
 * Save daily progress to localStorage
 */
function saveDailyProgress() {
    const today = new Date().toDateString();
    localStorage.setItem('dailyProgress', JSON.stringify({
        date: today,
        count: AppState.dailyProgress,
        wordIds: Array.from(AppState.countedWordIds)
    }));
}

/**
 * Update daily counter display in UI
 */
function updateDailyCounterDisplay() {
    if (Elements.dailyCounter) {
        // Label plus a separate <span> for the number, so CSS can colour it red
        // until the target is met (see .daily-badge:not(.completed) .badge-amount)
        Elements.dailyCounter.textContent = 'Word Today:  ';
        const dailyAmount = document.createElement('span');
        dailyAmount.className = 'badge-amount';
        dailyAmount.textContent = AppState.dailyProgress;
        Elements.dailyCounter.appendChild(dailyAmount);

        // Change color to green when the daily target is reached
        if (AppState.dailyProgress >= AppState.dailyTarget) {
            Elements.dailyCounter.classList.add('completed');
        } else {
            Elements.dailyCounter.classList.remove('completed');
        }
    }
}

/**
 * Schedule counter reset at midnight
 */
function scheduleMidnightReset() {
    const now = new Date();
    const tomorrow = new Date(now);
    tomorrow.setDate(tomorrow.getDate() + 1);
    tomorrow.setHours(0, 0, 1, 0); // 00:00:01 AM

    const timeUntilMidnight = tomorrow - now;

    setTimeout(() => {
        AppState.dailyProgress = 0;
        AppState.countedWordIds = new Set();
        saveDailyProgress();
        updateDailyCounterDisplay();
        console.log('🔄 Daily counter reset at midnight');

        // Schedule next reset
        scheduleMidnightReset();
    }, timeUntilMidnight);
}

/**
 * Load word debt data from server
 */
async function loadDebtData() {
    try {
        const response = await fetch('/api/debt');
        const data = await response.json();

        if (data.success) {
            AppState.totalDebt = data.total_debt;
            AppState.debtBreakdown = data.breakdown;
            updateDebtDisplay();
            console.log(`📉 Total Word Debt: ${AppState.totalDebt}`);
        }
    } catch (error) {
        console.error('Error loading debt data:', error);
    }
}

/**
 * Update Word Debt display
 */
function updateDebtDisplay() {
    if (!Elements.wordDebtBtn) return;

    // Label plus a separate <span> for the number, so CSS can colour it red
    // while debt > 0 (see .debt-badge:not(.debt-clear) .badge-amount)
    Elements.wordDebtBtn.textContent = 'Word Debt:  ';
    const debtAmount = document.createElement('span');
    debtAmount.className = 'badge-amount';
    debtAmount.textContent = AppState.totalDebt;
    Elements.wordDebtBtn.appendChild(debtAmount);

    // Yellow while there is debt; green when it is 0 or negative
    Elements.wordDebtBtn.classList.toggle('debt-clear', AppState.totalDebt <= 0);

    // Populate dropdown
    if (Elements.wordDebtDropdown) {
        Elements.wordDebtDropdown.innerHTML = '';

        if (AppState.debtBreakdown.length === 0) {
            Elements.wordDebtDropdown.innerHTML = '<div class="debt-empty">No debt records! 🎉</div>';
        } else {
            AppState.debtBreakdown.forEach(item => {
                const div = document.createElement('div');
                div.className = 'debt-item';

                // Determine color class based on debt value
                // Positive debt (missed quota) = red
                // Negative debt (exceeded quota) = green
                // Zero = neutral
                let debtClass = 'debt-amount';
                let displayDebt = item.debt;

                if (item.debt < 0) {
                    debtClass = 'debt-amount debt-surplus';  // Green - exceeded quota
                } else if (item.debt > 0) {
                    debtClass = 'debt-amount debt-deficit';  // Red - missed quota
                } else {
                    debtClass = 'debt-amount debt-neutral';  // Neutral - exactly on target
                }

                // Format date label
                const dateLabel = item.date;

                div.innerHTML = `
                    <span class="debt-date">${dateLabel}</span>
                    <span class="${debtClass}">${displayDebt}</span>
                `;
                Elements.wordDebtDropdown.appendChild(div);
            });
        }
    }
}

/**
 * Toggle Debt Dropdown
 */
function toggleDebtDropdown() {
    const isVisible = Elements.wordDebtDropdown.classList.contains('show');

    if (isVisible) {
        Elements.wordDebtDropdown.classList.remove('show');
        setTimeout(() => {
            Elements.wordDebtDropdown.style.display = 'none';
        }, 200); // Wait for animation
    } else {
        Elements.wordDebtDropdown.style.display = 'block';
        // Small delay to allow display:block to apply before adding class for animation
        setTimeout(() => {
            Elements.wordDebtDropdown.classList.add('show');
        }, 10);
    }
}

// ============================================
// Word Actions Functions
// ============================================

/**
 * Briefly enlarge the review counter badge to show its count changed
 */
function pulseReviewCounter() {
    Elements.reviewCounter.style.transform = 'scale(1.2)';
    setTimeout(() => {
        Elements.reviewCounter.style.transform = 'scale(1)';
    }, 200);
}

/**
 * Increment review counter for current word
 */
async function incrementReviewCounter() {
    if (!AppState.currentWord) return;

    try {
        const response = await fetch(`/api/words/${AppState.currentWord.id}/review`, {
            method: 'POST'
        });

        const data = await response.json();

        if (data.success) {
            // Update the display with new count
            AppState.currentWord.review_count = data.review_count;
            Elements.reviewCount.textContent = data.review_count;

            // Add visual feedback
            pulseReviewCounter();

            // Daily counter moves only when the server counted this word today
            // (once per word per day, however many clicks)
            if (data.daily_counted !== false) {
                incrementDailyCounter(AppState.currentWord.id);
            } else {
                AppState.countedWordIds.add(AppState.currentWord.id);
            }

            // Refresh the History dropdown so it shows today's date (selected)
            loadWordHistory(AppState.currentWord.id);

            console.log(`✅ Review count updated: ${data.review_count}`);
        } else {
            showError(data.error || 'Failed to update review count');
        }

    } catch (error) {
        console.error('Error incrementing review counter:', error);
        showError('Network error while updating review count');
    }
}

/**
 * Change category of current word
 */
async function changeWordCategory() {
    if (!AppState.currentWord) return;

    // Auto-save translation if editing
    if (AppState.isEditingTranslation) {
        await saveTranslation();
    }

    const newCategory = Elements.changeCategorySelect.value;

    if (!newCategory) {
        showError('Please select a category first');
        return;
    }

    if (newCategory === AppState.currentWord.category) {
        showError('Word is already in this category');
        return;
    }

    try {
        const response = await fetch(`/api/words/${AppState.currentWord.id}/category`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                new_category: newCategory
            })
        });

        const data = await response.json();

        if (data.success) {
            console.log(`✅ ${data.message}`);

            // A move onto a category the word was already in collapses two
            // entries into one. That is a deletion the user did not explicitly
            // ask for, so say so rather than letting a card quietly disappear.
            if (data.merged) {
                showToast(data.message);
            }

            // Increment daily progress counter (max once per word per day)
            incrementDailyCounter(AppState.currentWord.id);

            // Save current category before reloading
            const savedCategory = AppState.currentCategory;

            // Reload categories to update counts
            await loadCategories();

            // Restore category selection in dropdown
            if (savedCategory) {
                Elements.categorySelect.value = savedCategory;
            }

            // Navigate to next word in current category
            navigateWord(1);

        } else {
            showError(data.error || 'Failed to change category');
        }

    } catch (error) {
        console.error('Error changing category:', error);
        showError('Network error while changing category');
    }
}

/**
 * File the current word under an additional category, keeping the one it is in.
 *
 * The sibling of changeWordCategory(): same dropdown, same validation, but the
 * word is copied rather than moved. It stays on screen afterwards, because it is
 * still in the category being browsed and the current position is still valid.
 */
async function addWordToCategory() {
    if (!AppState.currentWord) return;

    // Auto-save translation if editing
    if (AppState.isEditingTranslation) {
        await saveTranslation();
    }

    const newCategory = Elements.changeCategorySelect.value;

    if (!newCategory) {
        showError('Please select a category first');
        return;
    }

    if (newCategory === AppState.currentWord.category) {
        showError('Word is already in this category');
        return;
    }

    try {
        const response = await fetch(`/api/words/${AppState.currentWord.id}/categories`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                new_category: newCategory
            })
        });

        const data = await response.json();

        if (data.success) {
            console.log(`✅ ${data.message}`);

            refreshDailyCounter(AppState.currentWord.id);

            // The endpoint returns the full list, so the pill row updates from
            // the response without refetching the word.
            AppState.currentWord.categories = data.categories;
            renderWordCategories(data.categories);

            const categories = (data.categories || []).join(', ');
            showToast(`Added "${AppState.currentWord.word}" to ${newCategory} — now in ${categories}`);

            // Save current category before reloading
            const savedCategory = AppState.currentCategory;

            // Reload categories to update counts
            await loadCategories();

            // Restore category selection in dropdown
            if (savedCategory) {
                Elements.categorySelect.value = savedCategory;
            }

            // The word is still in the category being browsed, so it stays on
            // screen and nothing is re-fetched.

        } else {
            // Check if this is a duplicate word error
            if (data.duplicate) {
                // Show popup warning for duplicate
                showError(data.error || 'This word already exists in the target category');
            } else {
                showError(data.error || 'Failed to add category');
            }
        }

    } catch (error) {
        console.error('Error adding category:', error);
        showError('Network error while adding category');
    }
}

/**
 * Delete current word
 */
async function deleteCurrentWord() {
    console.log('🗑️ deleteCurrentWord initiated');
    if (!AppState.currentWord) return;

    const wordId = AppState.currentWord.id;
    const wordText = AppState.currentWord.word;
    const currentCategory = AppState.currentWord.category;

    try {
        const uniqueCheckResponse = await fetch(`/api/words/${wordId}`);
        const uniqueCheckData = await uniqueCheckResponse.json();

        if (!uniqueCheckData.success) {
            showError(uniqueCheckData.error || 'Failed to check word before deletion');
            return;
        }

        if (uniqueCheckData.is_unique) {
            // Only one record for this word - simple confirmation
            const confirmationMsg = `Are you sure you want to delete "${wordText}"? It is the only record in the Vocab.`;
            if (confirm(confirmationMsg)) {
                await performDelete(wordId, [currentCategory]);
            }
        } else {
            // Word exists in multiple categories - let the user pick which ones
            showDeleteWordModal(wordId, wordText, currentCategory, uniqueCheckData.other_categories);
        }
    } catch (e) {
        console.error('Error checking word uniqueness:', e);
        showError('Network error while checking word before deletion');
    }
}

/**
 * Show the delete confirmation modal with a checkbox per category the
 * word belongs to, so the user can pick exactly which one(s) to remove.
 */
function showDeleteWordModal(wordId, wordText, currentCategory, otherCategories) {
    const allCategories = [currentCategory, ...otherCategories];

    Elements.deleteWordMessage.textContent = `Word "${wordText}" exists in ${allCategories.length} categories. Choose which one(s) to delete it from:`;

    Elements.deleteCategoryList.innerHTML = allCategories.map((cat, index) => `
        <label class="category-checkbox-item">
            <input type="checkbox" value="${escapeHTML(cat)}" ${cat === currentCategory ? 'checked' : ''} data-index="${index}">
            <span>${escapeHTML(cat)}${cat === currentCategory ? ' (current)' : ''}</span>
        </label>
    `).join('');

    Elements.confirmDeleteWordBtn.onclick = async () => {
        const checked = Array.from(
            Elements.deleteCategoryList.querySelectorAll('input[type="checkbox"]:checked')
        ).map((input) => input.value);

        if (checked.length === 0) {
            showError('Select at least one category to delete from');
            return;
        }

        closeDeleteWordModal();
        await performDelete(wordId, checked);
    };

    Elements.deleteWordModal.style.display = 'flex';
}

/**
 * Close the delete confirmation modal
 */
function closeDeleteWordModal() {
    Elements.deleteWordModal.style.display = 'none';
    Elements.deleteCategoryList.innerHTML = '';
}

/**
 * Perform actual deletion from the given list of categories
 */
async function performDelete(wordId, categories) {
    try {
        const params = new URLSearchParams({ categories: categories.join(',') });
        const response = await fetch(`/api/words/${wordId}?${params.toString()}`, {
            method: 'DELETE'
        });

        const data = await response.json();

        if (data.success) {
            await handleDeleteSuccess(data.message);
        } else {
            showError(data.error || 'Failed to delete word');
        }

    } catch (error) {
        console.error('Error deleting word:', error);
        showError('Network error while deleting word');
    }
}

/**
 * Handle successful deletion - reload categories and navigate
 */
async function handleDeleteSuccess(message) {
    console.log(`✅ ${message}`);

    refreshDailyCounter(AppState.currentWord.id);

    // Save current category before reloading
    const savedCategory = AppState.currentCategory;

    // Reload categories to update counts
    await loadCategories();

    // Restore category selection in dropdown
    if (savedCategory) {
        Elements.categorySelect.value = savedCategory;
    }

    // Load the same index (which will now show the next word)
    if (savedCategory && AppState.totalInCategory > 1) {
        // If we deleted the last word, go to previous
        if (AppState.currentIndex >= AppState.totalInCategory - 1) {
            AppState.currentIndex = Math.max(0, AppState.currentIndex - 1);
        }
        await loadWord(savedCategory, AppState.currentIndex);
    } else {
        // No more words in this category
        Elements.wordCard.style.display = 'none';
        Elements.welcomeMessage.style.display = 'block';
        setHeaderControlsVisible(false);
        AppState.currentCategory = null;
        forgetLastWord();
        Elements.categorySelect.value = '';
    }
}


// ============================================
// Utility Functions
// ============================================

/**
 * Escape HTML to prevent XSS attacks
 */
function escapeHTML(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ============================================
// Console Welcome Message
// ============================================
console.log(`
╔════════════════════════════════════════╗
║   Easy Vocab Vocabulary Learning App   ║
║         Frontend Initialized           ║
╚════════════════════════════════════════╝
`);
