# Development plan — v2

The engineering plan for building what [product-v2.md](product-v2.md) specifies. It gives the technical decisions, the phases in build order, the tasks in each phase with the files they touch, and the condition for calling each phase finished.

Written on 2026-10-13 against the code as it stood that day. [features.md](features.md) describes the current behaviour; [technical.md](technical.md) describes the current architecture, though parts of it predate the crawler and embedding work.

There are no time estimates here. Phase 2's crawl is the only item whose length is set by something other than effort: it runs for weeks whatever we do.

## 1. Starting point

Facts about the codebase that shape the plan:

- **The repository has no commits.** Everything is untracked on `master`.
- **No automated tests exist.** Every `tests.py` is an empty stub.
- **SQLite is the database.** Search is substring matching (`icontains`) on a `normalized_text` column, ranked in Python.
- **Embeddings are JSON arrays** on `Document.embedding`, compared in Python. `DocumentChunk` exists and is unused.
- **The crawler runs as a daemon thread** inside the web process ([crawler.py](../backend/apps/ingestion/crawler.py)). A server restart kills a running crawl.
- **Streaming uses the Django development server.** Search and chat hold a connection open per request.
- **Chat is single-turn** and sends the first 1,500 characters of each source ([services.py](../backend/apps/rag/services.py)).
- **The extension's UYAP request and field mapping are unverified guesses** ([uyap-api.js](../extension/content/uyap-api.js)).
- **Tier is a field on `User` with no enforcement.** There is no billing, no quota, no email sending, no password reset.

## 2. Technical decisions

These are proposals. Each one is settled in Phase 0 before work that depends on it starts.

| Area | Proposal | Reason |
|---|---|---|
| Database | PostgreSQL 16 | Needed for full-text search and vector search at a million documents. |
| Full-text search | PostgreSQL `tsvector` with the built-in `turkish` configuration, plus the existing diacritic-folded column for typed-without-accents queries | Gives stemming and ranked matching without a separate search server. Revisit a dedicated engine only if latency targets are missed. |
| Vector search | `pgvector` with an HNSW index on a document-level embedding | One store for text and vectors. |
| Embedding model | Keep `intfloat/multilingual-e5-small` (384 dimensions) for launch | Already integrated and self-hosted. A quality comparison against larger models belongs with the Phase 4 benchmark, when there is something to measure with. |
| Passage retrieval | Split and rank passages at query time, for the top documents only | Storing passage vectors for a million decisions means tens of millions of vectors. Ranking passages of the 10 to 20 retrieved documents on the fly avoids that and needs no backfill. |
| Background jobs | Celery with Redis, Celery Beat for schedules | Crawls must survive restarts, be resumable, and run on a schedule. |
| Web server | ASGI (uvicorn) behind a reverse proxy | Streaming responses tie up one synchronous worker each. |
| File storage | S3-compatible object storage | Uploaded documents and generated exports must not live on the web server's disk. |
| Backend tests | pytest, pytest-django, factory_boy, respx for mocking `httpx` | The adapters and providers all use `httpx`. |
| Browser tests | Playwright | |
| CI | GitHub Actions | |
| Local environment | Docker Compose for PostgreSQL, Redis and object storage | Removes the dependence on one Windows machine's disk and memory limits recorded in `product.md` §14.2. |
| Email | A transactional email provider, chosen in Phase 7 | Needed for verification, password reset and reminders. |
| Payments | A Turkish provider (iyzico is the usual choice), chosen in Phase 7 | |

## 3. Phases

Phases are in dependency order. Section 4 says what can run side by side.

### Phase 0 — Foundations

**Goal:** a repository, a database and a job runner that the rest can be built on.

**Status:** built on the `phase-0-foundations` branch. Two items are open: pushing to the remote, and seeing the CI workflow pass on GitHub, which cannot happen until the push.

- [x] Review what should not be committed: `frontend/.env.cftunnel` and `admin_index_debug.html` are now ignored. `frontend/.env.tunnel` holds no secret and is kept.
- [x] Make the first commit. Rename `master` to `main`.
- [ ] Push to the remote.
- [x] Add a Compose file with PostgreSQL (with `pgvector`), Redis and an S3-compatible store ([docker-compose.yml](../docker-compose.yml)).
- [x] Split settings into base, development, test and production ([config/settings/](../backend/config/settings/)). Production refuses to start without its secrets.
- [x] Switch the database to PostgreSQL. All existing migrations applied unchanged, and the data from the SQLite file was copied across.
- [x] Add Celery and Celery Beat, with `make worker`, `make beat` and `make worker-check`.
- [x] Make both streaming endpoints stream under ASGI ([sse.py](../backend/apps/api/sse.py)); `make serve` runs uvicorn.
- [x] Set up pytest with factories for `User`, `Source` and `Document` ([backend/tests/](../backend/tests/)).
- [x] Add a CI workflow: lint, missing-migration check, backend tests, frontend type-check and build.
- [ ] Confirm the CI workflow passes on GitHub.
- [x] Update the README.

Left for later phases:

- The embedding warm-up in [search/apps.py](../backend/apps/search/apps.py) only runs under `runserver`, so the first search under uvicorn pays the model load. Phase 2 moves embedding into workers, which removes the hook.
- `make dev` still uses Django's development server, for its auto-reload.

**Finished when:** a fresh clone starts with one command, CI runs on every push, and the app works as before on PostgreSQL.

### Phase 1 — Test baseline for existing features

**Goal:** tests around current behaviour, so the rewrites in Phases 2 to 4 can be made safely. Tests for search ranking and chat internals wait until those are rebuilt; everything else is tested now.

**Status:** done. 289 backend tests and 2 browser tests pass locally. The CI jobs for them have not run yet, for the same reason as in Phase 0.

- [x] Authentication: register, password validation, login, refresh, `me` read and update.
- [x] Data isolation: for matters, matter links, folders, library items, deadlines, chat sessions, devices and case files, a second user gets 404 on read, update and delete.
- [x] Practice: matter create, update, stage change; folder and library item create, filter and delete; deadline create, from-rule calculation, status change; template render.
- [x] Calculators: hand-checked values for all three, bracket boundaries, end date before start date, missing and non-numeric input.
- [x] UYAP sync endpoints: upsert idempotency, hearing replace-all, document upsert, revoked token rejected, another user's case file rejected.
- [x] Admin endpoints: non-staff users get 403 on crawl jobs and AI configuration.
- [x] Document search filters: source, chamber, date range, norm type, esas and karar number, sort order, duplicate collapsing.
- [x] Chat endpoints: sessions, the ask stream's events and saved messages, and the two fixed replies.
- [x] Adapters: one real search response and one real document response per source, recorded and replayed. `make test-live` runs the same checks against the real sites.
- [x] Fix the three known defects from `features.md`: the silent failure on a second library save, the back link on legislation, and the Görevler page text.
- [x] First Playwright tests: register, search, open a decision, save it; and the legislation back link.

Defects the tests found, all fixed in this phase:

- **A user could attach to another user's data through a request body.** Viewsets filtered by owner, but nothing checked the foreign keys in a write. The serious case: opening a chat scoped to someone else's matter retrieved that matter's synced UYAP documents as sources. Fixed with one shared check ([ownership.py](../backend/apps/api/ownership.py)) on every serializer with such a field.
- **Documents from `seed_sample_data` could not be found by any text search** on a fresh database, because the seed never set the folded search column. `Document.save()` now derives it and the duplicate hash every time.
- **Registration accepted a password identical to the email.** The similarity check was never given the user's details.
- **A revoked UYAP device reappeared in Ayarlar on the next page load.**
- **A rule-based deadline with an unknown or malformed matter id** caused a server error; it now returns 400.
- **Login and register form labels were not tied to their inputs**, which also made the fields unreachable by label for assistive technology.

Added along the way: `LIVE_SEARCH_ENABLED` and `EMBEDDINGS_ENABLED` switches, needed so browser tests never reach a government site and useful as operational kill switches.

**Finished when:** every API endpoint outside search ranking and chat generation has a success test and a failure test, and CI runs them.

### Phase 2 — Corpus pipeline

**Goal:** a million-document corpus that keeps itself current. Start this as early as possible, because the backfill runs for weeks.

**Status:** the pipeline is built and tested (355 backend tests, 7 browser tests, plus a real crawl run through a real worker). **The backfill itself has not been started**: it sends hundreds of thousands of requests to government sites over weeks, so it waits for a go-ahead and for the legal opinion on crawling listed in `product-v2.md` §10.

Schema and storage:

- [x] `search_vector` generated column and GIN index on `Document`.
- [x] `embedding` moved from JSON to a `pgvector` column with an HNSW index; existing values carried over.
- [x] Resume state on `CrawlJob`: a cursor (unit and page), `paused` and `cancelled` statuses, failure counters.
- [x] `SearchMiss` model. Recording misses and feeding them to the crawler is done with the search rewrite in Phase 3.
- [x] `Source.last_synced_at` set when a crawl completes.
- [x] The five canonical sources created by a migration, so a fresh database has something to crawl into.

Crawler:

- [x] Rewritten as Celery tasks, one listing page per task ([crawler.py](../backend/apps/ingestion/crawler.py), [tasks.py](../backend/apps/ingestion/tasks.py)).
- [x] Rate limiting (one unfinished job per source, delays between pages and fetches), retry with backoff, and a pause after five failures in a row.
- [x] Embedding moved out of the crawl into its own batched, scheduled task ([search/tasks.py](../backend/apps/search/tasks.py)).
- [x] Pause, resume and cancel in the API and the admin crawler tab.
- [x] Daily incremental crawl per source through Celery Beat.
- [x] Documents already stored are skipped without being fetched.

Coverage:

- [x] **Enumeration investigated: it works.** Yargıtay, Danıştay and UYAP Emsal all list by date range with no keyword through `/aramadetaylist`. Details in `technical.md` §6. The crawler's main mode is now a date range, one day per unit.
- [x] **Regional appeal courts: a source exists.** UYAP Emsal (`tr-emsal`) is added with its own adapter and stores each decision's finality status.
- [x] mevzuat.gov.tr lists each legislation type in full with no search phrase; a full crawl walks the thirteen types.
- [ ] Anayasa Mahkemesi full text. Three guessed endpoints failed; needs a browser network capture.
- [ ] Bölge İdare Mahkemeleri: no source found yet.
- [ ] Feed `SearchMiss` terms into keyword crawls (Phase 3).

Moved to later phases, deliberately:

- **Near-duplicate grouping by embedding similarity** moves to Phase 3. Collapsed results cannot be expanded in the UI, so a wrong similarity threshold would hide distinct decisions; it needs tuning against a real corpus alongside the search rewrite.
- **Citation extraction into `CitationLink`** moves to after launch, with the features that need it (cited-article filter, citation counts).

Visibility:

- [x] Coverage table in the admin panel and `GET /ingestion/coverage/`.
- [x] Source freshness line on both search pages.

Run:

- [ ] Measure crawl and embedding throughput on the first 50,000 documents and size the workers from the result. Decide whether the backfill needs a GPU. The only numbers so far: two real listing pages of five documents took about six seconds each, and embedding 16 documents took 145 seconds including loading the model.
- [ ] Run the AYM and mevzuat.gov.tr full crawls, then the Yargıtay, Danıştay and Emsal date-range backfills.

Rough size of the backfill, from the one-day counts above: Yargıtay publishes on the order of 400,000 decisions a year. At the current polite rate of about two documents a second, one worker stores roughly 170,000 documents a day, so a million documents is about a week per source, and several sources can run side by side.

**Finished when:** the coverage targets in `product-v2.md` §2 are met, and incremental crawls have run unattended for two weeks.

### Phase 3 — Search

**Goal:** local-first search under one second, live search only as a fallback. Depends on Phase 2's schema, not on the backfill being complete.

**Status:** built and tested (413 backend tests, 15 browser tests). The one-second target is **not yet demonstrated on a full corpus**, because the corpus does not exist yet; see the latency note below.

- [x] `search_pipeline` rewritten: full-text and vector candidates fetched in the database and fused into one ranking ([retrieval.py](../backend/apps/search/retrieval.py)).
- [x] Exact-phrase search and the esas/karar number lookup kept as separate precise paths, both on the full-text index.
- [x] Live search runs only when local results fall below `SEARCH_MIN_LOCAL_RESULTS` (1 at launch), when a number lookup misses, or on `live=true`.
- [x] The same rule in `retrieve_with_progress`, which the chat uses.
- [x] A `SearchMiss` recorded whenever the local stage returns nothing, and a button on the crawler screen that feeds those queries into a keyword crawl.
- [x] Paging on the streaming endpoint; the 20-result cap removed (200 results per query, 500 when browsing).
- [x] Frontend: the progress box only while live search runs, the "Canlı kaynaklarda da ara" button, paging, notices; both search pages now share one composable and one results component.
- [x] Tests: a query with local matches makes no live call; a query with none triggers it; matching and ordering on fixed fixtures.
- [ ] Load-test against the real corpus and tune indexes. Blocked on the Phase 2 backfill.
- [ ] Near-duplicate grouping by embedding similarity (moved here from Phase 2). Also blocked on a real corpus to tune the threshold against.

Found along the way:

- **PostgreSQL's Turkish stemmer is inconsistent across inflections** of the same word, so stemming alone missed obvious matches. Each term now also matches by prefix on a crudely stemmed root (`text.root_of`). This widens matching slightly; ranking keeps the order sensible.
- **The stopword list contained English "is"**, which after folding is the Turkish word "iş" (work). Removed.
- **Semantic neighbours need a distance cutoff.** Without one, every document is some query's 100th-nearest neighbour and rank fusion rewards it for that. Cutoffs were set from a small sample and need re-tuning with the Phase 4 benchmark.

Latency so far:

Measured only on a synthetic set of 3,100 documents (`backend/scripts/perf_search.py`: the development database's documents copied twenty times, with random vectors as embeddings), on the development machine's container storage, which is slow:

| Query | Result |
|---|---|
| One common word, several words, or a full question | 140 to 210 ms |
| Exact phrase | about 20 ms |
| Listing with filters and no query | about 20 ms |
| Esas number lookup | about 2 ms |
| Semantic leg alone (vector lookup, model excluded) | 6 to 10 ms |

Nearly all of the 140 to 210 ms is relevance scoring, which reads the text vector of every document in the pool (about 0.15 ms each) and is capped by `RANK_POOL` at 1,000 documents whatever the corpus size. What grows with the corpus is choosing that pool, and that has not been measured: a larger build was attempted and abandoned because the container's disk took minutes to create a database. The first version of this code scored up to 3,000 documents and evaluated an extra text match on every matching row; the measurement showed 220 to 730 ms on this same small set, and the code was restructured as a result.

The honest summary: nothing here shows the one-second target is met on a million documents, and nothing suggests it cannot be. It has to be measured on the real corpus, on production-class storage.

**Finished when:** the first page returns in under one second at the 95th percentile on the full corpus, and both live-search behaviours are covered by tests.

### Phase 4 — AI

**Goal:** chat that holds a conversation, cites accurately, and has a measured accuracy figure.

**Status:** everything that can be built without a lawyer is built and tested (514 backend tests, 22 browser tests, and two real questions through a real provider). **The accuracy figure does not exist yet**: it needs the question set, which needs a lawyer.

- [x] Multi-turn: the session's earlier messages go to the provider as history, capped by size; every provider adapter takes a message list.
- [x] A follow-up question is rewritten into a standalone search query, with a fallback when the rewrite fails.
- [x] Passage selection: documents are split at request time and the passages most relevant to the question are sent, in place of the first 1,500 characters ([passages.py](../backend/apps/rag/passages.py)).
- [x] Passage-level citations: the model cites `n.m` labels; passages carry offsets, and the document page opens at the cited passage.
- [x] Citation verification on every answer, stored with the message and shown in the UI ([verification.py](../backend/apps/rag/verification.py)).
- [x] Confidence framing by source type in the system prompt, with the index date for case law.
- [x] Failure handling: classified provider errors with specific messages; partial answers saved as incomplete, including on client disconnect; truncation reported.
- [x] Identifier masking for UYAP-derived text before it is sent to a provider ([masking.py](../backend/apps/rag/masking.py)). Names are not masked.
- [x] Frontend: clickable citation markers, passages in each source, the check result, the interrupted-answer notice, rename and delete for sessions.
- [x] Benchmark harness: file format, `run_benchmark` command, a sample set over the seed data, a retrieval-only CI step ([benchmark.py](../backend/apps/rag/benchmark.py)).
- [ ] Write at least 200 benchmark questions with a practising lawyer, against the real corpus. Blocked on a lawyer and on the Phase 2 backfill.
- [ ] Run OpenAI and Google against real keys, then fix or hide whichever fail. No keys were available. Mistral was reached and returned a subscription error; Anthropic works.
- [ ] Re-tune the semantic distance cutoffs and the passage budgets against the benchmark.
- [ ] Investigate first-token latency: 7 to 18 seconds on the two real questions asked.

Found along the way:

- **The provider configured in the development database (Mistral) rejects every request** with "check your subscription" (HTTP 402). AI Sohbet has not been able to answer in that setup, and the old code reported it as a generic error. There is now a specific message for it. The Anthropic key in `backend/.env` works; removing the Mistral configuration in Admin Paneli → LLM Ayarları, or fixing the subscription, restores answers.
- **Verification found a real case on the first real run**: the model added "6502 sayılı", a correct law number that was not in its sources. That is exactly the behaviour the check exists to surface.
- **Ranking of full-sentence questions was poor** in the Phase 3 code: with no document containing every word, a document repeating one common word could outrank one containing most of the terms. Query terms are now relaxed one at a time, most common first, and terms that match nothing are set aside ([retrieval.py](../backend/apps/search/retrieval.py), `build_query_tiers`).
- **Verification mistook half a case number for a law number** ("2019/4455 sayılı karar"). Fixed, with a test.
- **Sending the default model name**: the fallback `ANTHROPIC_MODEL` default is now `claude-sonnet-5-5`. `backend/.env` still sets `claude-sonnet-5`, which also exists.

**Finished when:** the benchmark runs in CI and the citation accuracy figure is one we are prepared to publish.

### Phase 5 — UYAP

**Goal:** a published extension that syncs real case data correctly. The first task needs a lawyer with a UYAP account and blocks the rest of the extension work. The backend tasks do not depend on it.

**Status:** everything on our side of the sync is built and tested (551 backend tests, 30 browser tests, the browser tests driving the sync API the way the extension does). **The extension still cannot be shown to read UYAP**: that part is unchanged and remains blocked on a lawyer with a real account.

Blocked on a real session:

- [ ] Capture the real request and response for the case-file list, following [uyap.md](uyap.md).
- [ ] Correct the request body and `mapDosyaRow` in [uyap-api.js](../extension/content/uyap-api.js) from the capture.
- [ ] Repeat the capture for parties, hearings, procedural history and documents, and add each call. The content script deliberately does not make these calls yet; guessed code would only look finished.
- [ ] Confirm `extract_udf_text` against a UDF file taken from a real session. It is written from the published description of the format and tested against a file built to that description.
- [ ] Obtain the legal opinion on reading UYAP through an extension.

Backend:

- [x] Sync endpoints for parties and procedural history, alongside the existing ones ([uyap/sync.py](../backend/apps/uyap/sync.py), [uyap/views.py](../backend/apps/uyap/views.py)).
- [x] Hearings become tasks: each synced hearing has a task in Görevler with source `auto`. With UYAP's hearing id, a changed date moves the same task and notifies the lawyer; a hearing no longer listed removes its task.
- [x] A matter is created automatically for each newly synced dosya, and `POST /practice/matters/<id>/merge/` folds it into a matter the lawyer already keeps.
- [x] UDF text extraction for documents sent as files (`udf_base64`).
- [x] Notifications: a model, an API, a page and an unread badge. Raised for a new document in a synced file (not on the first sync of a dosya), a rescheduled hearing, and a sync problem (at most once a day).
- [x] Sync status per device: last success, last error, number of dosyalar; the extension reports failures to `POST /uyap/sync/status/`.
- [ ] Alerting us (not the user) when sync error rates rise. Belongs with monitoring in Phase 7.
- [ ] E-mail for new-document notifications. Belongs with e-mail in Phase 7.

Extension:

- [x] A "Şimdi senkronize et" button and the last sync's outcome in the popup; failures are shown there, logged, and reported to the app.
- [x] Production build script ([build.mjs](../extension/build.mjs)): builds in the production API address and strips every host permission except UYAP and that API.
- [ ] Privacy policy and Chrome Web Store listing, then Edge and Firefox builds. Waits for the legal opinion.
- [ ] Load the rebuilt popup and content script in a real browser. The scripts pass a syntax check and the build was run, but nobody has loaded this version in Chrome.

Frontend:

- [x] Sync status under Ayarlar → UYAP Bağlantısı; parties, procedural history and a merge control on the matter page; the notifications page and badge.

Found along the way:

- **The matter page did not reload when moving from one matter to another**, so it kept showing the previous matter. Found by the merge test; fixed.
- **The sync endpoints accepted any authenticated request object**, relying on the authentication class alone. They now also require that the request was authenticated by a device token.

**Finished when:** three lawyers with real accounts have synced and confirmed the data matches UYAP, and a hearing date changed in UYAP updates the task after the next sync.

### Phase 6 — Launch features

**Goal:** the features in `product-v2.md` §7.1. Most depend on Phases 3 and 4.

**Status:** built and tested against the stand-in model (601 backend tests, 39 browser tests). Nothing here has been used by a lawyer, and the model-written parts (summaries, document analysis, drafted sections) have only been exercised with the test provider, not judged for quality with a real one. What is unverified is listed under each item.

- [x] **Semantic search in the UI**: the search page says that a dispute can be described in one's own sentences. No backend work.
- [x] **Decision summaries**: summary, dispute subject and outcome stored on `Document`, generated when a user asks for it on the decision page and kept for everyone after that; marked as AI-generated, with any reference the check could not find in the text listed beside it ([summaries.py](../backend/apps/documents/summaries.py)).
  - [ ] Generating in bulk for the most-viewed decisions. Not built: there is no view counter yet, and a bulk run costs money, so it should follow the plan and quota work in Phase 7.
- [x] **Similar decisions**: nearest neighbours on the document embedding, same document type, behind `GET /documents/<id>/similar/` and listed on the decision page. The distance cutoff (`SIMILAR_DOCUMENTS_MAX_DISTANCE`, 0.12) is a guess made on 155 documents; it needs tuning on the real corpus.
- [x] **Document upload** (Belgelerim): PDF, Word, UDF and plain text up to 15 MB, private to the owner; text extracted at upload; summary and chronology on request; a chat scoped to the upload; "find precedents" using its embedding. Identifiers are masked before the text goes to the provider, as for UYAP documents.
  - [ ] Scanned PDFs have no text layer and are stored as "metin bulunamadı". OCR is not built.
  - [ ] Files are kept on local disk (`MEDIA_ROOT`). Object storage belongs with production infrastructure in Phase 7.
- [x] **Petition drafting** (Dilekçeler): templates, a form built from `merge_fields` and pre-filled from the matter, a saved draft with autosave, precedent suggestions with a citation line to insert, an AI-written "açıklamalar" section that is checked like a chat answer and only enters the draft when the lawyer adds it, and a "review before use" notice ([drafting.py](../backend/apps/practice/drafting.py)).
- [x] **Export** to Word. PDF is the browser's print dialog with a print stylesheet, not a generated file.
  - [ ] **UDF export is experimental.** The file is written from the published description of the format and has never been opened in UYAP Doküman Editörü; the button says "deneysel". Same open question as the UDF reader in Phase 5.
- [x] **Library completion**: folder, note and tags on save and afterwards; rename and delete folders.
- [x] **Matter completion**: "add to matter" on the decision page; edit and delete matters.
- [x] **Deadline reminders**: a daily task (08:00, Celery Beat) that raises a notification and sends an e-mail at each deadline's offsets (7 and 1 days by default) and on the day, once each ([practice/tasks.py](../backend/apps/practice/tasks.py)).
  - [ ] No e-mail has been sent for real: the default backend prints to the console. A real provider is Phase 7.
- [x] **Mobile layout**: navigation is a drawer below the `md` breakpoint, the matter board stacks, the chat session list opens on demand. Checked at 390 px by a browser test for horizontal overflow and by eye on two screens; not checked on a physical phone, and not every view was looked at.
- [x] Tests and a Playwright journey for each feature above ([test_launch_features.py](../backend/tests/test_launch_features.py), [launch-features.spec.ts](../frontend/e2e/launch-features.spec.ts)).

Found along the way:

- **An interrupted chat answer could be missing after an immediate reload.** The client was told the answer had failed before the partial text was stored, so a page reloaded in that instant showed the question with no answer. Found by a browser test that failed once in the full run; the answer is now stored before the outcome is sent.

**Finished when:** each feature is usable end to end on desktop and phone, with tests.

### Phase 7 — Productization

**Goal:** everything a paying public service needs that is not a feature.

**Status:** everything that could be built without an outside decision is built and tested (646 backend tests, 46 browser tests). **Nobody can pay yet, nothing is deployed, and the legal texts are unreviewed drafts**: those three wait on decisions listed at the end of this phase.

- [x] **Account basics**: e-mail verification by a mailed link (three days), password reset by a mailed link (single use), password change (signs every other browser out), account deletion with the password re-entered, removing all of the account's data and uploaded files ([accounts/views.py](../backend/apps/accounts/views.py), [accounts/emails.py](../backend/apps/accounts/emails.py)).
  - [ ] Changing the e-mail address of an account. Not offered.
  - [ ] No real e-mail has been sent. Tests read the messages from memory or from files.
- [x] **Plans and usage**: three plans with monthly allowances for chat questions, uploads, AI summaries and analyses, and AI-drafted sections; one counter per user, month and kind ([accounts/plans.py](../backend/apps/accounts/plans.py)). **The allowance numbers are placeholders.**
  - [ ] A subscription record (start, renewal, cancellation). Belongs with the payment provider; today a plan is a field on the user, changed in the Django admin.
- [x] **Quota enforcement** on chat, uploads, summaries, upload analysis and drafting: refused with 402 and a message when the allowance is used up, given back when the model produced nothing, shown under Ayarlar and on the pricing page.
- [ ] **Payment provider**: checkout, renewal, cancellation, failed payment, invoices, trial, discount codes. Not started: needs the provider chosen and a merchant account.
- [x] **Rate limiting** on login, registration, password reset (per address), search and model calls (per user), and the public calculators, with the refusal worded for the user ([api/throttling.py](../backend/apps/api/throttling.py)). The rates are first guesses.
- [x] **Production infrastructure, as files**: images for the API and the site, a compose file for web, worker, scheduler, PostgreSQL, Redis and a TLS-terminating proxy, production settings that refuse to start half-configured ([deploy/](../deploy/), [deployment.md](deployment.md)).
  - [ ] An actual host, domain and mail account. Nothing has been deployed.
  - [ ] Object storage for uploads (they are on a volume) and a staging environment.
  - [ ] The images have not been built on a developer machine (disk space); the new `deployment` CI job builds them and starts the stack, and **has not run yet** because this phase is not pushed.
- [ ] **Deployment pipeline from CI.** Needs the host.
- [x] **Monitoring, in part**: a readiness endpoint, a daily operations digest e-mailed to admins (failed or stuck crawls, UYAP sync failures, waiting citation reports, a stalled embedding backlog), optional Sentry.
  - [ ] An uptime monitor, log retention, and alerts on AI-provider failures (those are not recorded anywhere).
- [x] **Backups**: a backup script (database and uploads, 14 days) and a restore script; the restore was run once against the development database and the row counts matched.
  - [ ] Scheduled on a real host, copied off the machine, and a restore practised there.
- [x] **Public site**: front page, plans, help, and the calculators usable without an account.
- [x] **Legal texts, as drafts**: terms of use, privacy policy and KVKK notice, written to match what the software does, shown with a "draft" notice; registration requires accepting them and records when and which version.
  - [ ] **Review by a lawyer, and the operator's details.** The texts have placeholders for the company, address, contact, hosting provider and the basis for sending data abroad to the AI provider. The last of those is a real KVKK question, not a formality.
  - [x] Cookie notice: not needed as built. The app sets no tracking or advertising cookies; the privacy policy says so.
- [x] **"Report a wrong citation"** under chat answers; the report keeps its own copy of the question, answer and sources and is reviewed in the Django admin.
- [ ] Review of the deadline rules by a civil-procedure specialist, as `product.md` §12 requires.

Found along the way:

- **Signed-in sessions survived a password change.** Tokens stayed valid until they expired (up to 14 days through refresh). They now carry a hash of the password and die with it.
- **The profile endpoint accepted a new e-mail address** with no check that the user owned it. The address is now read-only.

Decisions this phase is waiting for:

1. The payment provider (iyzico and PayTR are the usual choices for a Turkish merchant) and the prices.
2. Where it is hosted, and the domain.
3. The company details for the legal texts, and a lawyer to review them, in particular the transfer of text to an AI provider abroad.
4. The mail provider.

**Finished when:** a new user can register, verify, subscribe, hit a quota and cancel, entirely in production.

### Phase 8 — Hardening and beta

**Goal:** confidence that it works for people other than us.

**Status:** the parts that code can do are done (660 backend tests, 46 browser tests); the parts that need people have not started. Details and figures are in [hardening.md](hardening.md).

- [ ] **Full manual pass through `features.md`**, every item marked pass or fail. Not done: it needs a person at each screen. The browser tests cover 46 journeys and do not replace it.
- [x] **Load test of search and chat**, as a script ([load_test.py](../backend/scripts/load_test.py)) and a first run on a developer machine: one server process, 30 to 100 simultaneous users, no failed requests, search within a second up to about 30 users per process.
  - [ ] Repeated on the production machine with the real index, four processes and a real model. The figures so far are not capacity numbers.
- [x] **Security review** of authentication and tokens, API-key encryption, uploads, rate limits, extension permissions, and a dependency audit. Seven findings fixed; the open ones are listed in hardening.md.
  - [ ] A review by someone who did not write the code.
- [x] **Daily live checks** against each government site, and a daily dependency audit, as a scheduled workflow ([daily.yml](../.github/workflows/daily.yml)).
  - [ ] Not run yet (unpushed), and the sites may answer GitHub's network differently from a Turkish one.
- [ ] **Closed beta with 10 to 20 lawyers.** Not started.
- [x] `features.md` and `technical.md` updated to match what was built, phase by phase.

Found along the way:

- **PostgreSQL ran out of connections at 30 simultaneous users.** Kept-open connections accumulate under ASGI, one per request thread. Connections are now closed at the end of each request.
- **Django's connection pool, tried as the fix, could be emptied for good by a burst of errors**, after which every request failed until a restart. Removed. This would have been a production outage found by users.
- **A UDF file sent through UYAP sync was decompressed without a size limit.** Fixed, along with refusing XML that declares entities.
- **The Django admin sign-in had no attempt limit.** Fixed.
- **33 known vulnerabilities in pinned dependencies**, including the JWT library. Upgraded; both audits are clean.

**Finished when:** the manual pass has no unresolved failures, the beta's blocking issues are closed, and the launch checklist in `product-v2.md` is met.

## 4. What can run in parallel

- **Phase 2's backfill** runs in the background from the moment its crawler tasks work. Do not wait for it.
- **Phase 5's backend tasks** depend only on Phase 0 and can be built at any time.
- **Phase 5's extension tasks** start whenever a lawyer with a UYAP account is available. Arrange this immediately; it is the dependency most likely to slip.
- **Phase 4's benchmark questions** can be written by a lawyer while Phases 2 and 3 are being built.
- **Phase 7's legal texts, provider choices and infrastructure** have no code dependencies and can start early.
- **Phases 3, 4 and 6 are sequential**: drafting and summaries need the new chat pipeline, which needs the new retrieval.

## 5. Risks

| Risk | Effect | Response |
|---|---|---|
| Yargıtay and Danıştay cannot be enumerated | Coverage stays a keyword sample well short of competitors | Investigate in Phase 2 before committing to a public coverage number. Live fallback covers the gap in the meantime. |
| A government site rate-limits or blocks the crawler | The backfill stalls | Conservative rate limits, the circuit breaker, crawling spread over weeks, and the legal opinion on crawling. |
| No lawyer with a UYAP account is available | Phase 5 cannot finish | Launch without the extension if necessary; the rest of the product does not depend on it. |
| The legal opinion on UYAP is negative | The extension cannot be published | Same fallback. Decide before building the Chrome Web Store listing. |
| Embedding a million documents is too slow on CPU | The semantic index lags the corpus | Measure on the first 50,000 documents and rent a GPU for the backfill if needed. |
| The benchmark shows poor citation accuracy | The central product claim does not hold | This is why the benchmark comes before launch features. Fix retrieval and prompting before building on them. |
| UDF cannot be written reliably | Export to UYAP's format is missing at launch | Ship Word and PDF first; UDF follows. |
| AI cost per free user is higher than planned | The free tier loses money | Set quotas from measured cost per question in Phase 4. |

## 6. After launch

In the order given in `product-v2.md` §7.2 and §7.3:

1. Published accuracy benchmark page.
2. Search-term highlighting and the cited-article filter.
3. e-Tebligat tracking through the extension.
4. Deep research mode, and arguments for and against.
5. Calendar sync, MCP server, more calculators, saved searches and alerts.
6. Then the "later" list: trend analytics, contract review, version history, team features, more sources, notifications by WhatsApp or SMS, Word and Drive integrations, OCR, client and expense records.

## 7. Working agreements

- Every task ships with tests, and CI must pass before merging.
- Every schema change is a migration that runs on a copy of production data before release.
- A feature that calls a model has a benchmark or fixture test, so prompt changes can be compared.
- Anything learned about a government site's API goes into `technical.md` the same day, marked as verified or inferred.
- `features.md` is updated in the same change that adds or alters a feature.
