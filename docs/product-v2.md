# Product v2 — the public launch release

This document specifies what Hukuk Asistanı must be before it is opened to real users. `product.md` remains the long-term vision; this is the scope of the first public release and the releases immediately after it.

Written on 2026-10-13. It builds on three other documents:

- [features.md](features.md): what the app does today.
- [competitive-platforms.md](competitive-platforms.md): what competing products offer.
- [product.md](product.md) and [technical.md](technical.md): the original vision and architecture.

## 1. Launch goals

Five conditions must hold before launch. Sections 2 to 6 specify each one.

1. **A populated local corpus.** Searches run against our own database and return quickly.
2. **Live search as a fallback.** When the local database has nothing, the government sites are searched live.
3. **AI features that work correctly.**
4. **A UYAP connection that works correctly.**
5. **Every feature in `features.md` tested.**

Section 7 adds the new features the competitive survey showed to be necessary. Section 8 covers what turning a development build into a public service requires.

## 2. Corpus and crawling

### Where we are

The index holds a few hundred documents, almost all ingested as a side effect of test searches. Competitors advertise 10 to 15 million decisions. The crawler exists and works against all four sources, but it runs as a background thread inside the web server, stores to SQLite, and has only ever been run by hand.

### What v2 requires

- **Coverage targets at launch.**
  - Anayasa Mahkemesi: the full archive, about 25,000 decisions. The site allows a blank paginated query, so this is a complete backfill.
  - mevzuat.gov.tr: all laws, decree-laws, regulations and communiqués in force.
  - Yargıtay and Danıştay: at least one million decisions combined, growing continuously after launch. These sites reject blank queries, so coverage is built by crawling a large keyword list at depth.
  - Bölge Adliye Mahkemeleri and first-instance courts: added as a new source from UYAP Emsal (`emsal.uyap.gov.tr`), which lists by date like Yargıtay does. Bölge İdare Mahkemeleri have no source yet.
- **Crawling by date, not by keyword.** Yargıtay, Danıştay and UYAP Emsal each have a detailed-search endpoint that lists every decision in a date range with no search term (verified October 2026). Coverage is therefore built by walking the calendar, one day at a time, and can be complete. Keyword crawling stays available for targeted top-ups, fed by the terms users search for that return nothing.
- **Scheduled incremental crawls.** A daily job per source that fetches decisions published since the last run, so the corpus stays current without anyone starting it.
- **A proper job runner.** Crawls move out of the web server process into a task queue with workers, so a crawl survives a server restart, can be paused and resumed, and several can run at once.
- **Polite crawling.** Per-source rate limits, backoff on errors, and a circuit breaker that pauses a source after repeated failures.
- **PostgreSQL in place of SQLite**, with full-text search and a vector index. Substring matching over every row will not work at a million documents.
- **Embeddings computed at ingestion** for every document, stored in the vector index, so semantic search covers the whole corpus.
- **Full text for AYM decisions.** The adapter currently stores only the summary field. The endpoint that serves the full opinion has not been found; it needs a browser network capture.
- **Duplicate handling at scale.** The content-hash check stays. Add near-duplicate grouping by embedding similarity so serial lawsuits collapse into one result.
- **A coverage dashboard** in the admin panel: document count per source and per chamber, date range covered, last successful crawl, failure counts.
- **Source freshness shown to users**: "Yargıtay: last updated on …" on the search pages.

### Done when

- The coverage targets above are met and shown on the dashboard.
- A search over the full corpus returns its first page in under one second at the 95th percentile.
- Daily incremental crawls have run unattended for two weeks without manual repair.

## 3. Search: local first, live as fallback

### Where we are

Every search with a query currently runs three stages: local keyword search, a live query to all four government sites, and an embedding rerank. The live stage was made unconditional in August 2026 because the index was too thin to trust (`product.md` §14.5). It adds 6 to 20 seconds to every search.

### What v2 requires

This reverses the August decision, which is correct once the corpus is populated.

- **Local search is the default path** and the only one for most queries. It combines full-text and semantic matching and returns in under a second.
- **Live search runs automatically only when local search finds nothing.** The trigger is a configurable minimum result count, set to zero results at launch.
- **A direct esas or karar number lookup that misses locally always goes live**, since the user is asking for one specific decision.
- **A manual "search live sources too" button** on every result page, for a lawyer who wants the most recent decisions checked.
- **Live hits are still saved to the local index**, so the same search is local next time.
- **Search terms that returned nothing locally are logged**, and the admin crawler screen can add them to a keyword crawl.
- **The progress box shows only the stages that run.** A local-only search shows no multi-step box.
- **Pagination.** The 20-result cap is removed.
- **AI Sohbet uses the same rule**: local retrieval first, live only when local retrieval is empty.

### Done when

- A query with local matches makes no outbound request to a government site.
- A query with no local matches triggers live search without user action and shows the progress box.
- Both behaviours are covered by automated tests.

## 4. AI features

### Where we are

The chat retrieves sources, streams an answer with numbered citations, and refuses when nothing is found. Known weaknesses: each question is sent without earlier turns; only the first 1,500 characters of each source reach the model; nothing checks that the citations in the answer are real; there is no measured accuracy; provider integrations other than Anthropic were never run against a real key.

### What "working correctly" means for v2

- **Multi-turn conversation.** Follow-up questions carry the conversation history, and retrieval uses the conversation context to interpret a short follow-up.
- **Passage-level retrieval.** Documents are split into passages at ingestion and the passages most relevant to the question are sent to the model. A long decision's relevant paragraph is found wherever it sits.
- **Citation verification.** After generation, every esas and karar number, article number and source marker in the answer is checked against the retrieved sources. Anything not found is flagged visibly in the answer. This runs on every answer.
- **Sentence-level citations.** Each claim links to the passage it came from, and clicking opens the source at that passage.
- **Confidence framing by source type.** Answers grounded in legislation are stated plainly. Answers grounded in case law note that the decisions shown are a sample and give the corpus date.
- **An accuracy benchmark.** A set of at least 200 Turkish legal questions with known correct sources, written with a practising lawyer. It measures retrieval hit rate, citation accuracy and refusal correctness, and runs before every release. Launch requires a citation accuracy figure we are willing to publish.
- **Every supported provider verified with a real key**, or removed from the admin panel until it is.
- **Failure handling.** Provider timeout, rate limit, invalid key and mid-stream disconnect each produce a clear message, and a partial answer is never saved as if complete.
- **Usage quotas per tier**, enforced server-side, with the remaining allowance shown to the user.
- **Personal data masking** for UYAP-derived text before it is sent to a model provider, as `product.md` §10 commits to.
- **Session management**: rename and delete chats in the UI.

### Done when

- The benchmark runs in CI and its results are recorded per release.
- Citation verification flags a deliberately planted false citation in a test.
- A ten-turn conversation keeps context throughout.

## 5. UYAP connection

### Where we are

Pairing, device tokens and the three sync endpoints work and were verified with curl. The extension reads the UYAP session and requests the case-file list, but the request body and the response field names are guesses that have never been run against a logged-in session. Hearings, parties, procedural history and documents are not requested at all. Synced hearings are stored but never appear in Görevler.

### What v2 requires

- **Verification against a real session first.** A lawyer with a UYAP account captures the real requests and responses, as `uyap.md` describes, and the extension is corrected from that capture. Nothing else in this section can be finished before this.
- **Full read-only sync scope**: case files, parties, hearings, procedural history (safahat) and documents.
- **Document text extraction**, including UDF, so synced documents are readable in the app and usable by the AI.
- **A matter created automatically** for each newly synced case file, with the user able to merge it into an existing matter.
- **Hearings become tasks.** Each synced hearing creates a dated entry in Görevler with the `UYAP` label, updated when the hearing date changes.
- **New-document alerts.** When a sync brings a document not seen before, the user is notified in the app and by email.
- **Sync status in the app**: last sync time, number of files synced, and the last error, under Ayarlar → UYAP Bağlantısı.
- **A manual "sync now" button** in the extension, alongside the automatic sync.
- **Failure detection.** When UYAP changes and sync starts failing, we are alerted and the user sees a clear "sync is temporarily unavailable" message.
- **Production packaging**: the production API address built in, the development hosts removed from the manifest, a published privacy policy, and a Chrome Web Store listing. Edge and Firefox follow.
- **A legal opinion** on reading UYAP data through an extension, obtained before publishing. The competitive survey found conflicting statements on whether this is permitted.

### Done when

- Three lawyers with real UYAP accounts have synced their files and confirmed the data matches what UYAP shows.
- A hearing date changed in UYAP is reflected in Görevler after the next sync.
- A revoked token stops sync immediately.

## 6. Testing

No automated tests exist today. v2 requires all of the following.

- **Backend tests** for every section of `features.md`: authentication, search filters and sorting, document detail, chat, matters, library, tasks, calculators, settings, admin, sync endpoints and the backend-only features. Target: every API endpoint has at least one success test and one failure test.
- **Data-isolation tests.** For every user-owned object type, a test confirms that a second user cannot read, change or delete it.
- **Calculator tests** with hand-checked expected values, including bracket boundaries and invalid input.
- **Adapter tests** in two layers: recorded real responses replayed in CI, and a daily live check against each government site that alerts when a site's format changes.
- **Browser end-to-end tests** for the main journeys: register, search, open a decision, save it, ask a question, create a matter, add a deadline, run a calculator, pair a device.
- **The AI benchmark** from section 4.
- **A manual UYAP test protocol**, run by a lawyer with a real account before each extension release.
- **A full manual pass through `features.md`** before launch, with each item marked pass or fail and every failure fixed or explicitly accepted.
- **Load testing** of search and chat at the expected launch volume.
- **A security review**: authentication, token handling, API-key storage, rate limiting, and the extension's permissions.
- **CI** that runs the automated suites on every change and blocks a merge on failure.

Known defects to fix as part of this pass, from `features.md`:

- Saving the same document to the library twice fails with no message.
- "← Aramaya dön" on a legislation document goes to case-law search.
- The Görevler page describes UYAP hearings that never appear.

### Done when

- CI is green, and the manual pass through `features.md` has no unresolved failures.

## 7. New features

Chosen from `competitive-platforms.md` §7, which names the competitors that offer each one. The first group ships with launch; the others follow in order.

### 7.1 At launch

Five of the launch features from `competitive-platforms.md` §7.1 are specified in earlier sections, because they are part of the five launch goals:

- Corpus of millions of decisions, including regional appeal courts: section 2.
- Multi-turn chat: section 4.
- UYAP hearings into Görevler, and alerts for new documents: section 5.
- Free tier with a quota, trial period and discounts: section 8.

The rest are new and are specified here.

| Feature | What the user gets |
|---|---|
| **Semantic search** | Describe a dispute in plain language and get relevant decisions without knowing the exact terms. |
| **Decision summaries** | Each decision page opens with a short summary, the dispute subject and the outcome, generated once and stored. Marked as AI-generated. |
| **Similar decisions** | A "similar decisions" list on each decision page. |
| **Document upload and analysis** | Upload a PDF, Word or UDF file to get a summary and a chronology, ask questions about it, or find precedents for it. Files are private to the user. |
| **Petition drafting** | Choose a template, fill in the fields (pre-filled from the matter where possible), get a draft that cites retrieved precedents, edit it, and export to Word, PDF or UDF. Every draft carries a "review before use" notice. |
| **Library completion** | Choose a folder, add a note and tags when saving; rename and delete folders. |
| **Matter completion** | Link a decision to a matter from the decision page; edit and delete matters. |
| **Reminders** | Email reminders for deadlines at the stored offsets (30, 7 and 1 days). |
| **Mobile layout** | Every screen usable on a phone. |
| **Account basics** | Email verification, password reset, password change, account deletion. |

### 7.2 Shortly after launch

- **Published accuracy benchmark** on the public site, updated each release.
- **e-Tebligat tracking** through the extension, with the service date and resulting deadline added to Görevler.
- **Deep research mode**: the assistant shows a research plan, works through it and returns a structured report with sources.
- **Calendar sync** to Google and Outlook.
- **MCP server** exposing our search to other AI tools.
- **More calculators**: severance and notice pay, compensation, sentence execution, court fees, additional interest types.
- **Saved searches and alerts** for new decisions matching a query.
- **Search-term highlighting** inside the decision text.
- **Filter by cited statute article** in case-law search.
- **Arguments for and against** a legal position, each side grounded in sources.

### 7.3 Later

- Chamber and court trend analytics.
- Contract drafting and review with tracked changes, and document comparison.
- Version history for drafts, and drafting in the firm's own template and style.
- Legislation version history.
- Team features: shared matters, roles, audit log.
- Additional sources: ECtHR, Sayıştay, Rekabet Kurumu, KVKK Kurulu, BDDK, BTK.
- WhatsApp or SMS notifications.
- Word add-in and Google Drive integration.
- OCR for scanned documents.
- Client records, powers of attorney and expense tracking per matter.
- Citation counts on decisions ("cited in N later decisions"), once the citation graph is populated from the crawled corpus.

### 7.4 Not planned

- Secondary literature and editorial cross-referencing.
- Accounting, invoicing, e-SMM and a client portal.
- Writing to UYAP or handling e-signatures.
- Foreign-law decisions.
- A native mobile app, until the mobile web layout proves insufficient.

## 8. Launch readiness

What a public service needs beyond features.

- **Hosting**: a production environment with the web application, workers, PostgreSQL, a queue and file storage, plus a staging copy. Data hosted in Turkey or with a KVKK-compliant transfer basis.
- **Plans and billing**: Free, Pro and Enterprise as in `product.md` §9, with a Turkish payment provider, a trial period, and trainee and new-lawyer discounts. The survey puts competing single-user plans at 1,250 to 7,500 TL a month.
- **Legal documents**: terms of service, privacy policy, KVKK disclosure and consent texts, cookie notice, and the "not legal advice" terms, reviewed by a lawyer.
- **Operations**: error tracking, uptime monitoring, log retention, daily database backups with a tested restore, and alerts for crawler and sync failures.
- **Abuse protection**: rate limits on login, registration, search and chat.
- **Support**: a help page, a contact address, and a way to report a wrong citation directly from an answer.
- **A public site**: landing page, pricing, and the free calculators available without login as an entry point.
- **A closed beta** with 10 to 20 lawyers before public launch.

## 9. Sequence

The order follows the dependencies.

1. **Foundations**: PostgreSQL, task queue, CI, and the first backend tests.
2. **Corpus**: scaled crawling and embeddings at ingestion. This runs for weeks in the background while other work continues.
3. **Search**: local-first search with live fallback on the new database.
4. **AI**: multi-turn, passage retrieval, citation verification, benchmark.
5. **UYAP**: real-session verification, then full sync scope. This can start at any point once a lawyer with an account is available, and it is the item most likely to be delayed by something outside our control.
6. **Launch features** from section 7.1.
7. **Full test pass, security review, closed beta.**
8. **Billing, legal documents, public launch.**

## 10. Decisions needed

- **A lawyer with a real UYAP account** to capture traffic and test the extension. Section 5 cannot start without one.
- **A lawyer to write the AI benchmark** and to review the deadline rules, which `product.md` §12 flags as the highest-liability feature.
- **A legal opinion** on crawling the court sites and on reading UYAP through an extension.
- **Hosting provider and data location.**
- **Payment provider and price points.**
- **Which model provider is the default**, and the monthly AI budget per free and paid user that the quotas are set from.
- **The Yargıtay and Danıştay coverage target.** One million decisions is a proposal; competitors claim ten times that.
