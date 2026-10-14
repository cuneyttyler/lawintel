# Hukuk Asistanı — feature inventory

A list of every feature the app implements, grouped by screen, for use as a manual testing reference.

It was compiled on 2026-10-13 by reading the routes, views and API code. Nothing was run to produce it, so it describes what the code implements, not what is confirmed working.

Automated tests were added afterwards, in Phase 1 of the development plan: a backend suite in `backend/tests/` and browser tests in `frontend/e2e/`. Lines below that changed as a result of that work have been updated.

Local URLs: frontend `http://localhost:5181/`, API `http://127.0.0.1:5001/api/v1/`, Django admin `http://127.0.0.1:5001/django-admin/`. API paths below are relative to the API base.

## 1. Authentication and session

- **Register** (`/register`): username, email, password, and a box accepting the terms of use and the KVKK notice (required; the time and the version accepted are stored). It logs you in automatically, and Django password validators apply (minimum length, common password, numeric-only, similar to the email or username).
- **E-mail verification**: registering sends a link, valid for three days. Opening it (`/eposta-dogrula`) marks the address verified, in any browser. A forged or expired link says so. Ayarlar shows a notice with "Bağlantıyı yeniden gönder" until the address is verified. In production the AI features refuse an unverified account; in development they do not (`EMAIL_VERIFICATION_REQUIRED`).
- **Login** (`/login`): email and password, with an error message on bad credentials. After ten attempts in a minute from one address, further attempts are refused for a while, with a message saying how long.
- **Forgotten password** (`/sifremi-unuttum`): asks for the address and always answers the same way, whether or not it has an account. The mailed link (`/sifre-sifirla`) sets a new password, works once, and signs out every browser.
- **Redirect after login**: an unauthenticated visit to a protected URL goes to `/login?redirect=…` and returns there after login.
- **Public-page guard**: logged-in users visiting `/login`, `/register` or the front page are sent to search.
- **Token refresh**: an expired access token (8 hours) is silently refreshed on a 401 and the request retried. The refresh token lasts 14 days.
- **Session persistence**: tokens live in localStorage, so a reload keeps you logged in. An invalid token clears the session. Changing or resetting the password invalidates every token issued before it.
- **Logout**: the "Çıkış" button in the sidebar.
- **Staff guard**: `/admin/*` routes redirect non-staff users to search, and the "Admin Paneli" nav link is hidden for them.

## 1a. Public site (no account needed)

Source: [PublicLayout.vue](../frontend/src/layouts/PublicLayout.vue)

- **Front page** (`/`): a hero with a screenshot of search, a facts strip, nine feature cards, sections on AI Sohbet, the decision page, the petition editor and the matter board (each with a screenshot of the real screen), how an answer is checked, the plans as the server defines them, what works today and what is still to come, questions and answers, and a sign-up call. The screenshots are regenerated with `frontend/scripts/landing-screenshots.cjs`, whose header says what in them is sample data.
- **Planlar** (`/fiyatlar`): the three plans and their monthly allowances, read from the server. No prices and no way to buy: paid plans say they are not open yet.
- **Hesaplama Araçları** (`/hesaplama`): the same three calculators as in the app, without signing in. Nothing is recorded for a visitor.
- **Yardım** (`/yardim`): questions and answers.
- **Kullanım Koşulları, Gizlilik Politikası, KVKK Aydınlatma Metni** (`/kosullar`, `/gizlilik`, `/kvkk`): each carries a notice that it is an unreviewed draft, and has placeholders for the operator's details.
- The header shows "Giriş yap" and "Ücretsiz dene", or "Uygulamaya git" when signed in.

## 2. App shell

Source: [AppLayout.vue](../frontend/src/layouts/AppLayout.vue)

- Left nav with nine items (Karar Arama, Mevzuat Arama, AI Sohbet, Dosyalarım, Belgelerim, Dilekçeler, Kütüphane, Görevler, Hesaplama Araçları), plus Admin Paneli (staff only) and Ayarlar. On a phone the nav is a drawer opened from a top bar.
- Active-item highlighting. "Dosyalarım" stays active on the matter detail page.
- **Bildirimler** entry with a red badge showing the number of unread notifications, refreshed every two minutes.
- User footer showing an initials avatar, email and tier label (Ücretsiz / Pro / Kurumsal).
- `/` is the public front page; signed in, it redirects to `/arama`.

## 3. Karar Arama (`/arama`)

- **Free-text search** over decisions only, with an initial unfiltered listing on page load. The query can be keywords or a plain-language description of a dispute.
- **Matching**:
  - Turkish characters are optional: `guncellenmesi` matches `güncellenmesi`;
  - inflected forms find each other: `sözleşmesi` matches `sözleşmelerin`, `kira` matches `kiracı`;
  - a two-letter word such as `iş` matches whole words only;
  - a case number in the query (`2021/7042`) puts the decision with that esas or karar number first.
- **Exact phrase** with a `"quoted query"`.
- **Ordering** (En alakalı): documents containing every search term come first, then by relevance with a title match above a body match; documents that are close in meaning are mixed in when the embedding model is available.
- **Filters**, each re-running the search on change:
  - court/source dropdown;
  - chamber (daire) dropdown, which reloads and clears when the source changes;
  - date from / date to.
- **Sort toggle**: En alakalı / En yeni. "En yeni" lists matches by decision date.
- **Direct Esas No / Karar No lookup**: a collapsible section with a "Bul" button. Either field works alone. If the decision is not in the index, the government sites are asked for it.
- **Local first**: results come from the app's own index. The government sites are searched only when the index has nothing for the query, or when the user clicks "Canlı kaynaklarda da ara".
- **"Canlı kaynaklarda da ara"**: shown above the results and on the empty state whenever there is query text. It repeats the search and also asks the court sites, which takes several seconds. What they return is stored, but shown only if it matches the query, ranked with everything else: for a query of several words the sites send back loosely related or merely recent decisions. A notice says how many matching new documents were added, or that none were.
- **Progress**: a plain "Aranıyor…" for a local search; a two-step progress box only while the live sites are being searched.
- **Result notices**:
  - the result count, shown as "200+ sonuç" when more match than are returned;
  - "court sites were also searched" when a live search ran;
  - "no document contains all the words; closest matches shown";
  - "more matches exist; narrow with filters".
- **Paging**: 20 results per page with Önceki / Sonraki, up to 200 results per query (500 when browsing with no query).
- **Duplicate collapsing**: a "+N benzer karar" badge on the card.
- **Result card**: type badge, source, chamber, date, E./K. numbers, and a snippet centred on the query. Clicking opens the detail page.
- **Empty state**: a message, and whether the live sites were already searched.
- **Error state**: a message when the server cannot be reached or the session has expired.
- **Source freshness line** under the filters: when each court source was last updated, or "henüz güncellenmedi".

## 4. Mevzuat Arama (`/mevzuat`)

- Same search, matching, notices, paging, sort toggle and "Canlı kaynaklarda da ara" as Karar Arama, restricted to legislation.
- Norm-type filter (Kanunlar, Yönetmelikler, …) populated from indexed data.
- Source freshness line, as on Karar Arama.

## 5. Document detail (`/karar/:id`)

- Metadata header, full text, "Maddeler" list (legislation articles), and "Atıf Yapılan Kaynaklar" with links to cited documents.
- **"Kütüphaneye ekle"**: opens a small form for folder, note and tags; after saving, the button reads "✓ Kaydedildi". Saving a document that is already in the library succeeds and returns the existing item. A failed save shows "Kaydedilemedi — tekrar dene".
- **"Dosyaya ekle"**: links the decision to one of the user's matters; it then appears under that matter's linked decisions.
- **AI summary**: generated on request: a summary, the subject of the dispute and the outcome, marked as AI-generated. It is stored, so the next visitor sees it without waiting. References in the summary that could not be found in the text are listed as a warning. With no AI provider configured the button reports that.
- **Benzer kararlar**: decisions closest in meaning to this one, when there are any close enough. Absent for documents without an embedding.
- **Finality badge** on a decision when the source states whether it is final.
- **Künye**: what the document's own text says about it, read by rule when it was stored: court, case type, filing date, outcome (marked as read from the ruling, or as stated by the source for AYM), appeal route, Official Gazette; for laws their number, adoption date and Gazette; and the laws and code articles the text mentions. When the source's listing gave different numbers or a different date than the text, a notice shows the listing's values and says the text's were used.
- **"Bu belge hakkında soru sor"**: creates a chat scoped to that document and navigates to it.
- **Cited passage**: opened from a chat source (`?p=start-end`), the page scrolls to that passage and highlights it.
- **Back link**: "← Karar aramasına dön" on a decision, "← Mevzuat aramasına dön" on legislation.

## 6. AI Sohbet (`/sohbet`, `/sohbet/:id`)

- **New chat**: a session is created on the first message and titled from the first 60 characters of the question.
- **Session history sidebar**: lists sessions, switches between them, and reloads saved messages with their sources and checks.
- **Rename and delete** a session from the sidebar (✎ and ✕ on hover or keyboard focus). Delete asks for confirmation.
- **Conversation**: a follow-up question is answered in the context of the earlier turns, and is searched for with the topic of the conversation, not just its own words.
- **Streaming answer**: a "looking for sources" indicator, then the sources, then the answer as it is written. Input is disabled while an answer is in progress. Sources come from the app's own index; the government sites are searched, with a progress box, only when the index has nothing for the question.
- **Response mode** selector per question: Sade dil / Hukukçu modu, defaulting to the user setting.
- **Formatting**: headings, bold, italics, inline code, bullet and numbered lists and horizontal rules in an answer are rendered as such. Anything else a model writes, such as a table, is shown as the characters it wrote.
- **Citation markers**: each claim ends with a marker such as `2.1` (source 2, passage 1). Clicking one opens that source and highlights the passage. A marker pointing at something the answer was not given is shown struck through in red.
- **Sources**: each source expands to show the passages that were given to the model, each with "Belgede göster", which opens the document scrolled to that passage and highlighted, plus "Kaynağın tamamını görüntüle". Sources from a synced UYAP document have no page to open.
- **Monthly allowance**: each answered question counts against the plan's allowance. A question that got no answer from the model (nothing relevant found, no provider, a failure before any text) is not counted. When the allowance is used up, the question is refused with a message saying so.
- **"Hatalı atıf bildir"** under a stored answer that made claims from sources: a short form; the answer, the question and the sources are sent for review, and a confirmation replaces the link.
- **Citation check** under every grounded answer:
  - a note that the markers, case numbers, law numbers and article numbers in the answer were found in the sources, with a reminder that this does not mean the source was interpreted correctly; or
  - a warning listing each reference that was not found in the sources.
- **Document-scoped chat**: answers only from that document, with a banner; much more of the document is given to the model.
- **Matter-scoped chat**: answers from the matter's synced UYAP documents plus linked decisions, with a banner. Identity numbers, IBANs, phone numbers and e-mail addresses in those documents are masked before the text is sent to the AI provider; names are not.
- **No sources found**: a fixed "could not find a relevant source" reply.
- **No AI provider configured**: a reply saying so, while still listing the retrieved sources.
- **Provider failure**: a message specific to the cause (key rejected, subscription or payment problem, usage limit, timeout, provider outage, request rejected).
- **Interrupted answer**: if the provider fails part-way, or the tab is closed, the text that had arrived is kept and marked "Bu yanıt yarıda kesildi", including after a reload.
- **Length limit**: an answer cut off by the output limit ends with a note saying so.
- **Empty state** greeting with the user's name, and a legal disclaimer under the input.

## 7. Dosyalarım (`/dosyalarim`, `/dosyalarim/:id`)

- **Kanban board** with five stage columns (Ön İnceleme, Dilekçe Hazırlığı, Duruşma Bekleniyor, Karar, Kapanış), per-column counts and an empty "Boş" placeholder.
- **Create matter**: title is required, client is optional.
- **Move stage** via the dropdown on the card.
- **UYAP badge** on matters linked to a synced case file, and a hint text when there are none.
- **Automatic matters**: a UYAP dosya synced for the first time appears as a matter titled with its court and dosya number, in the "Duruşma Bekleniyor" column.
- **Matter detail**:
  - stage badge, title and client, with "Düzenle" to change title and client and "Dosyayı sil" (after confirmation; the UYAP dosya and library items are not deleted);
  - UYAP block when linked: dosya no, court, dosya type, last sync time, parties, hearings, procedural history (safahat) and synced documents, with "(metin yok)" beside a document whose text could not be read;
  - a control in that block to merge this matter into another of the user's matters that has no UYAP dosya: the dosya, tasks, linked decisions, chats and notes move there and this matter is deleted, after confirmation;
  - deadlines for this matter, with a "Tümünü gör" link;
  - notes, with edit and save;
  - linked decisions;
  - "Bu dosya hakkında soru sor".

## 8. Kütüphane (`/kutuphane`)

- List of saved documents, with a "Tümü" view and a per-folder filter showing item counts.
- Create folder (Enter or ✓), rename a folder, delete a folder.
- Edit an item: folder, note and tags.
- Remove an item ("Kaldır").
- Note and tags are displayed when present.
- Empty state message.

## 8a. Belgelerim (`/belgelerim`, `/belgelerim/:id`)

- **Upload** a PDF, Word (.docx), UDF or text file, up to 15 MB. Any other type, an oversized file or an unreadable one is refused with the reason.
- The list shows each upload and whether its text could be read. A scanned PDF with no text layer is accepted and marked as having no text; nothing below works for it.
- **Document page**: the extracted text, and
  - an AI **summary and chronology** (a dated list of events), generated on request and stored with the upload;
  - **precedents**: decisions from the index closest in meaning to the document;
  - **a chat about the document**, which answers only from this upload, with a banner;
  - delete.
- Identity numbers, IBANs, phone numbers and e-mail addresses are masked before an upload's text is sent to the AI provider; names are not.
- Uploads are visible only to their owner.

## 8b. Dilekçeler (`/dilekceler`, `/dilekceler/:id`)

- **New draft**: choose a template and optionally a matter; the form is built from the template's fields and pre-filled from the matter where it can be. A field left blank appears in the text as `[alan_adı]`.
- **Draft list** with open and delete.
- **Editor**: the title and the text, saved automatically about a second after typing stops, with a save-state line ("Kaydedildi", "Kaydediliyor…", "Kaydedilemedi" with a retry).
- **Emsal karar öner**: searches the index for court decisions (not legislation) on the subject of the dispute; "Atfı taslağa ekle" inserts a citation line at the cursor.
- **Açıklamalar bölümünü yapay zekâya yazdır**: from a statement of the facts (at least 20 characters) and the request, proposes an "açıklamalar" section based on decisions in the index. The proposal lists the sources it was given, shows a warning for any reference not found in them, and enters the draft only through "Öneriyi taslağa ekle".
- **Export**: "Word olarak indir" (.docx); "Yazdır / PDF olarak kaydet" (the browser's print dialog, printing the petition only); "UDF olarak indir (deneysel)".
- A permanent notice that this is a draft the signing lawyer must check.

## 9. Görevler (`/gorevler`)

- Deadline list sorted by due date, showing "N gün kaldı / N gün geçti", the matter name, and `kural` / `UYAP` source badges.
- **UYAP hearings**: each synced hearing is a task with the `UYAP` badge, titled with the court, dosya number and hearing note. It moves when the hearing is rescheduled in UYAP (and becomes pending again if it had been ticked off), and disappears when UYAP no longer lists the hearing.
- Filter: Bekleyenler / Tümü.
- **Manual task**: title, date and an optional matter.
- **Rule-based deadline**: pick a rule and a base date, with an optional matter. The due date is the base date plus the rule's days, and the rule description appears under the form.
- Mark as done (✓ Tamam) or dismissed (✕). Non-pending rows are dimmed.
- **Reminders**: each morning, a pending deadline that is 7 days or 1 day away (or at its own stored offsets), or due that day, raises a notification and an e-mail to the account address, once for each offset. Requires the scheduler (`make beat`) and an e-mail backend; in development the e-mail is printed to the worker's console.
- Disclaimer banner.

## 10. Hesaplama Araçları (`/hesaplama-araclari`)

- **Vekalet Ücreti**: a case value gives a total and a per-bracket breakdown table (example brackets of 16 / 15 / 14 / 14.7 / 10%).
- **Yasal Faiz**: principal, annual rate (default 9), start and end dates give days, interest and total. An end date before the start date should return an error.
- **İcra Harcı**: amount and rate (default 4.55) give the fee.
- TRY currency formatting and a disclaimer banner.
- Every run is saved as a history record, viewable only in Django admin.

## 11. Ayarlar (`/ayarlar`)

- Account info: email and plan.
- **Verification notice** while the address is unverified, with a resend button.
- **Bu ayki kullanım**: used and allowed for each metered feature (AI Sohbet questions, uploads, AI summaries and analyses, AI-drafted sections), a bar for each, and the date the allowance renews.
- **Şifre değiştir**: current and new password. A wrong current password or a weak new one is refused with the reason. Other browsers are signed out; this one stays signed in.
- **Hesabı sil** at the bottom: asks for the password, then removes the account with its matters, library, tasks, chats, drafts, uploads and UYAP connection, and returns to the front page. Not reversible.
- Default AI response mode: save, with a "Kaydedildi ✓" confirmation.
- **UYAP Bağlantısı**:
  - create a device token, shown once with a "Kapat" button;
  - device list with the last successful sync and the number of synced dosyalar;
  - a red "Senkronizasyon çalışmıyor" line with the reason when the extension last failed to read UYAP, cleared by the next successful sync;
  - revoke ("İptal et"). A revoked device disappears from the list and its token stops working.

## 11a. Bildirimler (`/bildirimler`)

- List of notifications, newest first, unread ones marked "● yeni" and read ones dimmed.
- Four kinds: a new document in a synced UYAP file (one notification per sync, listing the documents; none for the first sync of a dosya), a rescheduled hearing (old and new date), a sync problem (at most one a day), and a deadline reminder.
- Clicking a notification marks it read and opens what it is about: the matter, Görevler for a reminder, or Ayarlar for a sync problem.
- "Tümünü okundu say".
- Empty state message.

## 12. Admin Paneli (staff only)

### Crawler tab (`/admin/crawler`)

- **Coverage table**: per source, the number of documents, "Künye sorunu" (documents whose text contradicted the listing, plus decisions with no date), the range of decision dates, the number of chambers, the last completed crawl and the count of failed jobs, with a "taranıyor" marker while a crawl is unfinished. A summary line gives the total and how many documents are waiting for an embedding.
- **Source picker**: only sources that have a crawler. Five exist: Yargıtay, Danıştay, Bölge Adliye ve İlk Derece Mahkemeleri (UYAP Emsal), Anayasa Mahkemesi and Mevzuat Bilgi Sistemi.
- **Crawl type**, limited to what the chosen source supports:
  - date range (Yargıtay, Danıştay, UYAP Emsal): every decision dated in the range, one day at a time, newest first;
  - full list (Anayasa Mahkemesi, mevzuat.gov.tr);
  - keyword crawl (all except Anayasa Mahkemesi): keyword textarea and a per-keyword page cap of 1–300; blank uses the default list.
- Page size (1–100) and an option to re-download documents already in the index. Without it, stored documents are skipped.
- **Archive crawl and daily update.** A crawl started here is an archive crawl (backfill): it ends when it has covered what was asked. One may be unfinished per source; while it is, the start button is disabled for that source. Separately, every source is updated automatically at 03:00 and 15:00 for newly published documents, also while an archive crawl runs; the two take turns on each site rather than doubling the request rate. The coverage table shows the last daily update and the last archive crawl per source, and the job history labels each job with its kind.
- **Günlük güncelleme table**: per source, what the daily update reads (the last 14 days by date, or the top of the listing until three pages bring nothing new), when it last ran and with what result, and "Şimdi güncelle" to run it now (refused while one is running).
- **Arşiv taraması form**: opens on a court that can be read by date, explains what the chosen crawl type will do, and shows how many days a date range covers. The end date cannot be in the future.
- **Validation messages**: missing or reversed dates, and an end date in the future.
- **Job history**: status, units done out of total, progress note, counts (new, already present, updated, failed), who started it or "otomatik", and the error log. Refreshes every 4 seconds while a job is pending or running.
- **Pause, resume and cancel** on each unfinished job. Cancel asks for confirmation. A resumed crawl continues from the page it stopped at.
- **Missed searches**: in keyword mode, a link adds the queries users searched for and did not find to the keyword box. Starting the crawl removes them from that list.
- **Automatic behaviour**: a crawl pauses itself after five listing failures in a row. Daily updates need the scheduler (`make beat`, or the `beat` container in production).

### LLM Ayarları tab (`/admin/llm`)

- Provider picker: Anthropic, OpenAI, Google, Mistral.
- API key field with show/hide.
- "Modelleri Getir", which fetches the live model list from the provider and surfaces provider errors.
- "Kaydet ve Etkinleştir".
- Active-config banner with a masked key (last 4 characters).
- Falls back to the `ANTHROPIC_API_KEY` environment variable when nothing is configured.

### Django admin (`/django-admin/`)

- CRUD for users, organizations, countries, sources, documents, citation links, matters, folders, library items, deadline rules, deadlines, petition templates, fee calculations, chat sessions, UYAP devices and case files.
- A second crawler start form on the CrawlJob list. It starts each source's default crawl only; date ranges and pause/resume/cancel are in the app's own admin panel.

## 13. UYAP browser extension

Source: [extension/](../extension/)

- **Popup**: paste the device token (the API address is under "Gelişmiş"), save, and see a "Bağlı" status.
- **"Şimdi senkronize et"** in the popup, with the outcome of the last attempt and its time shown beneath. It asks for a UYAP tab to be open, or refreshed, when it cannot reach one.
- **Content script** on `avukat.uyap.gov.tr`: reads the UYAP session and pulls the case-file list 2 seconds after load and every 5 minutes. The request body and field mapping are unverified against a real UYAP session, and the per-dosya calls (parties, hearings, history, documents) are not made at all yet.
- **Failure reporting**: when the content script cannot read UYAP it logs the full response, shows the reason in the popup, and reports it to the app. A lawyer who is simply not logged in to UYAP is not reported as a failure.
- **Production build**: `node extension/build.mjs https://<api>/api/v1` writes `extension/dist/` with that address built in and permissions for UYAP and that host only.
- **Sync endpoints** (device-token auth):
  - `POST /uyap/sync/case-files/`: idempotent upsert by dosya no; creates a matter for a new dosya; returns our id for each dosya number;
  - `POST /uyap/sync/case-files/<id>/parties/`: replaces the party list;
  - `POST /uyap/sync/case-files/<id>/hearings/`: brings UYAP-sourced hearings and their tasks in line with the payload; hearings added by hand are untouched;
  - `POST /uyap/sync/case-files/<id>/events/`: replaces the procedural history;
  - `POST /uyap/sync/case-files/<id>/documents/`: upsert by evrak id, text as `full_text` or the UDF file as `udf_base64`;
  - `POST /uyap/sync/status/`: the extension reports that it could not read UYAP.
- A revoked or invalid token is rejected, and each sync updates the device's last-sync time.

## 14. Backend-only features (no UI, test via the API)

- **Petition templates**: `POST /practice/templates/<key>/render/` renders a template without saving a draft. Templates are created in Django admin.
- **Library**: nested folders.
- **Notifications**: `GET /notifications/` (with an `unread` count), `POST /notifications/<id>/read/`, `POST /notifications/read_all/`.
- **Chat session**: rename and delete.
- **Deadline**: edit, delete and custom reminder offsets (the offsets are used by the daily reminder task).
- **Upload and draft endpoints**: `/practice/uploads/` (`analyze`, `precedents`), `/practice/drafts/` (`suggest_precedents`, `draft_section`, `export?type=docx|udf|txt`), `POST /documents/<id>/summary/`, `GET /documents/<id>/similar/`.
- **Upload limits**: `UPLOAD_MAX_BYTES` (15 MB). `SIMILAR_DOCUMENTS_MAX_DISTANCE` (0.12) sets how close a decision must be to count as similar.
- **Paginated search**: `GET /documents/`, the non-streaming variant.
- **Vekalet calculator** with custom brackets.
- **Allowances and limits**: `GET /auth/usage/`, `GET /auth/plans/` (public). A used-up allowance answers 402 with `code: quota_exceeded`; an unverified address, where verification is required, 403 with `code: email_unverified`; a rate limit 429 with `code: throttled` and `retry_after` seconds.
- **Rate limits** (per minute unless stated): login 10, registration 10 an hour, password reset 5 an hour, public calculators 30, all per address; search 60 and model calls 20, per user.
- **Citation reports**: `POST /chat/messages/<id>/report/`; reviewed in Django admin under "Citation reports".
- **Busy server**: a request that cannot get a database connection is answered 503 with `code: busy` and `Retry-After`.
- **Django admin sign-in** is limited to ten attempts per address per five minutes.
- **Operations**: `GET /health/ready/` (database and cache; 503 when either fails), and a daily digest e-mailed to `ADMIN_EMAILS` when something needs attention ([deployment.md](deployment.md)).
- **Reference and health endpoints**: `GET /health/`, `/jurisdictions/countries/`, `/jurisdictions/sources/`, `/uyap/case-files/`.
- **Data isolation**: matters, links, folders, library items, deadlines, chat sessions, devices and case files are all filtered to the owner. A write that refers to another user's object (a chat scoped to their matter, a deadline on their matter, an item in their folder) is rejected with 400. Covered by `backend/tests/test_isolation.py`.
- **Search switches**: `LIVE_SEARCH_ENABLED=false` and `EMBEDDINGS_ENABLED=false` in the environment turn off live government-site search and the semantic leg; search and chat then use the local full-text index alone. `SEARCH_MIN_LOCAL_RESULTS` sets how few local results trigger an automatic live search (default 1).
- **Search API parameters**: `live=true` forces a live search; `page` selects a page of the stream endpoint. Responses carry `fallback`, `live_search`, `live_added`, `semantic` and `more_available`.
- **Missed searches**: `GET /ingestion/crawl-jobs/missed_searches/` (staff only) lists queries the index had nothing for.
- **Coverage**: `GET /ingestion/coverage/` (staff only), the data behind the coverage table.
- **Crawl control**: `POST /ingestion/crawl-jobs/<id>/pause/`, `/resume/`, `/cancel/` (staff only; 409 when the job is not in a state the action applies to).
- **Benchmark**: `manage.py run_benchmark <file> [--retrieval-only] [--output …] [--min-hit-rate …] [--min-citation-validity …]`; `make benchmark` runs the sample set, retrieval only.
- **Management commands**: `seed_sample_data`, `seed_practice_data`, `seed_demo_uyap_data --email`, `backfill_normalized_text`.

## Known gaps

- **The extension has never been shown to read UYAP.** Its one UYAP call is written from the portal's code, not from a captured request, and it makes none of the per-dosya calls. Everything downstream of it (matters, hearing tasks, notifications, document text, chat over a matter) works and is tested by pushing data to the sync API directly; `seed_demo_uyap_data` does the same for a demo.
- **There is no way to pay.** Plans and allowances are enforced, but a plan is changed only by a staff member in Django admin. The allowance numbers are placeholders.
- **Nothing is deployed.** The deployment files exist and are exercised by CI; no host, domain or mail provider has been used.
- **The legal texts are drafts**, unreviewed and with placeholders for the operator.
- **E-mail is not connected to a provider.** Verification, password reset, deadline reminders and the operations digest are written and tested, but in development they are only printed. UYAP notifications are in-app only.
- **An account's e-mail address cannot be changed.**
- **UDF export is unverified.** The file has never been opened in UYAP Doküman Editörü. Word export is the dependable one.
- **Scanned documents cannot be read.** There is no OCR; an upload without a text layer is stored but cannot be summarised, searched against or asked about.
- **The model-written features have only been run against the test stand-in**: decision summaries, upload analysis and drafted petition sections work mechanically, and their quality with a real provider has not been assessed.
- **PDF export is the browser's print dialog**, not a generated file.
