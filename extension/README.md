# Hukuk Asistanı — UYAP Köprüsü (browser extension)

Status: **built against real, verified UYAP backend behavior — not DOM guessing — but one request-body detail still needs a live logged-in session to pin down.**

Earlier versions of this extension scraped table DOM with guessed CSS selectors. That approach was replaced after reading `avukat.uyap.gov.tr`'s own production JS bundle directly (2026-07): the portal is a React SPA that talks to a real JSON API, and a content script has the same access to that API — and to the page's own session tokens — that the portal's own code does. That's a fundamentally more robust integration than scraping rendered tables that can change on any UI refresh.

## What's confirmed (read straight out of UYAP's own shipped code)

- **Auth mechanism**: the SPA stores its session as three `localStorage` keys — `AdaletAuth`, `AdaletAuthAccess`, `AdaletApplicationName` — and sends them as identically-named request headers on every API call.
- **Gateway base URL**: `https://arasta.adalet.gov.tr/kapi/{service-name}/{path}` (production). Test/dev/egt environments use `https://cloudgateway{env}.adalet.gov.tr/api/{service-name}/{path}` instead.
- **Request shape**: `POST`, JSON, body wrapped as `{"data": {...params}}`.
- **Real endpoint paths** seen directly in the bundle:
  - `evrak-service/dosya/getDosyaListByKriter` — case-file list
  - `evrak-service/dosya/getDosyaById` — case-file detail
  - `tarafvekil-service/getDosyaTarafListesiBase` — parties
  - `safahat-service/getPersonelSafahatListForMainMenu` — procedural history
  - A second, older `.ajx`-suffixed endpoint family also exists, with names explicitly prefixed `AVUKAT_` (e.g. `avukatBirimDurusmalariSorgula_brd.ajx` for hearings, `dosyaAyrintiBilgileri_brd.ajx` for case detail) — confirmed to exist and lawyer-specific, but its base URL/auth wiring lives in a separately-loaded shared component chunk this analysis didn't reach. `content/uyap-api.js` uses the confirmed gateway path above; the `.ajx` family is documented here as the fallback to investigate if the gateway path doesn't pan out.

## What's NOT confirmed — the one real gap

The exact "kriter" (search criteria) fields `getDosyaListByKriter` expects in its request body, and the exact field names on the rows it returns. `content/uyap-api.js` currently sends an empty criteria object and defensively maps a handful of plausible field-name guesses (`dosyaNo`/`esasNo`/`birimAdi`/…) — this is the one place that still needs a real logged-in session to verify. The script is deliberately written to fail loudly: on any error it `console.error`s the full response body, and UYAP's backend (same framework family as karararama.yargitay.gov.tr, confirmed separately) tends to return descriptive Turkish validation messages — the same technique that made reverse-engineering the Yargıtay/Danıştay/mevzuat.gov.tr adapters (`backend/apps/search/adapters.py`) tractable without any inside access, just by reading error responses.

## To finish this

1. Load unpacked (`chrome://extensions` → Developer mode → "Load unpacked" → this folder) while logged into a real UYAP Avukat Portal account.
2. Open the browser console on `avukat.uyap.gov.tr` and watch for `[Hukuk Asistanı]` log lines.
3. If `getDosyaListByKriter` errors or returns an empty/malformed list, the console error will show the real response — use it to correct the criteria body and the `mapDosyaRow()` field mapping in `content/uyap-api.js`.
4. Once dosya sync works, extend the same `callGateway()` helper to parties, hearings, procedural history and documents. Only the dosya list is wired up; the backend endpoints and the `background.js` handlers for the rest already exist. `docs/uyap.md` lists the message each one expects.

## What the popup does

- Paste the device token and save. The API address is under "Gelişmiş" and only needs setting when the backend is not the built-in one.
- "Şimdi senkronize et" runs a sync in the open UYAP tab and shows the result. The last attempt's time and outcome stay visible beneath.
- When the content script cannot read UYAP, the reason is shown here, logged to the console with the full response, and reported to the app (Ayarlar → UYAP Bağlantısı, plus a notification). Not being logged in to UYAP is not reported as a failure.

## Building for release

```
node extension/build.mjs https://<api host>/api/v1
```

Writes `extension/dist/` with that address built in and host permissions for UYAP and that host only. The source tree keeps the development hosts (localhost and the tunnel domains). Zip the contents of `dist/` to upload it.

## Pairing flow (unchanged, already solid)

Generate a device token in-app (Ayarlar → UYAP Bağlantısı), paste it into the extension popup (`options.html`) — stored in `chrome.storage.local`, sent as `Authorization: Bearer <token>` on every sync call to our backend. Completely separate from the UYAP session tokens above; independently revocable. Sync API calls (`background.js` → `apps/uyap/views.py`) are real and were verified working via curl, including that a revoked device token is correctly rejected.

## Local dev

`background.js`'s `DEFAULT_API_BASE` points at `http://127.0.0.1:5001/api/v1` — override it from the popup's "API Adresi" field, or update the constant before packaging for anything other than local development.
