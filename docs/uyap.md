# Testing the UYAP integration

Two separate things can be tested independently. Do them in this order.

## 1. App-side (matter workspace, deadlines, matter-scoped chat) — no UYAP account needed

This exercises everything downstream of a sync: storage, the matter workspace, the
deadline calendar, and matter-scoped RAG chat. It does not touch the extension or
real UYAP at all.

```
cd backend
./venv/Scripts/python.exe manage.py seed_demo_uyap_data --email <user-email>
```

Pushes one demo dosya (clearly labeled `[DEMO]`) through the same functions a real sync
calls: two parties, a hearing 21 days out, three lines of procedural history and two
documents. Log in as that user and check:

- **Dosyalarım** — the demo matter appears
- **Görevler** — the hearing is listed as a task with the `UYAP` badge
- Open the matter — parties, hearing, safahat and the two documents are there, and
  matter-scoped chat can answer questions grounded in the documents

The browser tests (`make e2e`, `frontend/e2e/uyap.spec.ts`) cover the same ground and more:
pairing a device, a rescheduled hearing moving its task, new-document and sync-problem
notifications, merging matters, and revoking the device.

If this works, the whole pipeline from `CaseDocumentSync` → matter workspace →
deadlines → chat is proven. Anything that breaks after this point is specific to
the extension ↔ real-UYAP leg, not the app.

## 2. Extension ↔ real UYAP Avukat Portal — needs a real UYAP account, and is not fully verified yet

### Status

`extension/content/uyap-api.js` was built by reading UYAP's own production JS
bundle (2026-07), not by guessing DOM selectors. Confirmed from that reading:

- **Auth**: the SPA stores its session as three `localStorage` keys —
  `AdaletAuth`, `AdaletAuthAccess`, `AdaletApplicationName` — sent as
  identically-named request headers on every API call.
- **Gateway**: `https://arasta.adalet.gov.tr/kapi/{service-name}/{path}`
  (production). Test/dev/egt environments use
  `https://cloudgateway{env}.adalet.gov.tr/api/{service-name}/{path}`.
- **Request shape**: `POST`, JSON, body wrapped as `{"data": {...params}}`.
- **Endpoints seen in the bundle**:
  - `evrak-service/dosya/getDosyaListByKriter` — case-file list
  - `evrak-service/dosya/getDosyaById` — case-file detail
  - `tarafvekil-service/getDosyaTarafListesiBase` — parties
  - `safahat-service/getPersonelSafahatListForMainMenu` — procedural history
  - An older `.ajx`-suffixed endpoint family also exists (`AVUKAT_`-prefixed,
    e.g. `avukatBirimDurusmalariSorgula_brd.ajx` for hearings), confirmed to
    exist but its base URL/auth wiring lives in a shared component chunk that
    wasn't reached. Documented here as the fallback if the gateway path above
    doesn't pan out.

**Not confirmed**: the exact `kriter` (search criteria) fields
`getDosyaListByKriter` expects, and the exact field names on the rows it
returns. `content/uyap-api.js` currently sends an empty criteria object and
guesses field names (`dosyaNo`/`esasNo`/`birimAdi`/…). This is the one real
gap, and it can only be closed against a live logged-in session.

### Preferred way to close the gap: capture real traffic first, don't debug guesses blind

Rather than loading the extension cold and debugging whatever error it throws,
get ground truth directly from UYAP's own SPA — the same technique that made
the Yargıtay/Danıştay/mevzuat.gov.tr adapters (`backend/apps/search/adapters.py`)
tractable without inside access: read what the real client actually sends.

Ask whoever has a real UYAP Avukat Portal login to:

1. Log into `avukat.uyap.gov.tr` normally (no extension needed for this step).
2. Open DevTools (**F12**) → **Network** tab → check **"Preserve log"** → filter
   to **Fetch/XHR**.
3. Navigate to their case-file list (dosyalarım) as usual.
4. Find the request to `getDosyaListByKriter` (filter box: `getDosyaListByKriter`
   or `evrak-service`).
5. Capture:
   - **Headers** tab — confirms the three `Adalet*` request headers
   - **Payload/Request** tab — the exact `kriter` object the real SPA sends
   - **Response** tab — the exact JSON field names per row
6. Send those three pieces back for `content/uyap-api.js`'s request body and
   `mapDosyaRow()` field mapping to be corrected against real data.

**Before sharing the capture**: redact actual `AdaletAuth`/`AdaletAuthAccess`
token *values* (session-scoped, low risk, but no reason to share them), and if
the case is sensitive, blank out party names/case numbers in the payload and
response — only the field *structure* is needed, not real content. This is
live client case data; treat it with the same confidentiality as any other
privileged material.

Once the case-file list is confirmed working, repeat the same capture-and-fix
loop for parties (`tarafvekil-service`), procedural history (`safahat-service`),
hearings and documents. `content/uyap-api.js` only makes the dosya-list call; the
others are deliberately not written until there is a capture to write them from.
Our side is ready for them. For each dosya, send to `background.js`:

| Message | Payload | Backend endpoint |
|---|---|---|
| `SYNC_PARTIES` | `caseFileId`, `parties: [{rol, ad}]` | `/uyap/sync/case-files/<id>/parties/` |
| `SYNC_HEARINGS` | `caseFileId`, `hearings: [{uyap_hearing_id, hearing_date, note}]` | `…/hearings/` |
| `SYNC_EVENTS` | `caseFileId`, `events: [{event_date, description}]` | `…/events/` |
| `SYNC_DOCUMENTS` | `caseFileId`, `documents: [{uyap_evrak_id, title, full_text or udf_base64}]` | `…/documents/` |

`caseFileId` comes from the `SYNC_CASE_FILES` response, whose `case_files` maps each
dosya number to our id. Dates are ISO 8601. Send `uyap_hearing_id` if UYAP has one:
it is what lets a rescheduled hearing move its task instead of replacing it. A
document can be sent as plain text or as the UDF file itself, base64-encoded; the
UDF reader was written from the format's description and should be checked against
a real file as part of this work.

### Once the field mapping is fixed: testing the actual extension

1. Load unpacked: `chrome://extensions` → enable **Developer mode** → **Load
   unpacked** → select the `extension/` folder. (Re-load after any manifest or
   script change — Chrome doesn't hot-reload unpacked extensions.)
2. In the app, generate a device token: **Ayarlar → UYAP Bağlantısı**. Shown
   once — copy it immediately.
3. Click the extension icon → paste in the **device token** from step 2. If the
   backend is not at `http://127.0.0.1:5001`, open **Gelişmiş** and set the API
   address to the current backend URL + `/api/v1` (see the note on tunnel URLs below).
4. Go to `avukat.uyap.gov.tr`, log in, then click the extension icon and press
   **Şimdi senkronize et**. The popup shows what happened. For the detail, open the
   DevTools console and look for `[Hukuk Asistanı]` lines: any error logs the full
   real response body, which is the same signal the network-capture step above
   collects by hand. A failure is also reported to the app, where it appears under
   **Ayarlar → UYAP Bağlantısı** and as a notification.
5. If dosya sync succeeds, `background.js` pushes it to
   `POST /api/v1/uyap/sync/case-files/` — check **Dosyalarım** in the app to
   confirm it landed.

### `host_permissions` and CORS — a gotcha already hit once

`background.js` calls the backend directly from the extension's service
worker. `manifest.json`'s `host_permissions` must list the backend's origin
(`http://127.0.0.1:5001/*`, `http://localhost:5001/*`,
`https://*.trycloudflare.com/*`, `https://*.loca.lt/*` are all listed already)
— granting `host_permissions` for an origin makes the extension's background
fetches to it **exempt from normal browser CORS**, so this works regardless of
the backend's own CORS config. This was a real bug once: the manifest
originally only listed the two UYAP government domains, so extension → backend
sync calls would have been silently blocked by CORS. If a fresh backend origin
is ever used that isn't covered by an existing wildcard, add it here.

### Tunnel URLs change on restart

If the backend is exposed via `make tunnel-cf` (Cloudflare quick tunnel, no
fixed domain), the URL is random and changes every restart. Whoever is testing
the extension needs the **current** backend URL re-pasted into the extension
popup any time the tunnel restarts — check `backend.cftunnel-url.log` for the
live URL. This is a known limitation of the no-account quick-tunnel path; a
fixed domain would need a real Cloudflare account + a domain (not set up yet,
see conversation/decision context — skipped for now in favor of the free
random-URL path).
