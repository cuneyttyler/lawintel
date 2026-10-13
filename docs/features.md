# Hukuk Asistanı — feature inventory

A list of every feature the app implements, grouped by screen, for use as a manual testing reference.

It was compiled on 2026-10-13 by reading the routes, views and API code. Nothing was run to produce it, so it describes what the code implements, not what is confirmed working.

Automated tests were added afterwards, in Phase 1 of the development plan: a backend suite in `backend/tests/` and browser tests in `frontend/e2e/`. Lines below that changed as a result of that work have been updated.

Local URLs: frontend `http://localhost:5181/`, API `http://127.0.0.1:5001/api/v1/`, Django admin `http://127.0.0.1:5001/admin/`. API paths below are relative to the API base.

## 1. Authentication and session

- **Register** (`/register`): username, email, password. It logs you in automatically, and Django password validators apply (minimum length, common password, numeric-only, similar to the email or username).
- **Login** (`/login`): email and password, with an error message on bad credentials.
- **Redirect after login**: an unauthenticated visit to a protected URL goes to `/login?redirect=…` and returns there after login.
- **Public-page guard**: logged-in users visiting `/login` or `/register` are sent to search.
- **Token refresh**: an expired access token (8 hours) is silently refreshed on a 401 and the request retried. The refresh token lasts 14 days.
- **Session persistence**: tokens live in localStorage, so a reload keeps you logged in. An invalid token clears the session.
- **Logout**: the "Çıkış" button in the sidebar.
- **Staff guard**: `/admin/*` routes redirect non-staff users to search, and the "Admin Paneli" nav link is hidden for them.

## 2. App shell

Source: [AppLayout.vue](../frontend/src/layouts/AppLayout.vue)

- Left nav with seven items (Karar Arama, Mevzuat Arama, AI Sohbet, Dosyalarım, Kütüphane, Görevler, Hesaplama Araçları), plus Admin Paneli (staff only) and Ayarlar.
- Active-item highlighting. "Dosyalarım" stays active on the matter detail page.
- User footer showing an initials avatar, email and tier label (Ücretsiz / Pro / Kurumsal).
- `/` redirects to `/arama`.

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
- **"Canlı kaynaklarda da ara"**: shown above the results and on the empty state whenever there is query text. It repeats the search and also asks the court sites, which takes several seconds; what they return is stored and listed first.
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
- **"Kütüphaneye ekle"**: changes to "✓ Kaydedildi". Saving a document that is already in the library succeeds and returns the existing item. A failed save shows "Kaydedilemedi — tekrar dene".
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
- **Citation markers**: each claim ends with a marker such as `2.1` (source 2, passage 1). Clicking one opens that source and highlights the passage. A marker pointing at something the answer was not given is shown struck through in red.
- **Sources**: each source expands to show the passages that were given to the model, each with "Belgede göster", which opens the document scrolled to that passage and highlighted, plus "Kaynağın tamamını görüntüle". Sources from a synced UYAP document have no page to open.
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
- **Matter detail**:
  - stage badge, title and client;
  - UYAP block (dosya no, mahkeme, hearings, synced documents) when linked;
  - deadlines for this matter, with a "Tümünü gör" link;
  - notes, with edit and save;
  - linked decisions;
  - "Bu dosya hakkında soru sor".

## 8. Kütüphane (`/kutuphane`)

- List of saved documents, with a "Tümü" view and a per-folder filter showing item counts.
- Create folder (Enter or ✓).
- Remove an item ("Kaldır").
- Note and tags are displayed when present.
- Empty state message.

## 9. Görevler (`/gorevler`)

- Deadline list sorted by due date, showing "N gün kaldı / N gün geçti", the matter name, and `kural` / `UYAP` source badges.
- Filter: Bekleyenler / Tümü.
- **Manual task**: title, date and an optional matter.
- **Rule-based deadline**: pick a rule and a base date, with an optional matter. The due date is the base date plus the rule's days, and the rule description appears under the form.
- Mark as done (✓ Tamam) or dismissed (✕). Non-pending rows are dimmed.
- Disclaimer banner.

## 10. Hesaplama Araçları (`/hesaplama-araclari`)

- **Vekalet Ücreti**: a case value gives a total and a per-bracket breakdown table (example brackets of 16 / 15 / 14 / 14.7 / 10%).
- **Yasal Faiz**: principal, annual rate (default 9), start and end dates give days, interest and total. An end date before the start date should return an error.
- **İcra Harcı**: amount and rate (default 4.55) give the fee.
- TRY currency formatting and a disclaimer banner.
- Every run is saved as a history record, viewable only in Django admin.

## 11. Ayarlar (`/ayarlar`)

- Account info: email and plan.
- Default AI response mode: save, with a "Kaydedildi ✓" confirmation.
- **UYAP Bağlantısı**:
  - create a device token, shown once with a "Kapat" button;
  - device list with last-sync time;
  - revoke ("İptal et"). A revoked device disappears from the list and its token stops working.

## 12. Admin Paneli (staff only)

### Crawler tab (`/admin/crawler`)

- **Coverage table**: per source, the number of documents, the range of decision dates, the number of chambers, the last completed crawl and the count of failed jobs, with a "taranıyor" marker while a crawl is unfinished. A summary line gives the total and how many documents are waiting for an embedding.
- **Source picker**: only sources that have a crawler. Five exist: Yargıtay, Danıştay, Bölge Adliye ve İlk Derece Mahkemeleri (UYAP Emsal), Anayasa Mahkemesi and Mevzuat Bilgi Sistemi.
- **Crawl type**, limited to what the chosen source supports:
  - date range (Yargıtay, Danıştay, UYAP Emsal): every decision dated in the range, one day at a time, newest first;
  - full list (Anayasa Mahkemesi, mevzuat.gov.tr);
  - keyword crawl (all except Anayasa Mahkemesi): keyword textarea and a per-keyword page cap of 1–300; blank uses the default list.
- Page size (1–100) and an option to re-download documents already in the index. Without it, stored documents are skipped.
- **One unfinished crawl per source.** While one is pending, running or paused, the start button is disabled for that source.
- **Validation messages**: missing or reversed dates, and an end date in the future.
- **Job history**: status, units done out of total, progress note, counts (new, already present, updated, failed), who started it or "otomatik", and the error log. Refreshes every 4 seconds while a job is pending or running.
- **Pause, resume and cancel** on each unfinished job. Cancel asks for confirmation. A resumed crawl continues from the page it stopped at.
- **Missed searches**: in keyword mode, a link adds the queries users searched for and did not find to the keyword box. Starting the crawl removes them from that list.
- **Automatic behaviour**: a crawl pauses itself after five listing failures in a row, and every source is re-crawled nightly at 03:00 when the scheduler is running.

### LLM Ayarları tab (`/admin/llm`)

- Provider picker: Anthropic, OpenAI, Google, Mistral.
- API key field with show/hide.
- "Modelleri Getir", which fetches the live model list from the provider and surfaces provider errors.
- "Kaydet ve Etkinleştir".
- Active-config banner with a masked key (last 4 characters).
- Falls back to the `ANTHROPIC_API_KEY` environment variable when nothing is configured.

### Django admin (`:5001/admin/`)

- CRUD for users, organizations, countries, sources, documents, citation links, matters, folders, library items, deadline rules, deadlines, petition templates, fee calculations, chat sessions, UYAP devices and case files.
- A second crawler start form on the CrawlJob list. It starts each source's default crawl only; date ranges and pause/resume/cancel are in the app's own admin panel.

## 13. UYAP browser extension

Source: [extension/](../extension/)

- **Popup**: paste the device token and optionally an API address, save, and see a "Bağlı" status.
- **Content script** on `avukat.uyap.gov.tr`: reads the UYAP session and pulls the case-file list 2 seconds after load and every 5 minutes. The extension's own README says the request body and field mapping are unverified against a real UYAP session.
- **Sync endpoints** (device-token auth):
  - `POST /uyap/sync/case-files/`: idempotent upsert by dosya no;
  - `POST /uyap/sync/case-files/<id>/hearings/`: replace-all for UYAP-sourced rows;
  - `POST /uyap/sync/case-files/<id>/documents/`: upsert by evrak id.
- A revoked or invalid token is rejected, and each sync updates the device's last-sync time.

## 14. Backend-only features (no UI, test via the API)

- **Petition templates**: `GET /practice/templates/` and `POST /practice/templates/<key>/render/` with merge-field substitution.
- **Link a document to a matter**: `POST /practice/matter-links/`. This is the only way "Bağlantılı Kararlar" gets populated.
- **Library**: setting note, tags or folder on save; renaming and deleting folders; nested folders.
- **Matter**: delete, and edit title or client.
- **Chat session**: rename and delete.
- **Deadline**: edit, delete and custom reminder offsets. Offsets are stored only; nothing sends reminders.
- **Paginated search**: `GET /documents/`, the non-streaming variant.
- **Vekalet calculator** with custom brackets.
- **Reference and health endpoints**: `GET /health/`, `/jurisdictions/countries/`, `/jurisdictions/sources/`, `/uyap/case-files/`.
- **Data isolation**: matters, links, folders, library items, deadlines, chat sessions, devices and case files are all filtered to the owner. A write that refers to another user's object (a chat scoped to their matter, a deadline on their matter, an item in their folder) is rejected with 400. Covered by `backend/tests/test_isolation.py`.
- **Search switches**: `LIVE_SEARCH_ENABLED=false` and `EMBEDDINGS_ENABLED=false` in the environment turn off live government-site search and the semantic leg; search and chat then use the local full-text index alone. `SEARCH_MIN_LOCAL_RESULTS` sets how few local results trigger an automatic live search (default 1).
- **Search API parameters**: `live=true` forces a live search; `page` selects a page of the stream endpoint. Responses carry `fallback`, `live_search`, `semantic` and `more_available`.
- **Missed searches**: `GET /ingestion/crawl-jobs/missed_searches/` (staff only) lists queries the index had nothing for.
- **Coverage**: `GET /ingestion/coverage/` (staff only), the data behind the coverage table.
- **Crawl control**: `POST /ingestion/crawl-jobs/<id>/pause/`, `/resume/`, `/cancel/` (staff only; 409 when the job is not in a state the action applies to).
- **Benchmark**: `manage.py run_benchmark <file> [--retrieval-only] [--output …] [--min-hit-rate …] [--min-citation-validity …]`; `make benchmark` runs the sample set, retrieval only.
- **Management commands**: `seed_sample_data`, `seed_practice_data`, `seed_demo_uyap_data --email`, `backfill_normalized_text`.

## Known gaps

- **UYAP hearings never become tasks.** No code creates deadlines from synced hearings, so the `UYAP` badge can only appear on a row made in Django admin. Hearings do show on the matter page.
- **The extension only sends the case-file list.** The hearings and documents sync endpoints work, but nothing in the content script calls them. Exercise them with curl or the `seed_demo_uyap_data` command.
