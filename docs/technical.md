# Technical Architecture

Companion to `product.md`. Stack: **Django (backend/API) + Vue (frontend)**, per your direction.

**Status markers used below:** ✅ built and verified working · 🚧 designed, not yet built · Everything marked ✅ has been exercised end-to-end against the real running app, not just written and assumed correct.

## 1. Guiding constraints from product.md

- Every country's sources are pluggable — Turkey ships first (Yargıtay, Danıştay, AYM, mevzuat.gov.tr), but nothing in the data model or pipeline may hardcode Turkey-specific assumptions.
- Retrieval is **hybrid, not scrape-only**: we maintain our own indexed copy of each source for fast repeat search, *and* query each source's own live API directly at answer time, so AI answers are grounded against the union of both. ✅ implemented.
- AI answers must be citation-grounded (product.md §5.1) — this constrains the RAG pipeline design directly, not just the prompt. ✅ implemented, including honest refusal when retrieval comes up empty or thin.
- UYAP sync (Phase 2) never transmits lawyer credentials/e-imza to our servers. 🚧 designed (§12), not yet built.

## 2. Stack summary

| Layer | Choice | Status |
|---|---|---|
| Backend framework | Django 6 + Django REST Framework | ✅ |
| Streaming | Django `StreamingHttpResponse` + SSE, WSGI dev server | ✅ chat answers stream token-by-token today. ASGI/Channels only if bidirectional features get added later — not needed yet. |
| DB (dev) | SQLite | ✅ MVP scale. Swap to Postgres+pgvector before real ingestion volume (§13). |
| DB (prod target) | PostgreSQL + pgvector | 🚧 not provisioned yet — models already use UUID PKs and a JSON embedding placeholder so the migration is additive, not a rewrite. |
| Full-text search | Django ORM `icontains` + Python keyword-overlap ranking (`apps/search/text.py`) | ✅ working, honestly a BM25/pgvector stand-in — see §7 and §13. |
| Object storage | none yet | 🚧 raw HTML archival for reprocessing/audit is deferred — live adapters re-fetch on demand instead. |
| LLM | Claude (Anthropic API), streaming via `client.messages.stream()` | ✅ |
| Frontend | Vue 3 + TypeScript + Vite + Pinia + Vue Router + Tailwind | ✅ |
| CI/CD | none yet | 🚧 |

## 3. Core abstraction: Country / Source adapters

This is the load-bearing design decision for multi-country support (product.md §6.1). Nothing downstream (search, RAG, citation graph) should know it's talking to "Turkey" — it talks to a `Country` with a set of registered `Source`s, each backed by an adapter implementing a fixed interface.

```python
# apps/search/adapters.py
class BaseSourceAdapter(ABC):
    source_key: str
    def bulk_crawl(self, since=None): ...                        # 🚧 not implemented (see §6)
    def fetch_document(self, external_id, **kwargs) -> RawDocument | None: ...  # ✅
    def live_search(self, query, filters, *, limit=5) -> list[LiveResult]: ...  # ✅
```

Turkey ships four adapters, **all real, hitting each government site's own underlying API directly — no third-party wrapper** (found by reading each site's own client-side JS, not a scraping library):

| Adapter | Search endpoint | Full-text endpoint | Status |
|---|---|---|---|
| `YargitayAdapter` | `POST karararama.yargitay.gov.tr/aramalist` `{"data":{"arananKelime":q,"pageSize":N,"pageNumber":1}}` | `GET /getDokuman?id=` → clean JSON | ✅ |
| `DanistayAdapter` | `POST karararama.danistay.gov.tr/aramalist` `{"data":{"andKelimeler":[],"orKelimeler":['"kw"',...]}}` — OR across extracted keywords, not the whole question as one exact phrase (that returns nothing for natural-language queries) | `GET /getDokuman?id=&arananKelime=` → HTML-escaped fragment embedded in the page shell, needs unescape+strip | ✅ |
| `MevzuatAdapter` | `POST mevzuat.gov.tr/anasayfa/MevzuatDatatable` — search phrase is **base64-encoded** in `parameters.AranacakIfade` | `GET /anasayfa/MevzuatFihristDetayIframe?MevzuatTur=&MevzuatNo=&MevzuatTertip=` | ✅ (had a bug: `<style>` block content was leaking into `full_text` until the tag-stripper was fixed to drop `<style>`/`<script>` *content*, not just the tags — worth remembering if a similar HTML-fragment adapter gets added later) |
| `AymAdapter` | `POST kararlarbilgibankasi.anayasa.gov.tr/api/core/public/search` `{"page":0,"size":150}` | none — full opinion is a PDF blob (`GET /api/core/public/download-decision`), not parsed | ✅ structured listing, ⚠️ recall-limited — see below |

**AYM caveat, stated plainly because it's a real gap:** the free-text search field on this endpoint was not identified. It's a React SPA with a minified bundle and a backend that silently ignores unrecognized JSON fields (unlike the other two, which threw Spring validation errors that made field-name discovery tractable via trial and error). `AymAdapter.live_search` therefore fetches a bounded window of the most recent 150 decisions and ranks them client-side by keyword overlap over the `kararKonusu` summary field the API already returns — real government data, but recall is limited to that window, not the full ~25k-decision archive. Revisit if the real field surfaces (would need actual browser devtools network capture, which this environment can't do).

A second country is "implement `BaseSourceAdapter` for its sources + register a `Country`/`Source` row" — no schema or pipeline change. `SourceType` is what lets the model generalize past courts (e.g. `case_management` is the slot UYAP occupies for Turkey).

## 4. Data model (key entities)

### 4.1 Built ✅ (`apps/jurisdictions`, `apps/documents`, `apps/accounts`, `apps/rag`)

```python
Country(code, name, locale)
SourceType(key, name)
Source(country, source_type, key, name, adapter_path, base_url, config JSON, last_synced_at)

Document(id uuid, source, external_id, url, title, doc_type,
         court_chamber, decision_date, esas_no, karar_no,
         full_text, summary, content_hash, fetched_at)
LegislationArticle(id uuid, document, article_no, text)
DocumentChunk(id uuid, document, chunk_index, text, token_count, embedding JSON)  # JSON placeholder for pgvector — see §13
CitationLink(id uuid, from_document, to_document nullable, to_article nullable, citation_text)

Organization(id uuid, name)  # firm/enterprise tenant, not yet used by anything
User(id uuid, email, username, organization FK, tier, default_response_mode)

ChatSession(id uuid, owner, title, scope_document nullable)
ChatMessage(id uuid, session, role, content, citations JSON)
```

### 4.2 Phase 2/3 — 🚧 designed, not yet built

```python
# apps/uyap
UyapBridgeDevice(id uuid, owner User, name, token_hash, created_at, last_sync_at, revoked_at)
CaseFile(id uuid, owner User, uyap_dosya_no, mahkeme, dosya_turu, taraflar JSON,
         raw_payload JSON, last_synced_at)
CaseHearing(id uuid, case_file, hearing_date, note, source='uyap'|'manual')
CaseDocumentSync(id uuid, case_file, uyap_evrak_id, title, fetched_at,
                 document_chunk FK -> DocumentChunk)  # reuses the SAME chunk/RAG
                 # pipeline as public Document — one retrieval mechanism, not two

# apps/practice (Phase 3, product.md §8)
Matter(id uuid, owner User, organization nullable, title, stage, case_file nullable FK -> uyap.CaseFile,
       created_at, updated_at)
MatterStage = TextChoices: on_inceleme, dilekce_hazirligi, durusma_bekleniyor, karar, kapanis
MatterLink(id uuid, matter, document nullable FK -> documents.Document,
           chat_session nullable FK -> rag.ChatSession)  # generic "attached to this matter" join

Folder(id uuid, owner User, organization nullable, name, parent nullable, shared_with_org bool)
LibraryItem(id uuid, folder, document FK -> documents.Document, note text, tags JSON, created_at)

Deadline(id uuid, matter, title, due_date, rule_key nullable, source='auto'|'manual',
         reminder_offsets JSON default=[30,7,1], status, created_at)
DeadlineRule(key, name, base_event, offset_days, description)  # e.g. 'temyiz_suresi': tebliğ +15 gün —
             # a small lookup table, not a generic rules engine, until real coverage is validated by
             # a civil-procedure review (product.md §12 risk — do not skip this before shipping)

PetitionTemplate(id uuid, key, title, body_template, merge_fields JSON)  # dilekçe otomasyonu, §8.4
FeeCalculation(id uuid, owner User, calculator_key, inputs JSON, result JSON, created_at)  # §8.6, stateless-ish
```

`CitationLink` already existing is what makes the precedent-status indicator (product.md §8.5) close to free: "N sonraki kararda atıf yapılmış" is a `CitationLink.objects.filter(to_document=X).count()` query, not new infrastructure. It ships as an informational count, not a validity flag — see product.md §8.5/§12 for why overclaiming here is a named risk.

## 5. Django app layout

```
backend/
  apps/
    accounts/       # ✅ users, orgs, subscription tier, auth
    jurisdictions/  # ✅ Country, SourceType, Source, adapter registry
    documents/      # ✅ Document, LegislationArticle, DocumentChunk, CitationLink, search endpoint
    search/         # ✅ adapters.py (live), retrieval.py (hybrid merge), text.py (keyword ranking)
    rag/            # ✅ ChatSession/Message, streaming generation (services.py, views.py SSE)
    api/             # ✅ health check + url aggregation
    uyap/            # 🚧 bridge device auth, CaseFile/CaseHearing/CaseDocumentSync
    practice/         # 🚧 Matter, Folder/LibraryItem, Deadline/DeadlineRule, PetitionTemplate, FeeCalculation
    billing/          # 🚧 plans, subscriptions, usage metering — not started
```

## 6. Ingestion pipeline — ✅ built (rewritten 2026-10, development-plan-v2.md Phase 2)

Sections 3 and 4 above predate this rewrite; where they disagree with this section, this section is current.

### What the sites allow (verified against the live sites, 2026-10-13)

| Source | Keyword search | Listing with no keyword | Notes |
|---|---|---|---|
| Yargıtay | `POST /aramalist` | `POST /aramadetaylist` with `baslangicTarihi`/`bitisTarihi` and an empty `arananKelime` | One working day listed about 1,860 decisions. Page size 100 is accepted. |
| Danıştay | `POST /aramalist` | `POST /aramadetaylist`, same idea, empty `andKelimeler`/`orKelimeler` | Five days listed about 1,060 decisions. |
| UYAP Emsal (`emsal.uyap.gov.tr`) | `POST /aramalist` | `POST /aramadetaylist` | Regional courts of appeal (BAM) and first-instance decisions. Same framework as Yargıtay; `getDokuman` returns the same JSON shape. Each row has `durum` (KESİNLEŞTİ / KESİNLEŞMEDİ). |
| mevzuat.gov.tr | `POST /anasayfa/MevzuatDatatable` with a base64 phrase | Same endpoint with only `{"MevzuatTur": n}` | Type codes 1, 2, 3, 4, 5, 7, 8, 9, 10, 19, 20, 21, 22 each list in full (about 46,000 items in total). Other codes return the unfiltered listing. |
| Anayasa Mahkemesi | not identified | `POST /api/core/public/search` with only `page`/`size` | About 25,300 decisions. Not in date order. |

The consequence: **Yargıtay, Danıştay and the regional courts can be crawled completely, by date, without keywords.** The earlier belief that they reject keyword-free queries was true only of `/aramalist`.

**Still open:** full text for Anayasa Mahkemesi decisions. Three guessed endpoints returned errors; only the summary field is stored. Finding the real one needs a browser network capture.

### How a crawl runs

- An adapter exposes `list_page(unit, page, page_size)`. A *unit* is one independently pageable slice: one keyword, one calendar day, one legislation type, or a source's whole listing (`CrawlUnit` in `apps/search/adapters.py`).
- A `CrawlJob` is an ordered list of units derived from its parameters: a date range becomes one unit per day, newest first. Its `cursor` is an index into that list plus a page number.
- `apps.ingestion.crawler.run_step` processes exactly one listing page: lists it, skips documents already stored (no fetch), fetches and stores the rest, advances the cursor. `apps.ingestion.tasks.crawl_step` is one Celery task per step, each queuing the next.
- Because nothing is held in memory between pages, a crawl survives a worker restart, can be paused and resumed, and re-running a page is harmless.
- A listing failure raises `SourceUnavailable`; the step is retried after 60, 120, 240, 480 seconds, and the fifth failure in a row pauses the job.
- One unfinished job per source is allowed. That, plus a one-second pause between pages and 0.4 seconds between document fetches (both overridable per source in `Source.config`), is the rate limit.
- **Two kinds of job.** A *backfill* is started by a person and walks back through a source's history until it reaches its start date, then ends. A *daily* job is started by Celery Beat at 03:00 and 15:00 (`start_incremental_crawls`): date-listable sources re-read the last 14 days; AYM and mevzuat.gov.tr read their listing until three pages in a row bring nothing new, and on Sunday night read it to the end. A source may have one unfinished job of each kind, so new decisions keep arriving during a backfill that takes weeks.
- **Validation and rule-based facts** (`apps/documents/extraction.py`, `indexing.py`). Every stored document is cleaned (line breaks, non-breaking spaces) and read by rule, without a model: for decisions the esas/karar numbers, decision and filing dates, case type, court, an outcome hint from the ruling, the appeal route, and cited laws, code articles and decisions; for laws the number, adoption date, Official Gazette date and number, and the articles (stored as `LegislationArticle`). Cited decisions and laws that are in the index become `CitationLink`s. Text that is not a document (too short, an error page, HTML left over, no legal wording) is refused and noted in the job's log. Where the text's numbers or date differ from the source's listing, the text wins, the listing's values are kept in `facts['listing']` and the field is named in `quality_issues`; on 2026-10-14 this was about 3.5% of UYAP Emsal, whose listing sometimes points at a different decision. `manage.py reindex_documents` re-reads everything stored and is safe to repeat.
- **AYM full texts.** AYM's search endpoint pages its whole archive (about 25,000 decisions of every type) with a one-line subject per row; the same endpoint asked for one id returns the full decision as Word-generated HTML in `icerik`, which is what the site's decision page shows. The crawler fetches each decision that way (one request each) and converts the HTML with `_word_html_to_text`. The site's download button sits behind a captcha (`X-Captcha-Verified`); the crawler does not use it.
- **One pace per infrastructure.** Every request, from either kind of job and any worker, first takes a slot in the shared cache (`crawler._pace`). Slots are per *pace group*: Yargıtay, Danıştay and UYAP Emsal are one group (`adalet-karararama`, one request every 3 s across all three), because they sit on one Ministry of Justice network behind one web firewall that limits a client across all three: paced separately at 1 s each, they answered 429 within a minute on the first production run (2026-10-14). mevzuat.gov.tr is paced at 2 s, AYM at 1 s (`CRAWL_PACE_SECONDS`).
- **429 means slower.** A rate-limited request doubles its group's interval (up to 8x, for 6 hours from the last 429) and the job waits at least 5 minutes, or the site's `Retry-After`. Other failures back off from one minute; five in a row pause the job.
- **A failing site never costs a document.** If the site, rather than the document, fails while a page's documents are being fetched (timeout, refused connection, 5xx, 429), the page stops without advancing and is done again later; what was stored is skipped then. Only a document the site answers for but cannot provide is counted as unreadable.
- **Requests keep the firewall's cookies** in one HTTP client per process, as a browser would.
- The operations digest warns when a source has had no finished daily run for 36 hours.

### Embeddings

The crawler does not embed. `apps.search.tasks.embed_pending_documents` runs every two minutes, embeds documents that lack a vector in batches, and holds a PostgreSQL advisory lock so two runs never overlap. `Document.embedding` is a `pgvector` column (384 dimensions) with an HNSW index.

### Full-text index

`Document.search_vector` is a stored generated column: title and body under PostgreSQL's `turkish` configuration, plus the diacritic-folded text under `simple`, with a GIN index. `Document.save()` derives the folded text and the duplicate hash on every save. Search does not use this column yet; Phase 3 moves it over.

## 7. Search and retrieval — ✅ rewritten 2026-10 (development-plan-v2.md Phase 3)

Code: `apps/search/retrieval.py`, `apps/search/text.py`, `apps/documents/views.py`.

### Local first

Every query is answered from our own index. The government sites are searched live only when:

- the local index returns fewer results than `SEARCH_MIN_LOCAL_RESULTS` (default 1, so "nothing found");
- the request carries `live=true` (the "Canlı kaynaklarda da ara" button);
- an esas/karar number lookup with no query text finds nothing locally.

Until October 2026 the live leg ran on every query, which added 6 to 20 seconds, because the index was too thin to trust. Whatever a live search finds is stored, so the same query is local next time. It is not shown for that reason alone: the sites answer a several-word query with loosely related or simply recent decisions (seen with "kira sozlesmesinin guncellenmesi", which brought back a defamation case and tax rulings), so after the fetch the local search is run again and a fetched document appears only if it matches, where its relevance puts it. `live_added` counts those. Chat grounding follows the same rule. A query that found nothing locally is recorded in `SearchMiss`, and the admin crawler screen can add those queries to a keyword crawl.

### The two local legs

- **Lexical**: PostgreSQL full-text search over `Document.search_vector`. Each query word matches either its Turkish stem or any word beginning with the root of its diacritic-folded form. The second half exists because PostgreSQL's Turkish stemmer is inconsistent ("sözleşmelerin" stems to "sözleşme", "sözleşmesi" to "sözleşmes"), so stemming alone would miss inflected forms; `text.root_of` strips one common ending and the match is a prefix match on what is left. Documents containing every term rank above those containing some; within each group the order is `ts_rank_cd` with the title weighted above the body.
- **Semantic**: nearest neighbours of the query's embedding in `Document.embedding` (pgvector, cosine distance), limited to neighbours within `SEARCH_SEMANTIC_MAX_DISTANCE`.

The two ranked lists are combined by reciprocal rank fusion. A case number written in the query (`2021/7042`) puts the decision with that esas or karar number first.

Special cases: a quoted query is an exact-phrase match with no semantic leg; `sort=newest` returns lexical matches in date order; no query text returns the filtered listing, newest first.

### Bounds

- At most `RESULT_WINDOW` (200) results per query, 20 per page.
- Scoring reads each matching row's text vector, so only the `RANK_POOL` (1,000) most recent matches are scored. Result lists are loaded without the documents' text; the text is fetched only for the page being shown.
- With no lexical match at all, semantic neighbours count as results only within `SEARCH_SEMANTIC_ONLY_MAX_DISTANCE`. Every query has nearest neighbours; that is not evidence we hold anything relevant.
- The distance cutoffs (0.17 and 0.16) were set from a 112-document sample: relevant legal questions had a best match at 0.09 to 0.14, unrelated ones at 0.20 to 0.21. Re-tune them against the Phase 4 benchmark.
- The query embedding has a 4-second deadline. On a cold start the model is still loading (about 18 seconds on the development machine); searches in that window run on the lexical leg alone, and the worker is kept so the load is not restarted.

### Response

`GET /documents/` (paginated JSON) and `GET /documents/search-stream/` (SSE) run the same function. The stream emits a `progress` event per stage that actually runs (`db`, then `live` only if the live sites are consulted) and one `results` event with `results`, `count`, `page`, `num_pages` and four flags: `fallback` (no document has every term), `live_search`, `semantic`, `more_available`.

### Latency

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

### Answer generation — rewritten 2026-10 (development-plan-v2.md Phase 4)

Code: `apps/rag/services.py`, `passages.py`, `verification.py`, `masking.py`, `providers.py`, `benchmark.py`.

`stream_answer` yields `retrieving`* → `sources` → `token`* → `done`, or `error` in place of `done`.

1. **What to search for.** A first question is searched as asked. A follow-up is rewritten into a standalone query by one short model call using the last few turns; if that fails or returns something unusable, the previous question is prepended to the new one.
2. **Retrieval.** `retrieve_with_progress` (above), up to six documents. A chat pinned to a document or a matter skips retrieval and uses that document, or the matter's synced documents and linked decisions.
3. **Passages.** Each document is split into passages of about 900 characters at paragraph and sentence boundaries, and the passages sharing the most words with the question are chosen: three per document within 2,800 characters, or ten within 10,000 for a pinned document. This happens at request time; nothing is stored per passage.
4. **The prompt.** Sources are numbered and passages labelled `n.m`. The model is told to answer only from them, to end each claim with a passage label, to state legislation plainly and to qualify case law as a sample current as of the index date, and to keep formatting simple. The chat screen renders the Markdown models write anyway (`frontend/src/components/markdown.ts`, a small reader that produces no HTML, so there is nothing to sanitise). Earlier turns are sent as conversation history (the most recent 12 messages within 8,000 characters).
5. **Verification.** After generation every citation marker, case number, law number and article reference in the answer is checked against the passages that were sent. Anything not found is listed with the answer. This catches references to things that are not there; it cannot tell whether a sentence states its source correctly.
6. **Private text.** Passages from UYAP-synced documents have identity numbers, IBANs, phone numbers and e-mail addresses masked before they are sent to the provider. Names are not masked. The user sees their own text unmasked.
7. **Failure.** Provider errors are classified (`auth`, `billing`, `rate_limit`, `timeout`, `unavailable`, `bad_request`, `unknown`) and each has its own message; the provider's raw text is never shown to users. Text that arrived before a failure, or before the client disconnected, is stored with `incomplete=True`. An answer that hit the output limit says so.

Providers: Anthropic and Mistral have been called with real keys (Mistral's reply was a subscription error, which is how the `billing` kind came about). OpenAI and Google are implemented against their documented APIs, tested against simulated responses, and have never been called for real.

**Benchmark.** `manage.py run_benchmark <file>` runs a question set and reports retrieval hit rate, mean reciprocal rank, citation validity, how often the expected source was cited, and refusal accuracy. `--retrieval-only` makes no model calls and runs in CI on `backend/benchmarks/seed_sample.json`. The real question set does not exist yet.

**Observed once, on the development database (155 documents):** a question about unpaid rent retrieved the relevant statute article first once the semantic leg was warm; the model declined to state anything its sources did not contain; and on an earlier run verification flagged "6502 sayılı", a law number the model had supplied from its own knowledge. First token took 7 to 18 seconds with `claude-sonnet-5-5`, which is slow and unexplained. Two runs are an anecdote, not a measurement.

### One-shot model features — added 2026-10 (development-plan-v2.md Phase 6)

Three features call the model once, without streaming, through `providers.generate()`; each raises `NoProviderConfigured` or a classified provider error, which the endpoint turns into a message.

- **Decision summary** (`apps/documents/summaries.py`). The first 9,000 and last 5,000 characters of the decision are sent with a prompt asking for three labelled lines (`ÖZET`, `UYUŞMAZLIK`, `SONUÇ`). The reply is parsed leniently, checked for references that are not in the text, and stored on `Document`. It is generated when someone asks for it and reused afterwards.
- **Upload analysis** (`apps/practice/documents_views.py`). `UploadedDocument` stores the file under `MEDIA_ROOT`, the text extracted at upload by `apps/practice/extraction.py` (pypdf, python-docx, the UDF reader, plain text; zip-based formats are refused above 80 MB uncompressed and PDFs above 2,000 pages), and an embedding of that text. `analyze` asks for a summary and a dated chronology; `precedents` is a nearest-neighbour query from the upload's embedding. `ChatSession.scope_upload` pins a chat to it. Text is masked as for UYAP documents before it leaves.
- **Petition section** (`apps/practice/drafting.py`). `draft_section` retrieves decisions for the stated facts, sends their passages, and returns the text with the sources and the verification result; nothing is written to the draft by the server.

Similar decisions (`GET /documents/<id>/similar/`) use no model call: the nearest documents of the same type by embedding distance, kept only below `SIMILAR_DOCUMENTS_MAX_DISTANCE`.

Drafts export to .docx with python-docx and to UDF with `to_udf`, written from the published description of the format; **the UDF output has not been opened in UYAP's editor**. Deadline reminders are `apps/practice/tasks.send_deadline_reminders`, scheduled by Beat at 08:00, with one `DeadlineReminder` row per deadline and offset so nothing is sent twice.

## 8. Frontend (Vue) — ✅ built

```
frontend/src/
  views/
    SearchView.vue          # unified search, AND→OR/live fallback, honest "closest matches" notice
    DocumentDetailView.vue  # full text, articles, citations_out, "ask about this doc" → scoped chat
    ChatView.vue            # session list, streaming answer with retrieval-loading state + blinking cursor
    LoginView.vue / RegisterView.vue / SettingsView.vue
    MattersView.vue / MatterDetailView.vue / LibraryView.vue / TasksView.vue / NotificationsView.vue
    UploadsView.vue / UploadDetailView.vue    # Belgelerim: upload, analysis, precedents, scoped chat
    DraftsView.vue / DraftEditorView.vue      # Dilekçeler: template form, autosaving editor, export
  components/
    CitationChip.vue        # expandable inline source snippet — shared by Search & Chat
    DocumentCard.vue
  api/
    client.ts    # axios instance, JWT access/refresh, 401-retry-once interceptor
    chat.ts      # streamAsk() — fetch()+ReadableStream SSE client (NOT EventSource: it can't
                 # send an Authorization header, so the stream is hand-parsed from fetch's body reader)
  stores/auth.ts # Pinia
  layouts/AppLayout.vue  # left sidebar; a drawer opened from a top bar below the md breakpoint
```

`CitationChip` is deliberately one shared component: search results and chat answers both need "click to see the actual source passage."

## 9. Observability & RAG eval — 🚧 not built

No ingestion dashboard, no RAG eval harness yet. This is a real gap before any "trustworthy AI" claim should go in marketing copy, per product.md §12 — the design intent (curated Turkish legal Q&A set with known-correct citations, run against the live pipeline, tracked per release) hasn't changed, it's just not built.

## 10. Infrastructure — files written, nothing deployed

Development runs the Django and Vite processes on the host against PostgreSQL and Redis in containers (root `docker-compose.yml`, `Makefile`). CI (`.github/workflows/ci.yml`) runs lint, a missing-migration check, the backend tests, the retrieval benchmark, the browser tests, the frontend build, and a `deployment` job that builds the production images and starts the stack.

Production is described in [deployment.md](deployment.md): one machine, `deploy/docker-compose.yml`, with Caddy serving the built frontend and proxying the API on the same origin. `config/settings/production.py` takes every secret and host from the environment and stops at startup if one is missing. It has not been run on a real host.

## 10a. Accounts, plans and limits — added 2026-10 (development-plan-v2.md Phase 7)

- **Tokens.** Sign-in is JWT (8-hour access, 14-day rotating refresh). `CHECK_REVOKE_TOKEN` puts a hash of the password in each token, so changing or resetting the password invalidates all of them. The e-mail verification link carries a signed, timestamped `<user id>:<email>` (three days); the reset link uses Django's reset token, which dies once the password changes. Neither is stored.
- **Allowances** (`apps/accounts/plans.py`). `consume(user, kind)` is the one place a metered action is counted: it locks the user's `UsageCounter` row for the month, refuses with 402 at the limit, and otherwise increments. Callers `refund` when the model produced nothing. The same function refuses an unverified address when `EMAIL_VERIFICATION_REQUIRED` is on. Limits per plan are in `DEFAULT_PLAN_LIMITS`, overridable by the `PLAN_LIMITS` setting; `None` is unlimited.
- **Rate limits** (`apps/api/throttling.py`). A view names a scope; rates are in `REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']`. `AddressThrottle` counts per address (sign-in endpoints and the public calculators), `ScopedThrottle` per signed-in user. Counters live in the default cache: Redis in production, per-process memory in development, and a cache that stores nothing in tests, where limits therefore never apply unless a test asks. `NUM_PROXIES` must match the number of proxies in front, or everyone shares one address.
- **Account deletion** removes the user row, and with it by cascade everything it owns; uploaded files are deleted from storage after the transaction commits. Wrong-citation reports are kept with the reporter cleared.
- **Operations** (`apps/api/tasks.py`, `apps/api/views.py`): the readiness endpoint and the daily digest.
- **Database connections** are opened per request and closed at its end. Persistent connections and Django's pool both failed under load; see the comment on `DATABASES` in `config/settings/base.py` and [hardening.md](hardening.md).

## 11. Security & compliance notes — partial

- ✅ JWT auth, per-user `ChatSession`/`Document` ownership where applicable.
- ✅ Adapters identify with a descriptive User-Agent; each external call has a bounded timeout so one slow site can't hang a request indefinitely.
- ✅ Rate limits on sign-in, search and model calls (§10a). The crawler has its own backoff and auto-pause (§6).
- ✅ Identity numbers, IBANs, phone numbers and e-mail addresses in a user's own documents (UYAP evrak, uploads) are masked before the text goes to an AI provider. Names are not.
- ✅ Changing a password invalidates existing sessions; account deletion removes the account's data.
- 🚧 The legal texts are unreviewed drafts, and the basis for sending text to an AI provider abroad is undecided.
- 🚧 No per-tenant/org-level query scoping yet (Organization model exists but nothing uses it) — required before Phase 3's shared-folder/team features (product.md §8.7) ship.

## 12. UYAP bridge (Phase 2) — pairing/sync backend ✅, extension partial

Not part of the Django/Vue monorepo runtime — it must run in the lawyer's own browser, riding their already-authenticated UYAP Avukat Portal session. Product rationale in product.md §7; this is the technical shape.

### 12.1 Pairing flow — ✅ built and verified

1. Backend: `POST /api/v1/uyap/devices/` (authenticated as the lawyer) creates a `UyapBridgeDevice` row, returns a bearer token **shown once** (only its hash is stored — same pattern as an API key, not a session cookie).
2. User pastes that token into the extension's options page on install.
3. Every sync request the extension makes carries `Authorization: Bearer <device_token>`, resolved server-side to `UyapBridgeDevice.owner` — a completely separate credential from the user's own JWT login, so a compromised extension token can be revoked (`DELETE /api/v1/uyap/devices/<id>/`) without touching the user's account. Verified via curl: create → sync → revoke → subsequent sync correctly rejected (403).

### 12.2 Extension shape — how it actually talks to UYAP (revised)

The first version of this scraped table DOM with guessed CSS selectors. That was replaced after reading `avukat.uyap.gov.tr`'s own production JS bundle directly — it's a React SPA calling a real JSON API, and a content script has the same access to that API (and to the page's session tokens) the portal's own code does. Confirmed by static analysis of the shipped bundle (2026-07), not assumed:

- **Auth**: the SPA keeps its session in three `localStorage` keys — `AdaletAuth`, `AdaletAuthAccess`, `AdaletApplicationName` — sent as identically-named request headers.
- **Gateway**: `https://arasta.adalet.gov.tr/kapi/{service-name}/{path}` (prod). `POST`, JSON, body wrapped `{"data": {...}}`.
- **Real endpoint paths found in the bundle**: `evrak-service/dosya/getDosyaListByKriter`, `evrak-service/dosya/getDosyaById`, `tarafvekil-service/getDosyaTarafListesiBase` (parties), `safahat-service/getPersonelSafahatListForMainMenu` (procedural history). A second, older `.ajx`-suffixed endpoint family also exists with names explicitly prefixed `AVUKAT_` (e.g. `avukatBirimDurusmalariSorgula_brd.ajx` for hearings) — confirmed to exist, base URL for that family not traced (lives in a separately-loaded chunk).
- **What's still unverified**: the exact request-body ("kriter") fields `getDosyaListByKriter` expects and the exact response row shape — needs a real logged-in session to pin down. `extension/content/uyap-api.js` sends an empty criteria object and fails loudly (logs the full error response) rather than silently, since UYAP's backend (same framework family as karararama.yargitay.gov.tr — technical.md §3) tends to return descriptive Turkish validation errors, which is exactly the signal needed to close this last gap.

```
extension/
  manifest.json         # MV3, content script matches avukat.uyap.gov.tr only,
                         # host_permissions cover both that origin and arasta.adalet.gov.tr
  background.js         # holds the device token (chrome.storage), owns the sync API calls to OUR backend
  content/
    uyap-api.js          # reads UYAP's own localStorage tokens, calls UYAP's gateway directly,
                          # forwards results to background.js — no DOM reads at all
  options.html/js        # paste-token setup screen
```

Still strictly read-only and still never touches UYAP credentials or e-imza — the difference from the first version is *how* it reads UYAP's data (its real API, with the lawyer's own already-issued session tokens) rather than *whether* it's read-only. See `extension/README.md` for the full confirmed/unconfirmed breakdown and how to close the remaining gap with a real account.

### 12.3 Sync API (backend side)

```
POST /api/v1/uyap/sync/case-files/    { dosyalar: [...] }   → upsert CaseFile rows by uyap_dosya_no
POST /api/v1/uyap/sync/case-files/<id>/hearings/   → upsert CaseHearing, feeds Deadline calendar (§4.2)
POST /api/v1/uyap/sync/case-files/<id>/documents/  → upsert CaseDocumentSync, runs the SAME
                                                       chunk/embed pipeline as public Document ingestion
```

Idempotent upserts throughout (keyed by `uyap_dosya_no` / UYAP's own evrak id) so the extension can just re-push everything it sees on every page load without needing its own diffing logic — simpler extension, server does the dedup.

### 12.4 Explicitly not built in Phase 2

Writing to UYAP (filing, submitting petitions) — a separate, later, deliberately-scoped decision per product.md §7.2, not an oversight.

## 13. Open technical decisions

- **Vector store / full-text engine:** still SQLite + Python keyword ranking. Move to Postgres+pgvector (or at least Postgres FTS) before corpus size makes the current `icontains`-over-all-rows approach slow — it's fine at hundreds of documents, not designed to be fine at hundreds of thousands.
- **Embedding model:** not chosen yet — no embeddings are actually generated; `DocumentChunk.embedding` is an unused JSON placeholder. Needs a Turkish-quality bake-off (OpenAI `text-embedding-3`, Voyage multilingual, Cohere multilingual) feeding into the eval harness (§9) once that exists.
- **AYM free-text search field:** unresolved (§3) — would need real browser devtools network capture to find, which isn't possible in this environment.
- **AYM full-opinion text:** currently unfetched (PDF blob); would need a PDF-to-text step (e.g. `pypdf`) if the summary field (`kararKonusu`) proves insufficient for grounding.
- **Bulk ingestion / scheduler:** no Celery, no scheduled crawl — needs a task queue decision before "backfill the whole archive" is a real project rather than "whatever's been searched for organically."
- **`DeadlineRule` coverage and accuracy:** the lookup table in §4.2 needs review by someone with real Turkish civil-procedure expertise before it ships even as a "helpful reminder" — this is the single highest-liability piece of Phase 3 (product.md §12).
- **Payment provider:** needs a Turkey-market decision (e.g. iyzico) before Phase 1 billing goes live.
