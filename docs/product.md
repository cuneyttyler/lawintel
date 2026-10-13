# Product: [Name TBD] — AI-Native Legal Research & Practice Platform (Turkey)

## 1. One-liner

The legal research platform where every piece of data — public case law, legislation, and a lawyer's own UYAP case files — is a source you can ask questions of in natural language, and every AI answer comes back grounded in a verifiable citation.

## 2. Why now / market context

**Global signal:** Legal AI has moved from novelty to infrastructure. Harvey ($11B valuation, 100k+ lawyers) and Thomson Reuters' CoCounsel (built into Westlaw/Practical Law) have proven that RAG-grounded, citation-checked research assistants are what the market pays for — not generic chatbots. The differentiator these leaders compete on isn't "does it have AI," it's "can I trust the citation without re-checking it myself."

**Turkey-specific landscape (why the timing is right, and why this is hard):**

- **Lexpera (Kazancı)** is the entrenched incumbent: ~2.5M decisions, decades of legal publishing data, and a beta AI assistant ("LEXI"). This is the data-moat competitor — hard to out-cover, easier to out-execute on AI trust and price.
- **Lawantra** and **Lawyer Team** are AI-native challengers already doing UYAP automation via a local desktop "agent" pattern (credentials/e-imza never leave the lawyer's machine) plus precedent-recommendation AI. This validates the UYAP integration approach described in §7 — it's the accepted pattern in this market, not a novel risk we're introducing.
- **No official public API** exists for karararama.yargitay.gov.tr, danistay.gov.tr, aym.gov.tr, or UYAP. Everyone in this space (including the open-source `yargi-mcp` project) works around this with scraping + unofficial shared backend endpoints (e.g. the "Bedesten" API observed across court search systems). We instead integrate directly with each government site's own underlying API (technical.md §7) — no third-party wrapper in the path. This is normal for the market but is a standing operational risk (see §12) — sites can change, rate-limit, or block.
- **Regulatory/ethics ground is live, not settled.** Türkiye Barolar Birliği (TBB) is running its own "AI-assisted lawyer assistant" workstream and regional bar associations have published AI usage guidance. Full professional responsibility for AI-assisted work product stays with the lawyer under Avukatlık Kanunu — the product must be designed to support that responsibility, not obscure it.
- **Hallucination is the central trust risk in legal AI, not a footnote.** General-purpose LLMs hallucinate legal citations in an estimated 58–82% of legal queries; domain-grounded RAG tools bring this down to 17–33% — still nonzero. Mata v. Avianca (fabricated citations submitted to a real court) is the industry's cautionary tale. This directly shapes the AI Assistant's design principles in §5.

**The opening:** No current Turkish player combines (a) unified multi-court search, (b) an AI assistant trustworthy enough to cite in a filing, (c) UYAP case sync, and (d) pricing accessible to solo/small-firm lawyers — in one product, at one price point below Lexpera/Kazancı's institutional tiers.

## 3. Target users (v1: all three, differentiated by tier — see §9)

| Persona | Need | Primary surface |
|---|---|---|
| **Citizen / general public** | "What does the law say about my situation?" in plain language; understand a decision they were sent | Free-tier search + capped AI chat, plain-language mode |
| **Solo lawyer / small firm** | Fast precedent research, draft support, daily UYAP file tracking without expensive institutional subscriptions | Pro tier: full search, higher AI volume, UYAP sync, practice tools (§8) |
| **Enterprise legal / large firm** | Multi-seat research, audit trail of AI usage, admin controls, API/integration into internal tools | Enterprise tier: seats, SSO, usage governance, API access, shared libraries/playbooks |

Because all three ship from day one, the product must hold two things in tension: approachable enough for a citizen with no legal training, and rigorous enough (full citations, chamber/date filters, verbatim source text) for a lawyer preparing a filing. This is solved with **mode**, not separate products — the same underlying search/AI engine, with a plain-language response style for public users and a technical/citation-dense style for professional users, switchable per query.

## 4. Positioning pillars (the four-part wedge)

1. **Trustworthy AI answers** — the flagship differentiator. Every AI-generated claim traces to a specific, clickable source passage. No unsourced assertions. This is the pitch to lawyers specifically: "the AI answer you can put in front of a judge because you can verify it in one click."
2. **Price / accessibility** — tiered pricing reaching solo/small-firm lawyers currently priced out of full Lexpera/Kazancı access, and a free tier for the public.
3. **Unified workflow** — one app for search + AI + UYAP sync + practice management (§8), vs. today's fragmented tools (Lexpera for research, Lawantra for UYAP, separate again for drafting and case tracking).
4. **Modern UX** — fast, mobile-capable, built like a 2026 product, not a 2005 legal database.

## 5. Core feature: the AI Assistant (cross-cutting, not a bolted-on chatbot)

This is the product's spine. Per your explicit requirement: **any data in the app must be questionable through AI chat** — public case law, legislation, and (from Phase 2) the lawyer's own synced UYAP files and matters (§8.1).

### 5.1 Design principles (non-negotiable, given the hallucination research above)

- **No answer without a citation.** Every factual/legal claim in an AI response links to the specific decision paragraph, article, or document it came from. If the assistant can't ground a claim, it says so instead of guessing.
- **Retrieve, don't recall.** The model never answers from parametric memory about "what Turkish law says" — it retrieves relevant kararlar/mevzuat passages first (RAG), then answers only from what was retrieved. This is what keeps the product in the 17–33% hallucination band instead of the 58–82% general-LLM band, and the target is to keep pushing that number down over time.
- **Show the retrieval, not just the answer.** Users can always expand "sources used" and see the actual retrieved passages, not just a link list — matching the "hyperlinks or excerpted source documents" best practice from legal AI research.
- **Show the work in real time.** The assistant streams: a visible "kaynaklar aranıyor" state while retrieval runs, then the answer token-by-token once sources are known — not a silent wait followed by a wall of text. Retrieval latency is inherent to hybrid search (§6); hiding it behind a static spinner reads as broken, showing it as "searching Yargıtay/Danıştay/mevzuat.gov.tr live" reads as thorough.
- **Contextual + global chat.** A global assistant for open-ended research questions, and a scoped assistant pinned to a single decision/document/matter ("ask this karar a question," "summarize this matter's safahat") — same engine, narrowed retrieval scope.
- **Explicit non-advice framing.** The assistant is a research tool, not a substitute for legal advice, and this is stated in-product (aligned with TBB guidance and to manage liability) — but framing should not undercut trust in citation accuracy; the distinction is "we don't give you a legal conclusion/strategy, we give you accurately grounded source material."
- **Consistency checks.** Internally, vary phrasing/re-run retrieval on ambiguous queries and flag low-confidence or conflicting-source answers rather than presenting false certainty — directly responding to the "vary your questions and check for consistent answers" best practice, but doing it for the user instead of requiring them to.

### 5.2 What it can answer (by phase)

- **Phase 1:** Natural-language questions over public karar + mevzuat corpus ("Yargıtay'ın [konu] hakkındaki güncel içtihadı nedir?", "Bu kararın emsal teşkil ettiği durumlar neler?").
- **Phase 2 (post-UYAP):** Questions over the lawyer's own synced case files ("Bu dosyada bir sonraki duruşma ne zaman?", "Bu dosyadaki tüm evrakı özetle"), and cross-referencing: "bu davadaki iddiaya benzer emsal kararlar var mı?"
- **Phase 3:** Drafting support grounded in retrieved precedent (§8.4) and precedent-status-aware answers ("bu karar hâlâ dayanak olarak kullanılıyor mu?", §8.5) — not freeform generation.

## 6. Core feature: unified karar & mevzuat search

- **Sources (v1, confirmed):** Yargıtay (karararama.yargitay.gov.tr), Danıştay (karararama.danistay.gov.tr), Anayasa Mahkemesi / AYM (kararlarbilgibankasi.anayasa.gov.tr), mevzuat.gov.tr (kanun/yönetmelik/resmi gazete).
- **Hybrid retrieval, not scrape-only:** the app maintains its own indexed copy of all four sources for fast search and RAG, *and* queries each source's own live search API directly (technical.md §7 has the exact endpoints, reverse-engineered from each site's own client-side code — no third-party wrapper). The live query catches anything not yet indexed; the own index gives speed and repeat-query performance. Any live-only hit found is persisted into our own index on the way through, so the same query is fast the second time — the freshness gap self-heals rather than needing a manual backfill job.
- **Unified search:** one query surface across all courts, not three separate portals — a direct improvement over both the government sites and (per available info) how incumbents present multi-court search.
- **Filters:** chamber/daire, date range, decision type (esas/karar no.), keyword and exact-phrase search — matching the granularity power users expect (the `yargi-mcp` prior art shows ~79 chamber filters across Yargıtay+Danıştay as the bar for filter depth).
- **Citation graph:** kararlar link to the mevzuat articles they cite and to related/cited kararlar, so both search and the AI assistant can traverse "what does this decision rely on" — this is what makes grounded AI answers possible, and it's also the foundation for precedent-status indicators (§8.5).
- **Freshness:** defined re-sync cadence per source (courts publish on different schedules); staleness should be visible to the user ("kaynak son güncelleme: ...") since research accuracy depends on it.

### 6.1 Multi-country architecture (Turkey is market #1, not the only market)

The product is designed country-agnostic from Phase 0, not retrofitted later: every source (court, legislation registry, bar/case-management system) is modeled as a pluggable adapter under a `Country`/`Jurisdiction` concept, so adding a second country is "write new adapters," not "redesign the data model." Turkey ships first with four source adapters (Yargıtay, Danıştay, AYM, mevzuat.gov.tr); the AI assistant, search UI, and RAG pipeline are all written against the country-agnostic abstraction, never against Turkey-specific assumptions. See `technical.md` for the adapter design.

## 7. UYAP integration (Phase 2)

The validated market pattern — used by Av. Asistan and Lawantra, and the one this product follows — is a **browser extension**, not a standalone desktop agent. A lawyer already authenticates into UYAP Avukat Portal in their normal browser with their own e-imza/e-Devlet credentials; the extension reads data out of that already-authenticated session and syncs it to our backend. This is strictly lower-friction and lower-risk than a separate desktop app that would need its own credential flow, and it matches how UYAP's own ecosystem already expects third-party tools to plug in ("tarayıcı eklentileri").

### 7.1 Pairing & security model

1. In-app, the user generates a one-time **device/extension token** (Ayarlar → UYAP Bağlantısı → Token Oluştur) — shown once, the way an API key normally is.
2. The user installs the browser extension and pastes the token in during setup. The token authenticates the extension to our backend as *that user's* sync device; it carries no UYAP credentials at all.
3. The extension only ever reads data already rendered in the lawyer's own authenticated UYAP Avukat Portal tab. It never handles the e-imza, never submits UYAP login forms, and never writes anything back to UYAP. This mirrors the "sunucularımız e-imzanızı görmez, saklamaz, kullanamaz" guarantee that's now table stakes in this market — we should be able to say the same thing, honestly.
4. Multiple devices per user are allowed (desktop at office, laptop at home) and can be revoked individually from Ayarlar, same pattern as revoking an OAuth app.

### 7.2 Sync scope (read-only in Phase 2)

Dosyalar (case files), taraflar (parties), duruşmalar (hearing dates), safahat (procedural history/timeline), and evrak (documents/filings) — the same scope Av. Asistan and Lawantra already sync, because that's the scope lawyers actually need pulled out of UYAP daily. **Writing to UYAP (filing documents, submitting petitions) is explicitly not in scope for Phase 2** — it's a materially larger trust and liability surface (§12) and should be a distinct, later decision made deliberately, not backed into.

### 7.3 What this unlocks

- Synced case files become **Matters** in the practice-management layer (§8.1) — hearing dates auto-populate the deadline engine (§8.3), synced evrak become part of the matter's document set, and safahat gives the AI assistant real procedural context ("bu dosyada bir sonraki adım ne?").
- The lawyer's own case data joins the same RAG pipeline as public case law (§5), scoped so it's only ever retrievable by that lawyer/firm (§10 data isolation) — one retrieval mechanism, not two, so "ask AI about anything in the app" stays true once UYAP data exists too.
- Cross-referencing becomes possible: "bu davadaki iddiaya benzer emsal kararlar var mı?" pulls from both the private matter and the public karar index in one answer.

## 8. Comprehensive practice features (Phase 3)

Phase 1 proved the research/AI core; Phase 2 gets a lawyer's own case data in. Phase 3 is where this stops being "a research tool" and becomes what a solo/small-firm lawyer would actually run their practice from day to day — the gap between us and Lexpera/Kazancı (research-only) and Lawantra (UYAP-only) today. Each piece below is deliberately scoped from what's already proven to work in the category (Clio's matter Kanban, NetDocuments/iManage's document workspaces, CARET Legal's rules-based deadline engine, Harvey/CoCounsel's grounded-drafting playbooks, Shepard's/KeyCite's citator) rather than invented from nothing — the differentiation is having all of it in one place, grounded in the same trustworthy-AI spine as §5, not any single piece being novel.

### 8.1 Dosyalarım — Matter workspaces

One workspace per client matter (whether it originated from a UYAP-synced dosya or was created manually for pre-litigation/advisory work). Clio's Kanban-stage model is the right shape here: a matter moves through firm-configurable stages (default: *Ön İnceleme → Dilekçe Hazırlığı → Duruşma Bekleniyor → Karar → Kapanış*), and everything else in this section attaches to a matter — its linked kararlar/mevzuat, its documents (§8.2), its deadlines (§8.3), its chat sessions (§5.2's contextual chat, scoped to the matter). This is the object every other Phase 3 feature hangs off of.

### 8.2 Kütüphane — Document library

Save any karar, mevzuat article, or uploaded document into folders; annotate with personal notes and highlights; tag for retrieval later. For Enterprise, folders can be shared firm-wide — the NetDocuments/iManage pattern of a matter-centric, versioned workspace, scoped down to what a solo/small firm actually needs rather than the full enterprise DMS feature set (ethical walls, records management) those tools carry. Notes and saved items are themselves part of the RAG surface — "what did I note about this case last time" is a valid AI Sohbet question.

### 8.3 Takvim & Görev Yönetimi — Deadline engine

This is the highest-stakes feature in Phase 3: a missed statutory deadline is malpractice, not an inconvenience. Two parts:

- **Auto-populated calendar** from UYAP-synced duruşma tarihleri (§7.3), visible per-matter and firm-wide.
- **Rules-based deadline calculation** for common statutory periods (e.g. temyiz süresi from tebliğ tarihi) with multi-stage reminders (30/7/1 gün, matching the CARET Legal pattern that's now standard in the category) routed to the responsible lawyer.

**This must ship with an explicit, visible caveat and is never positioned as authoritative**: auto-calculated deadlines are a research aid the lawyer confirms, not a system of record they can blame later — same liability posture as §5.1's AI framing, and flagged again as a standing risk in §12. Getting the UX of "helpful reminder" vs. "implied guarantee" right here matters more than any other trust decision in Phase 3.

### 8.4 Dilekçe Otomasyonu — Precedent-grounded drafting

Template library for common petitions (dava dilekçesi, cevap dilekçesi, temyiz dilekçesi, icra takip talebi) with merge fields from the matter's data (parties, dates, esas no). Where this earns the "AI-native" claim instead of being a mail-merge tool: drafting suggestions cite the same retrieved precedent the AI assistant would show for an equivalent research question (§5), the same way Harvey/CoCounsel's Playbooks check drafts against real reference material instead of generating freeform. **This is drafting assistance the lawyer reviews and finalizes, never a submit-ready output** — reinforced in the UI the same way source review is required before "insert into draft" actions (already a §10 commitment).

### 8.5 İçtihat Durumu — Precedent-status indicator

A lightweight, Turkey-market-novel take on Shepard's/KeyCite's "is this still good law" signal, built directly on the citation graph already required for grounded AI answers (§6): every karar shown in search, chat citations, or the library shows how many later decisions cite it and whether any of those citations are from an İçtihadı Birleştirme Kararı (which can override established interpretation) or a higher/different-outcome ruling on the same point. This is explicitly **not** a validity determination the way Shepard's red/yellow flags claim to be — Turkish courts don't have an equivalent formal overruling signal to key off of the way US citators do — so it ships as "N sonraki kararda atıf yapılmış" (informational, "here's what cites this") rather than a red/green trust badge, until/unless a more rigorous signal is validated. Overclaiming here would directly undercut the "trustworthy AI" pillar it's supposed to reinforce.

### 8.6 Hesaplama Araçları — Fee & deadline calculators

Standalone utility tools that need no AI and no case data to be useful on their own (good top-of-funnel/free-tier value): vekalet ücreti hesaplama (Avukatlık Asgari Ücret Tarifesi-based), icra harç hesaplama, yasal faiz hesaplama. Low build cost, genuinely used daily by Turkish lawyers per every practice-software competitor surveyed, and a natural on-ramp from "free calculator visitor" to registered user.

### 8.7 Ekip İşbirliği — Team collaboration (Enterprise)

Shared matters, task assignment across a firm, role-based permissions, and the AI-usage audit trail already committed to in §10 — this is what the Enterprise tier is actually selling beyond "more seats," matching what Clio/Filevine charge firms for at that tier.

### 8.8 Explicitly deferred (scope discipline)

Named here so it's a deliberate decision, not a gap nobody noticed: **billing/trust accounting** (IOLTA-equivalent, invoicing) and **e-signature** are mature, commoditized categories (Clio/LawPay, DocuSign) better integrated via partnership later than rebuilt; a full **client portal** (secure client-facing messaging/document sharing) is real Enterprise value but a separate trust/security surface from everything above and should be scoped on its own once Phase 3's core lands; a **native mobile app** stays out until the responsive web experience proves insufficient.

## 9. Business model (tiered subscription)

| Tier | Audience | Search | AI assistant | UYAP sync & practice tools |
|---|---|---|---|---|
| **Free** | Public / citizens, trial lawyers | Full public karar+mevzuat search | Capped question volume/month, plain-language mode | Fee calculators (§8.6) only |
| **Pro** | Solo lawyers, small firms | Full search + advanced filters | Higher/unmetered-ish cap, professional mode with full citations | UYAP sync, matters, library, deadlines, drafting (§7–8.6) |
| **Enterprise** | Firms, in-house legal, institutions | Full search + saved searches/alerts | Pooled seat-based usage, audit trail of AI queries | Everything in Pro + team collaboration (§8.7), shared libraries, API access, SLA |

Pricing levels TBD against Lexpera/Kazancı institutional pricing and Lawantra's SaaS pricing once available — the strategic anchor is **below institutional pricing, above "free forever"** to reach the solo/small-firm segment incumbents underserve.

## 10. Trust, compliance & liability posture

- **KVKK / privacy by design:** UYAP-synced case data and matter data include client PII and often sensitive personal data (health, criminal history in case files). Encryption at rest and in transit, strict per-tenant data isolation (matters, library, tasks — everything in §8 is owner/firm-scoped the same way UYAP data is), and minimizing what's sent to any third-party LLM API (mask/tokenize PII before model calls where feasible — matching the pattern competitors already use) are baseline requirements, not later hardening.
- **No silent model training on user data.** Firm/lawyer case data, matters, and library contents must not be used to train shared models without explicit opt-in — this is both a KVKK and a competitive-trust issue (client confidentiality).
- **Professional responsibility stays with the lawyer** — product framing, disclaimers, and UX (e.g., requiring source review before "insert into draft" actions, the deadline-engine caveat in §8.3) should reinforce this rather than imply the AI's output or an auto-calculated date is ready to rely on as-is.
- **Audit trail:** for Enterprise especially, log what sources an AI answer was grounded in and when, so usage can be reviewed/defended later.

## 11. Roadmap (phased)

**Phase 0 — Foundation**
Data ingestion pipelines for Yargıtay, Danıştay, AYM, mevzuat.gov.tr; dedup/normalization; citation graph; search index; basic web search UI.

**Phase 1 — MVP: Search + AI Assistant (all three user segments)**
Grounded RAG chat over the public corpus, global + contextual chat, citation-linked streaming answers, tiered signup (Free/Pro/Enterprise) live, plain-language vs. professional response modes.

**Phase 2 — UYAP bridge & personal RAG**
Browser extension (§7), device pairing, read-only case data sync (dosyalar/taraflar/duruşmalar/safahat/evrak), AI assistant extended to query a lawyer's own synced files, per-tenant data isolation hardened.

**Phase 3 — Practice management (§8)**
Matter workspaces, document library, deadline engine, precedent-grounded drafting, precedent-status indicators, fee calculators, team collaboration for Enterprise.

**Phase 4 — Expansion**
Additional jurisdictions beyond Turkey. Because the source-adapter/`Country` abstraction is built in Phase 0 (§6.1), this phase is "write new adapters + localize," not a re-architecture.

## 12. Key risks / open questions

- **Scraping fragility & ToS exposure:** no official APIs for court sites, mevzuat.gov.tr, or UYAP; source sites can change structure or rate-limit, and a UYAP Avukat Portal DOM change breaks the browser extension until updated. Needs monitoring/alerting on ingestion pipelines and a legal review of scraping ToS exposure.
- **Incumbent data moat:** Lexpera/Kazancı's decades of archived decisions and existing customer base is a real head start; competing on coverage alone is likely losing — competing on AI trust + price + UX + practice features (§8) is the chosen path per §4.
- **Hallucination residual risk:** even grounded RAG has a nonzero error rate (17–33% industry-wide). Needs an explicit internal accuracy benchmark (build a Turkish legal RAG eval set) before marketing any "trustworthy AI" claim — don't claim hallucination-free.
- **Deadline-calculation liability (new, §8.3):** an auto-calculated statutory deadline that's wrong is a direct malpractice exposure for the lawyer relying on it, and reputationally worse for us than a bad search result — this needs its own accuracy review (ideally by a Turkish civil-procedure specialist) before shipping, not just careful UI copy.
- **Precedent-status overclaiming (new, §8.5):** Turkish courts don't have a formal US-citator-style overruling signal; shipping this as anything stronger than "here's what cites this" would be a false-authority claim that undercuts the whole trust pillar.
- **UYAP bridge liability:** even though local-credential-only sync is the validated market pattern, it still needs explicit legal review given it interacts with a government judicial system outside any official integration contract.
- **Pricing levels:** not yet set — needs competitive pricing research on Lexpera/Kazancı/Lawantra actual tiers before Phase 1 launch.

## 13. Explicit non-goals (v1–v3)

- Not a general-purpose legal advice chatbot for arbitrary jurisdictions — Turkey only, per source scope above.
- Not writing/filing into UYAP in Phase 2 — read/sync only.
- Not training shared models on private user case data.
- Not positioning the AI assistant, or the deadline engine (§8.3), as a replacement for a lawyer's professional judgment.
- Not building billing/trust accounting or e-signature in-house (§8.8) — partner/integrate later if needed.
- Not building a full client portal or native mobile app until Phase 3's core practice features prove out (§8.8).

## 14. Update (2026-08-03): data ingestion, search quality, and lawyer-validated UX

Source: `docs/feedback.md` (a practicing lawyer's reaction to the live app) + direct product feedback in this session. Status markers below: ✅ built this pass, 🚧 designed here, not yet built. (Built same-day as designed — everything below except §14.2's embedding/Deep Search work, which depends on a model install still completing as of this edit.)

### 14.1 The core problem: search is weak because the index is nearly empty

Every karar/mevzuat search today either hits our own index (57 documents, all incidentally ingested as a side effect of dev testing) or falls back to an on-demand live query against the government sites (§6, `apps/search/retrieval.py`). On-demand live search is real and works, but it only ever sees what one query happened to ask for — there has never been a deliberate bulk-ingestion pass. "Search is weak" is a data problem before it's an algorithm problem: no ranking or embedding model fixes an index that's mostly empty.

**✅ Admin panel + crawler.** A staff-only crawler control surface (Django's built-in admin, extended — not a new bespoke auth system) where a source (Yargıtay/Danıştay/AYM/mevzuat.gov.tr) and crawl parameters can be chosen, a bulk-ingestion job started, and its progress (pages crawled, documents created/updated, errors) watched to completion. Every hit is written through the same `Document` table live search already uses — the crawler is a bulk producer for the same consumer, not a parallel data path. Live-tested against all four real sources; the AYM full-archive and Yargıtay/Danıştay/mevzuat seed-keyword paths each confirmed ingesting real documents end to end.

**Verified today, and it changes the crawler's design:** tested directly against the real endpoints (not assumed) —

- **Yargıtay** (`/aramalist`) and **mevzuat.gov.tr** (`/MevzuatDatatable`) both **reject a blank search term** outright (Yargıtay: `"Lütfen arama kriterlerini giriniz!"`; mevzuat.gov.tr: silently returns `recordsTotal: 0`). Neither site exposes a "list everything" mode — every prior adapter call (live search included) already passed a query for this reason, it just hadn't been tested as a blank/browse call before. **Danıştay shares the same backend framework as Yargıtay (`tr.gov.adalet.core`, per adapters.py's own docstring), so it's assumed to behave the same until tested — flagged here as inferred, not verified, the same honesty standard the AYM adapter's docstring already holds itself to.**
- **AYM** (`/api/core/public/search`) has no such restriction — a blank-criteria paginated call returned `"total": 24948` real decisions. AYM alone can be **fully backfilled**, not just keyword-sampled.

This means the crawler has two real modes, not one:

- **AYM: full-archive backfill.** Paginate `{page, size}` from 0 until exhausted. No query needed. This closes AYM's existing recall gap (§6's adapter docstring: live search was previously limited to a 150-decision client-filtered window) — after a full crawl, AYM search stops being the weakest-recall source and becomes the most complete one.
- **Yargıtay / Danıştay / mevzuat.gov.tr: seed-keyword backfill.** These sites don't support "give me everything," so bulk coverage is built by paging through results for a curated list of seed queries (broad legal topic terms: *tazminat, boşanma, kira sözleşmesi, iş sözleşmesi feshi, miras, vergi ceza, icra takibi,* …), each up to a configurable page depth, deduped against `Document`'s existing `(source, external_id)` uniqueness. This is real, substantial coverage growth — not the full archive, but a large multiple of what on-demand querying alone has produced (57 documents). The admin crawler page lets the seed list and page-depth cap be edited per run, with a sane built-in default list so it's usable without curating one first.

**✅ CrawlJob model** (new `apps/ingestion` app): `source`, `mode` (full/seed-keyword), `seed_keywords`, `max_pages`/`page_size`, `status`, `started_at`/`finished_at`, `queries_processed`, `documents_created`/`updated`, `current_status_note`, `error_log`. Runs as a background thread per job (no Celery/Redis in the stack yet, and adding a task queue is a bigger infra decision than this pass warrants at current data volume) — acceptable for the thousands-of-documents scale a solo/small-firm-first product needs before revisiting. The admin changelist for this model doubles as the crawler page — a form at the top starts a job, the list below shows every job's live progress on refresh.

### 14.2 Search architecture: own-index-first, live as fallback, semantic on top

The existing hybrid (`apps/search/retrieval.py`: own-index search, live search + self-healing ingestion only when own-index is thin) already matches "search our database first, then live search these sources" — no redesign needed there, just what §14.1 fixes: making the database not-thin.

**✅ Text-embedding semantic search**, via `intfloat/multilingual-e5-small` (self-hosted, `apps/search/embeddings.py`) — **not** `DocumentChunk.embedding`, which stays reserved for future chunk-level RAG grounding once a chunking pipeline exists (none does yet). Search results are `Document` rows, so a new `Document.embedding` field was added instead — the right granularity for reranking search results without first having to build chunking. Computed lazily (on a Deep Search hit) and cached back onto the row, not at ingestion time — see the crash story below for why ingestion and embedding are deliberately decoupled.

**Decided:** self-hosted multilingual model via `sentence-transformers`, not a paid embeddings API (Anthropic doesn't serve one; the alternative was OpenAI or similar, with a new account + ongoing per-token cost). No per-call cost, works offline.

**Two real operational constraints surfaced building this, both from this dev machine specifically, not the code:**

1. **Disk:** C: is chronically near-full (93–97%, observed swinging between ~2GB and ~8GB free within minutes). `pip`'s cache and Hugging Face's model-weight cache both default to `C:\Users\...\AppData`; both redirected to `backend/.cache/` on D: (`HF_HOME`, `PIP_CACHE_DIR`, `TMPDIR`/`TEMP`/`TMP` env vars) — gitignored, D:-only, confirmed the ~1GB model download never touched C:.
2. **Memory — a real crash, not a hypothetical:** loading the embedding model inside the actual long-running `runserver` process hit a fatal Rust-level allocation failure in the tokenizer (`memory allocation of 67071272 bytes failed`) and **took the entire server down for every user**, not just the request that triggered it. Traced to this machine's WSL2 VM alone holding ~9GB of 24GB total system RAM. Switching to the smaller e5-small model didn't fix it (the failing allocation is in tokenizer/vocab loading, roughly constant size regardless of model size) — reproduced identically twice. **Fix:** `embeddings.embed_batch_isolated()` runs the actual model calls in a throwaway `ProcessPoolExecutor` subprocess instead of in-process; a crash there raises a catchable `BrokenProcessPool` in the parent instead of aborting it. `deep_search_rerank()` degrades to unranked (Precision-stage-only) results on any embedding failure rather than raising — a failed semantic re-rank is a degraded feature, not a broken request. Verified: Deep Search works end-to-end (real query → real reranked results) and the server now survives regardless of whether the embedding call inside it succeeds.

**✅ Two-step "Deep Search" pipeline — since made the standard search, not an opt-in mode (see §14.5):**

1. **Precision stage:** extract keywords from the natural-language query (`apps.search.text.extract_keywords`), run keyword search against **both** the own-index and all live source adapters concurrently. No early-exit shortcut on a few exact matches — always runs the full OR+live fan-out, since thoroughness is the point. Named "Precision" because it's the deterministic, exact-term-match pass, per how the feature was specified — recall in the strict IR sense is actually what this stage maximizes.
2. **Recall stage:** re-rank that candidate set using embedding similarity against the original full query (not just its extracted keywords) — surfaces relevant results the keyword stage alone would rank low or miss.

Originally shipped as an opt-in `mode=deep` checkbox; per direct follow-up feedback ("Search should first look at our database and in parallel search Danıştay/Yargıtay/AYM — keyword search, then filter with an embedding search") this became the standard pipeline for every query, not a separate mode — see §14.5.

### 14.3 Lawyer feedback (`docs/feedback.md`) — item by item

| # | Feedback (paraphrased) | Disposition |
|---|---|---|
| 1 | Need "en alakalı" (most relevant) vs "en yeni" (newest) sort toggle | ✅ `sort=relevance\|newest` on `DocumentSearchView`; UI toggle in both search views. |
| 2 | Repeated/near-duplicate decisions (seri davalar — batch/serial lawsuits with near-identical text) clutter results | ✅ `Document.content_hash` now populated at every ingestion point (digit-normalized text hash); `dedup_by_content_hash` collapses matches to one representative tagged with a "+N benzer karar" badge, not silently dropped. **Honest limit:** this catches exact/near-verbatim duplicates only — true "seri davalar" that vary by party name/case number need semantic similarity, which is the embedding work in §14.2, not this hash. |
| 3–4 | Filtering needs to reflect the real court structure — which Yargıtay/Danıştay daire, date range, esas/karar no | ✅, and better than originally planned: rather than a hand-maintained static daire list (risk of being wrong/stale — actively misleading, worse than no filter), `ChamberListView` derives the dropdown from **real chamber names already in the database**, sourced verbatim from government data as it's crawled. Self-updating, needs no judicial-structure knowledge baked into the app, thin until the crawler has run for a given source. |
| 5 | Need to jump directly to a specific karar by esas/karar no (e.g. following a citation seen in an article) | ✅ `esas_no`/`karar_no` exact-match (`iexact`) params, distinct from the fuzzy `icontains` term matching the ranked search uses — a direct "go to this decision" lookup. |
| 6 | Karar Arama and Mevzuat Arama should be separate left-nav items, not one search with a mevzuat filter mixed in | ✅ Split into `SearchView.vue` (karar-only, doc_type locked to `decision`) and new `MevzuatSearchView.vue` (doc_type locked to `legislation`, own norm-hierarchy filter), separate nav entries/routes. |
| 7–8 | Mevzuat has a real norm hierarchy (Kanun → KHK → Tüzük → Yönetmelik → Tebliğ, …) and is a better fit for confident AI answers than içtihat, because it's a slower-changing, more stable source (Resmi Gazete + mevzuat.gov.tr) | ✅ §14.4 below. |

### 14.4 Mevzuat gets first-class treatment, not just a doc_type filter

✅ Directly per feedback items 6–8: mevzuat search is its own nav entry (§14.3 #6), and `Document.norm_type` is now persisted, filterable, and shown as a badge per result. Better than the originally-planned numeric-code mapping: live-testing `MevzuatDatatable` found the API already returns a ready-made human-readable label itself — `mevzuatTurEnumString` (confirmed real values: `"Kanunlar"`, `"Kurum ve Kuruluş Yönetmelikleri"`) — so `norm_type` is captured verbatim from the source rather than mapped through a hand-maintained, necessarily-incomplete numeric-code table. No guessed mapping exists to be wrong.

The lawyer's underlying point — mevzuat is the better-grounded place for the AI assistant to sound confident, because the source changes slowly and is centrally published (Resmi Gazete), unlike içtihat which is voluminous and constantly added to — is a real product-framing decision worth carrying into §5's AI design principles: **the assistant's confidence framing can differentiate mevzuat answers (stable, citable as near-fact) from içtihat answers (current-as-of-last-sync, more likely a partial/representative sample than the full body of relevant case law)**, rather than presenting both with identical certainty language.

### 14.5 One search pipeline everywhere, with real progress instead of a fake timer

✅ Two follow-up requests after §14.2 shipped as an opt-in "Deep Search" checkbox: (1) make AI Sohbet's grounding retrieval use the same 3-step pipeline as search — it had its own separate early-exit shortcut and no embedding step at all, so chat could ground an answer in whatever 3 own-index documents happened to match, without ever checking live sources; (2) make the 3-step pipeline (own-index + live keyword search, then embedding rerank) the **standard** search behavior everywhere, not a separate mode a user has to opt into.

**Unification:** `apps/search/retrieval.py` now has one canonical pipeline, exposed two ways —
- `search_pipeline(qs, q, ...)`: the full-featured version (chamber/date/esas-karar-no filters via a pre-filtered queryset) used by karar and mevzuat search.
- `retrieve_with_progress(query, ...)`: the simpler version (no filters — a chat question doesn't have a chamber dropdown) used by AI Sohbet's grounding.

Both are generators yielding `('progress', stage)` for `stage` in `{'db', 'live', 'rerank'}` as each step starts, then `('result', ...)`. `DocumentSearchView` (plain JSON, paginated) and `apps.rag.services.retrieve()` just drain the generator and keep the final result, unaffected — but the generator shape means genuine step-by-step progress is available to any caller that wants it, not just a hardcoded two-state "loading then done."

**Real progress, not simulated:** rather than fake a client-side timer through 3 steps (dishonest — the whole session's standard has been not claiming things aren't true), two new SSE endpoints stream the actual backend stage transitions as they happen: `GET /api/v1/documents/search-stream/` (karar + mevzuat, same filters/pipeline as the plain endpoint, capped at 20 results with no pagination — streaming and DRF pagination don't compose cleanly, and a lawyer rarely needs page 3 of a search result) and the existing chat SSE endpoint's `retrieving` event, now carrying a `stage` field instead of being one opaque state. A new shared `SearchProgressSteps.vue` component renders these three stages (plain-language labels — "Veritabanımızda aranıyor," "Yargıtay/Danıştay/AYM/mevzuat.gov.tr'de canlı aranıyor," "Sonuçlar alaka düzeyine göre sıralanıyor" — no "embedding" jargon in front of a lawyer, direct feedback) in all three surfaces: Karar Arama, Mevzuat Arama, and AI Sohbet's retrieval-loading state.

**Verified end to end:** the exact query that surfaced the original "doesn't even do live search" complaint (`kira sözleşmesinin güncellenmesi`, typed both with and without proper Turkish characters) now returns the same, larger result set either way, with all three progress stages firing in order before results arrive, confirmed via direct SSE inspection on both the search-stream and chat endpoints.
