# Changelog


## [Unreleased]
### Changed
- **Faster Example Sentences**: with Gemini-3.5-Flash-Lite (the default), Generate now writes an example sentence in about half the time in local tests, because the model no longer spends time thinking first. Hydrogen sentences and translations are unchanged.
- **Stricter Exact Search For Words**: a search in quotes such as `'nuts'` no longer matches longer words such as *beer nuts*, *mixed nuts* and *nuts-and-bolts*. Capitals no longer matter, a comma-separated alternative counts, and notes in brackets are ignored. Searching translations works as before.
- **Translations Show The Word Type**: Generate now words the Chinese so you can see the part of speech, so an adjective ends in 的 (象征的 rather than 象征着) and an -ed or -ing word that can be an adjective is translated as one. Translations you already saved don't change.
- **Faster First Visit**: the welcome page now opens sooner when the app hasn't been used for a while. The server no longer loads its AI library or opens every database connection before showing the page; the AI library loads in the background just afterwards. Fonts come from the app instead of Google, and the daily count and word debt load when you open your first word.
- **Rose Pink Search Box On Phones**: on screens 768px wide or less the search field is now soft rose pink (`#FF9EBB`) with dark rose text instead of green, in every GUI theme and in dark mode. Desktop widths are unchanged.
- **Plain Image Button Labels**: in the Add New Word popup, the Attach Image and Generate Image buttons no longer have an icon in front of the text. The ✅ still appears once an image is attached.
- **Forgetting-Curve Quiz For AI_CS (Trial)**: on the quiz page, choosing the AI_CS category now asks the words you are most likely to have forgotten first, up to 25 a day, plus up to 4 random words new to the quiz. Remembering a word lengthens its gap (doubled for flashcards, 1.5 times for multiple choice, 7 days for a first correct answer). A missed word comes back once after about 5 other words and again the next day. Both quiz modes count, and words come due at midnight in your timezone instead of about 10 hours late. Other categories choose words as before.
- **Example Sentences After You Answer**: the quiz now shows a word's example sentences only after you answer, so they can't give the meaning away. This applies to flashcards and multiple choice.
- **Edit In Vocabulary Uses The Same Tab**: the quiz's Edit in Vocabulary button now opens the word in the tab you are in instead of a new one, so Quiz Me there brings you back to your quiz.
- **Quicker Add After A Search**: when a search finds nothing, the translation and example sentence now start generating straight away, so the Add Word card has them sooner. Each such search uses Gemini, even if you don't add the word.
### Security
- **Debugger Off On Local Runs**: running the app on your own computer no longer offers the in-browser debugger, which could run code on that computer for anyone on the network who got past its PIN. Auto-reload and phone access work as before; the live site is not affected.
- **Safer Packages**: upgraded the packages that open uploaded images (Pillow), run the web server (Flask, Werkzeug), talk to the database (MySQL connector) and read settings (python-dotenv), because the old versions had known security flaws. The app works as before.
- **Login Limit**: the login page now allows 6 requests a minute per IP address instead of 5. A new firewall rule also caps sign-in attempts at 6 a minute, counted by Vercel in each region, so reaching a different server there does not reset the count.
### Fixed
- **Word Today After Category Changes**: the Word Today badge now shows the saved count after you delete a word from a category or add it to one. Adding a word to another category is now saved to that count; before, the badge went up but the count was lost on reload, and a later delete of that word did not move the badge.
- **Readable Search Text In Dark Mode**: on desktop, text typed in the vocab page's search box is now light on a dark field in dark mode, like the other text fields. In the Duolingo theme the typed text used to be black on a dark green field, and in the Default theme the box stayed white. The other themes look the same.
- **Save IPA From The Phone Keyboard**: when you edit a word's IPA on a phone, the key at the bottom right of the keyboard now saves the change, whether it shows as Go or Next. Next used to leave the box without saving. Tapping outside the box still discards the edit.
- **Missed Quiz Words Come Back First**: in AI_CS, words you missed last time are now asked before the other due words, so the limit of 25 a day can't push them to a later day.
- **Quiz Mode No Longer Gets Stuck**: in AI_CS, when Gemini can't write answer options for a word, Retry now moves on to the next word and tries that one again at the end. Before, it kept asking for the same word.
- **Add Image Buttons On Phones**: in the Add Image popup, Generate, Save Image and Cancel now fit on one row with their full text showing; before, Save Image and Cancel were cut off. On phones the buttons are a little smaller and Generate / Regenerate have no icon, and the popup now sits in the middle of the screen. Desktop is unchanged.
### Added
- **"I Was Wrong" On Flashcards**: after you click Remember and see the meaning, an I was wrong button lets you change the answer to Not Remember, in every category.
- **Come Back To Your Quiz**: leaving the quiz to edit a word, open Settings or do anything else no longer ends the session. Quiz Me brings back the same word as you left it, answered or not, with your edit applied, and keeps your session count and the missed words still to come. This works in the same browser tab until the end of the day.
- **Quiz Remembers Your Choices**: the quiz opens with the category, Quiz Mode setting and word filter you last used on that device, even after closing the browser.


## [5.3] - 2026-12-13
*One-click IPA, generated word images and more varied sample sentences*
### Changed
- **One-Click IPA**: on the vocab page, clicking the grey IPA button now generates the word's American IPA with Gemini-3.5-Flash-Lite, saves it, shows it beside the word and turns the button green. Clicking a green button opens the box to edit it (press Enter to save), and never regenerates it; clear the box and press Enter to remove the IPA and generate again. A word with no IPA can no longer be typed in by hand until one has been generated.
- **More Varied Sample Sentences**: Generate now shows Gemini the sample sentences a word already has and asks for a different situation and sentence structure, so clicking it again no longer gives near-copies. The first sentence for a word works as before.
### Added
- **Generate An Image Of The Word**: a new ✨ Generate Image button next to 📷 Attach Image in the Add New Word popup, and a ✨ Generate button in the Add Image popup (opened from a word's image button, Replace or Add another), ask Gemini-3.1-Flash-Lite-Image for a simple, realistic photo of the word, using its Chinese translation to pick the right meaning. It takes about 5 seconds. The picture shows as a preview first: Save Image (or Attach Image for a new word) keeps it, 🔄 Regenerate draws another, and Cancel keeps nothing. Pictures are about 640 pixels wide, so they load quickly.


## [5.2] - 2026-12-12
*Faster AI generation and sentences that use the word*
### Changed
- **Faster Default AI Model**: Generate (translation, Chinese to English and sample sentence, and the auto-fill for a new word) now uses Gemini-3.5-Flash-Lite by default instead of Gemini-4-Hydrogen. In a test on 25 saved words, translations came back in about 0.8 s instead of 2.4 s and sample sentences in about 1.8 s instead of 2.3 s. Flash-Lite now writes the sentences that explain what a noun is, and Gemini-4-Hydrogen, still in both dropdowns, writes the plain IELTS-level sentence. When both suggested translations are the same ("瀑布，瀑布"), only one is shown.
- **Example Sentence With The Translation**: when you add an English word from an empty search, the app now generates one example sentence at the same time as the 2 Chinese translations, so the Sample Sentence box is filled in too. If one of the two fails, the other is kept and the message says which failed. Chinese and other non-English words are unchanged.
- **Messages Fade Away By Themselves**: on the vocab page, messages such as "Word is already in this category" or "Failed to save" now show in a popup in the middle of the screen that fades away after 2 seconds if you don't click OK. While the mouse is over it (or your finger is on it on a phone) it stays up, and Esc closes it. Works on desktop and mobile. Delete confirmations still wait for your answer.
- **Faster AI Generation**: Generate for translations and sample sentences, and the multiple-choice quiz's answer options, now answer up to about a second sooner. The app keeps its connection to Gemini open between requests instead of setting up a new one for every call. Same models, same prompts, same results.
- **Yellow Bars In Review History**: on the Settings page, days below the daily target are now pure yellow (`#FFFF00`) instead of blue, in every GUI theme and in dark mode. The target line is darker and thicker so it still stands out over the bars (pink in Cyberpunk). Days that reached the target stay green.
- **Instant Quiz Mode Switch**: on the quiz page, switching from flashcards to Quiz Mode now shows the first multiple-choice question at once instead of after about a second. The page gets it ready in the background while you study flashcards, and again after you change the category or filter. When you come back to the tab (for example after Edit in Vocabulary), any question fetched ahead is fetched again, so an edited meaning is never shown out of date.
### Fixed
- **Sample Sentences Always Use The Word**: Generate sometimes returned a sentence that described a word without using it (for "populist", one about a politician's promises). The app now checks every generated sentence and asks Gemini again, up to 3 tries, if the word is missing. If all 3 miss, you see an error and nothing is added. The Gemini-3.5-Flash-Lite instructions now also insist on the word itself, for nouns too, so this should rarely happen. Plurals, past tense and other ordinary forms count ("gave up" for "give up"), as do phrases such as "pat sb. on the back". Chinese words are not checked, and sentences already saved are not changed.
- **No Underline On Button Links**: the Settings button (vocab page and quiz page) and any other button-style link no longer show the browser's default underline, in every state and GUI theme.
- **Empty Sample Sentence Hint**: when a word has no sample sentences, the hint now reads "Click Generate to add some." instead of "Click Edit to add some."
- **Move The Cursor In The Search Box On Phones**: tapping the search box selects the whole word only on the tap that opens it; tapping again places the cursor where you tap, so you can edit part of the word. Desktop clicks still select the whole word.
### Added
- **IPA Next To The Word**: when a word has IPA, it now shows beside the word, before the pencil button, in smaller muted text, exactly as saved. It updates as soon as you save the IPA. On phones it sits on its own line below the word, above the edit buttons. The IPA button still opens the editor.
- **Paste Images On Phones**: on screens 768px wide or less, the Add Image popup (for an existing word and for a new word) can now take a pasted image: copy an image, long-press the box and tap the phone's Paste option, then save. It works on the https site and on a plain-http address. Desktop is unchanged: Ctrl+V still works.


## [5.1] - 2026-12-03
*Phone search box and single-quote search*
### Changed
- **Green Search Box On Phones**: on screens 768px wide or less the search field is green (`#27F568`) with dark text, in every GUI theme and in dark mode. Desktop widths are unchanged.
### Added
- **Single Quotes In Exact Search**: `'techno'` and `‘techno’` now work like double quotes, so Add on an empty result no longer puts the quotes into the new word. Quotes only count as a matching pair at both ends, so `don't` and `'tis` are searched as typed.


## [5.0] - 2026-11-30
*Themes refresh and the Easy Vocab name*
### Changed
- **App Name**: the browser tab titles (vocab, quiz and settings pages), the Chrome extension ("Add to Easy Vocab") and the console and startup banners now say "Easy Vocab" instead of "BKDict". Internal names (localStorage keys, the `bkdict_db` database, backup files) are unchanged.
- **Welcome Page**: the control panel shows only Add New Word and Quiz Me on the welcome page, centred together (side by side on phones); Import XML and Settings come back once a word list is open. A word added from the welcome page now opens straight away. The "Your Vocabulary Learning Companion" tagline takes the heading's font and colour in each theme (Cyberpunk keeps its monospace font).
- **Duolingo Theme Upgrade**: the Duolingo-like theme now follows the Duolingo app: flat buttons with a solid darker bottom edge that sink when pressed, white outlined cards with a thick bottom edge, outlined dropdowns and fields, pill badges and heavier rounded type, with a lowercase title. Colours and page layout are unchanged. The vocab page also gets artwork in `static/images/dlguo/`: Duo on the welcome card (and waving in the header on the word view), and the town on a strip of grass at the foot of the page (the header artwork is hidden on phones).
- **Coral Neo Theme**: the Glassmorphism theme is now "Coral Neo", a neumorphic look after a navy and coral UI kit: a light grey surface with large raised cards and inset wells, navy buttons, dropdowns and badges, and a coral-red gradient for the main actions. Dark mode keeps the same look on a slightly dimmer surface. The theme key and file keep the name `glassmorphism`, so saved selections carry over.


## [4.1] - 2026-11-25
*Gemini-written quiz options and word-debt credit*
### Changed
- **Word Debt Can Go Negative**: debt is no longer floored at 0, so a surplus banks as credit (a negative number such as `-2`) and later missed days draw it down. The live count on the page follows the same rule as the server total.
### Added
- **Gemini-Written Quiz Options**: the wrong choices in multiple-choice mode are written by Gemini (`GEMINI_QUIZ_MODEL`, default `gemini-3.5-flash-lite`, about 1 to 5 s) as other members of the right answer's group, in its format: for `蓝色的` they write `黄色的`, `红色的`, `绿色的`; a word with no natural group gets words from the same topic. The group is taken from the answer's first (main) meaning, and the word's category in your list is sent as a topic hint. A word with `adj.` gets `adj.` options and a word with no prefix gets options with none, so the format never gives the answer away. Options that are a shade or near-synonym of the answer, or repeat one of its meanings of three or more characters (`浅蓝色的` next to `蓝色的`), are dropped, so a question can show fewer choices than the setting. The next question is fetched while you answer the current one, so the wait is mostly hidden. There is no database fallback: if Gemini fails, times out (8 s) or gives nothing usable, it is tried once more, and then the question shows "Couldn't generate the answer options. Please try again." Multiple-choice mode therefore needs `GOOGLE_API_KEY`; flashcard mode does not.
### Removed
- **Unused API Routes**: `GET /api/category/<category>/count`, `POST /api/upload` (the Import button uses `/api/upload-local`) and the path form `GET /api/words/<category>` (the page uses `/api/words-query?category=…`, which stays). Nothing in the app called them.


## [4.0] - 2026-11-23
*Settings page and Chrome extension*
### Changed
- **Word Debt Badge**: now matches the Word Today badge in size and style in every theme: yellow while there is debt (or the daily target is unmet), green when debt is 0 or below (or the target is met), with the number in red while yellow. The gap after each label is also wider.
- **Purple Quiz Me and Add Image**: both buttons are purple in every theme (Cyberpunk gets a new neon purple, Ghibli uses its lavender), and the Add Image button in the image window matches them.
- **CI On Pull Requests**: the Ubuntu and Windows test jobs also run on every pull request into `development`. Only a push to `development` can merge into `main`.
### Fixed
- **Settings Link Returns To Your Word**: the "← Vocabulary" link on the Settings page reopens the word you left (remembered per tab) instead of the Welcome message. A fresh visit still opens on Welcome.
- **Settings Timezone On Windows**: `tzdata` is now in `requirements.txt`, so the Settings timezone works on Windows, where the Windows CI job had been failing.
### Added
- **Settings Page**: a new `/settings` page, reached from a Settings button on the vocab and quiz pages, for the daily target, turning word debt on or off, the debt start date, the timezone and the quiz session length. Values live in an `app_settings` table that is created on startup or on first save; a missing table, row or bad value falls back to the previous defaults.
- **Welcome Page Shortcuts**: pressing Enter on the welcome page does the same as clicking "Enter" (ignored while typing, on a focused button, with a window open, or on key repeat), and clicking the app title on the vocab page returns to the welcome page.
- **Chrome Extension**: the `chrome-extension/` folder (Manifest V3, loads in Chrome and Edge) adds a right-click "Add to BKDict" menu (renamed "Add to Easy Vocab" in 5.0): highlight a word anywhere and the local app's Search box is filled and searched. It reuses an open vocab tab or opens `http://127.0.0.1:5001/`, shows a notification if the app is not running, and keeps the word for 5 minutes if you are not logged in. It uses the app icon and shows a coloured toolbar icon. Install steps are in `chrome-extension/README.md`.


## [3.1] - 2026-11-22
*Small follow-ups*
### Changed
- **Comma In Translations**: generated translations are joined with the Chinese comma instead of a semicolon, matching the Gemini prompt, in both the edit-translation and Add New Word flows.
### Fixed
- **Squeezed Category Pill**: resizing the window while editing a word no longer shrinks the category pill to a vertical sliver; it keeps its last good alignment and re-aligns when editing ends.


## [3.0] - 2026-11-17
*Visual overhaul: Ghibli-style and Cyberpunk themes*
### Changed
- **Ghibli-Style Theme**: the Minimalist theme is now a hand-drawn cartoon countryside (sky, clouds, hills, a red gate, cream cards with ink outlines). The quiz page always uses this look, and dark mode is now one setting shared by both pages (`bkdict-theme`). The theme key and file keep the name `minimalist`, so saved selections carry over.
- **Cyberpunk Theme Upgrade**: neon HUD look on the vocab page (navy background, cut-corner panels, outlined neon buttons, Orbitron/Rajdhani fonts, dark dropdowns and windows). The Add New Word window title is now readable in Cyberpunk and Glassmorphism, and the review counter matches the IPA button beside it.
### Fixed
- **Category Move Counts As A Review**: moving a word to another category now bumps its review count and last-reviewed date (once per word per day, like other edits), so the history date and the counter no longer disagree.


## [2.2] - 2026-11-15
*Images in MySQL and a hardening pass*
### Changed
- **Static File Caching**: CSS, JS, theme and favicon URLs now carry a `?v=<content hash>` and are cached for a year by the browser and Vercel's CDN, so repeat page loads no longer fetch them through the Python function. Editing a file changes its hash, so changes still appear at once.
- **Sentry Sampling**: `SENTRY_TRACES_SAMPLE_RATE` now defaults to `0.5` (was `1.0`), halving the requests that wait on a Sentry upload.
- **Full Backups**: `scripts/backup_db.py` now also saves `categories`, `daily_word_reviews` and every stored word image (as files next to the JSON).
- **Word Images In MySQL**: word images are stored in a `word_images` table and served by `GET /api/word-image/<filename>` behind the login, instead of the gitignored `static/images/word_images/` folder, which Vercel could not write to or serve. Images now show on the deployed site and never enter git. Uploading writes the bytes in the same transaction as the word update.
- **Example-Sentence Models**: the example-sentence prompt depends on the Gemini model (`utils/sample_prompts.py`). `gemini-4-hydrogen` (now the default) writes a sentence that explains a noun or noun phrase and a plain daily-life sentence for any other word, at about B1-B2 level; `gemini-3.5-flash-lite` and any other name write a plain IELTS band 6-7 sentence. Both model dropdowns offer only those two.
### Security
- **Session Key Check**: on Vercel the app refuses to start if `SECRET_KEY` is missing or a public placeholder, instead of signing sessions with a value from the repo.
### Fixed
- **Latest-Edits Order**: reviewing a word no longer stamps its edit time 10 hours ahead, so a word reviewed hours ago no longer sorts above one edited just now. Words reviewed before this fix keep their old stamp until next edited or reviewed.
- **Leftover Images**: deleting a word, deleting a category or merging two entries now removes stored image bytes that no word uses any more.
- **Text Shown As Text**: quiz example sentences and the "word already exists" message are no longer inserted as HTML; a category name containing `'` no longer breaks the Go to Word button.
- **Arrow-Key Navigation**: holding an arrow key can no longer end on the wrong word when responses arrive out of order.
- **Silent API Errors**: routes that answer with a JSON 500 now write the traceback to the server log and report it to Sentry.
### Added
- **Swipe To Change Word**: on the vocab page a touch or pen swipe left or right on the word card goes to the next or previous word, like the Previous/Next buttons (an open translation edit is saved first). A swipe needs 60px of travel and must be mostly horizontal, so scrolling, pinch-zoom, mouse drags and text selection are unaffected.


## [2.1] - 2026-11-09
*Search upgrades*
### Changed
- **Search Label**: each letter of "Search:" has its own colour (brighter in dark mode) and is extra bold, and the words Category, Sort and Search in the filter row are 10% larger.
- **Add From Search**: clicking Add on a search with no results auto-translates only English queries; a Chinese query goes into the Translation box and the English word is generated from it. Any other query just opens the Add New Word window with the word filled in.
### Fixed
- **Category Pills After Go To Word**: after Go to Word on the "word already exists" warning, the card now shows the existing word's own category pills and position, so Move no longer fails with "Word is already in this category" and Next/Previous land correctly.
- **Review Badge Updates At Once**: saving a changed translation or sentence updates and pulses the review badge straight away instead of after a refresh, and an unchanged re-save leaves it alone. Clicking the badge reports whether the daily counter moved and writes one history entry per day.
### Added
- **Exact Search**: a search wrapped in double quotes (`"techno"` or `“techno”`) matches that exact term: case-sensitive and whole word only, in the word or its translation. Only Latin letters and digits join a word, so `"techno"` finds *techno-pop* and *techno's* but not *technology* or *Techno*, and Chinese characters count as breaks. The results header shows "(exact match)", and Add on an empty result fills in the term without its quotes. A lone quote or mismatched pair is searched as typed. Unquoted search is unchanged.


## [2.0] - 2026-11-01
*Locked-down API, monitoring and a faster translation*
### Changed
- **Faster Translation**: Gemini calls now use low reasoning effort (`GEMINI_REASONING_EFFORT`, default `low`), cutting a translation from roughly 10-50 seconds to about 2 seconds with the same quality. If a model rejects the setting the call is retried without it. Set the variable empty to restore each model's default.
- **Phone Layout Of The Vocab Page**: on phones the theme picker and dark-mode toggle sit on their own row under the title, Category, Sort and Search share one left edge at full width, the Search field and button match in height, and the Move / Add to Category / Delete and generate rows use equal full-width controls. Desktop is unchanged.
### Security
- **API Login Required**: every `/api/*` route now answers `401` to a logged-out request when `SITE_PASSWORD` is set. Before this only the `/` and `/quiz` pages checked the login, so anyone could call the API directly to read, edit or delete words or use the Gemini key. With no password configured access stays open, as before.
### Added
- **Optional Monitoring**: Sentry (errors, request timing) and Langfuse (Gemini call traces) turn on only when their keys are set in `.env` or on Vercel. Both are forced off under `SKIP_DB=true`, and a missing package or unreachable service never breaks a request.
### Removed
- **Poe Leftovers**: `.env.example` listed `POE_API_KEY`, `POE_MODEL` and `POE_TEMPERATURE`, which nothing read, and not the Gemini variables the app uses. It now lists `GOOGLE_API_KEY`, `GEMINI_MODEL` and `GEMINI_TEMPERATURE`, and the Poe mentions in comments are gone.


## [1.6.1] - 2026-02-09
### Added
- **Login Rate Limiting**: Added brute force protection on login page (5 attempts/minute per IP) using Flask-Limiter.

### Security
- Prevents password guessing attacks by temporarily blocking IPs after failed login attempts.


## [1.6.0] - 2026-02-02
### Fixed
- **Word Debt Timezone**: Fixed word debt calculation to use AEST timezone (UTC+10) instead of server time, ensuring consistent dates between local and Vercel deployments.
- **Daily Counter Sync**: Daily review counter now syncs to database for all actions: add, review, edit, and delete. Previously only "add word" was tracked.
- **Mobile Modal Display**: Fixed "Add New Word" modal on mobile (Galaxy S23) where submit button was cut off. Modal is now scrollable with sticky footer.

### Added
- **Word Deduplication**: Each word now counts only once per day toward the daily counter, preventing duplicate increments.
- **GitHub Actions CI/CD**: Added automated testing on Windows/Ubuntu and auto-merge to main branch when tests pass.

### Changed
- **Daily Counter Architecture**: Replaced MySQL trigger with explicit Python code for reliability across deployments.


## [1.5.0] - 2026-01-25
### Added
- **Docker Support**: Added Docker files to run the app in WSL2 environment.
- **Add Word from Search**: Added "Add Word" button in search results panel for quick word addition.
- **Word Uniqueness Check**: Added confirmation dialog showing if a word is the only record when deleting.

### Fixed
- **Mobile Category Display**: Fixed category dropdown not appearing on mobile devices.
- **Vercel Environment Detection**: Improved detection logic to correctly identify Vercel deployment environment.
- **Environment Badge**: Fixed frontpage badge to show correct environment (Local/Cloud).

### Changed
- **Default Review Count**: New manually added words now start with review_count = 2.
- **UI Layout**: Swapped control row and word section positions for better UX.
## [1.4.0] - 2026-01-09
### Added
- **Mobile Responsive**: Added mobile responsive design for improved readability in low-light environments. 
- **Translation Search**: Added translation search function to search words translations in entire MySQL DB. 
- **New Vocabulary Category**: Added a new vocabulary category for better classification of vocabulary.


## [1.3.0] - 2025-12-28
### Added
- **Dark Mode**: Added dark mode toggle for improved readability in low-light environments.
- **New Vocabulary Category**: Imported December 2025 vocabulary into `202512_New` category.

### Changed
- **AI Model Upgrade**: Upgraded to `gemini-3-flash` for improved performance and response quality.
- **UI Improvements**: Minor user interface enhancements.

### Repository
- **GitHub Publication**: Cleaned up repository for public release.
- **Security**: Removed unnecessary files (xml data, database backups, configuration) from version control.
- **Documentation**: Updated README with improved setup instructions.


## [1.2.0] - 2025-12-07
### Added
- **Poe API Integration**: Replaced Gemini API with Poe API for generating sample sentences.
  - Implemented using OpenAI SDK (`fastapi-poe` was considered but OpenAI SDK was chosen for simplicity).
  - Added configuration for `POE_API_KEY`, `POE_MODEL` (default: `Claude-Haiku-4.5`), and `POE_TEMPERATURE`.
- **UI Improvements**: Added word count display to the "Move to Category" dropdown (e.g., "Category Name (123)").

### Fixed
- **Daily Badge Bug**: Fixed an issue where adding a new word did not increment the daily progress counter (via `bugfix/adding_word_no_count`).
- **Poe Model Name**: Corrected model name from `Claude-3.5-Haiku` to `Claude-Haiku-4.5`.

## [1.1.0] - 2025-12-06
### Changed
- **Server Port**: Changed default Flask server port to 5001.
- **Word Debt Calculation**: 
  - Refined logic to calculate debt for every natural day (including days with no activity).
  - Debt starts calculating from the earliest record in the database.
  - Dropdown now displays the past 20 days starting from **yesterday** (today is excluded as reviews are ongoing).
  - Added color coding: Red for debt (missed quota), Green for surplus (exceeded quota).

### Added
- **Word Debt Dropdown**: Added detailed daily breakdown to the Word Debt UI.

## [1.0.0] - 2025-11-20
### Added
- Initial release of EasyVocab Vocabulary Builder.
- Basic CRUD operations for words.
- Category management.
- Gemini API integration (initial version).
