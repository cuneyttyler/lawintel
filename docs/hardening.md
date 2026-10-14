# Hardening: security review, dependency audit and load test

What was checked before launch, what was found, and what is still open. Done on 2026-10-13 against the code as of development-plan-v2.md Phase 8.

**This is a review by the people who wrote the code, on a developer machine.** It is not a penetration test and not an independent audit, and the load figures come from a laptop-class machine with slow container networking, a 155-document index and a stand-in for the AI model. They show how the system fails and roughly where; they are not capacity numbers for production.

## 1. Security review

### Found and fixed

| Finding | Risk | Fix |
|---|---|---|
| A UDF file sent through UYAP sync was decompressed without a size check. | A few kilobytes of zip can expand to gigabytes in memory; any paired device could send one. | The declared size of `content.xml` is checked before anything is decompressed (60 MB limit). Uploads already had this check. |
| UDF XML was parsed whatever it declared. | Entity declarations are the route to unbounded expansion and to reading other files. Python's parser resists both, but nothing in a UDF needs them. | A document with a `DOCTYPE` or `ENTITY` declaration is refused unparsed. |
| The Django admin sign-in form had no attempt limit. | The API's rate limits do not cover it, so staff passwords could be guessed without limit. | Ten attempts per address per five minutes, then 429 ([middleware.py](../backend/apps/api/middleware.py)). |
| Sessions survived a password change. | A stolen token stayed valid for up to 14 days after the owner changed the password. | Fixed in Phase 7: tokens carry a hash of the password and die with it. |
| The profile endpoint accepted a new e-mail address. | An account could take an address it does not own. | Fixed in Phase 7: the address is read-only. |
| No Content-Security-Policy. | Tokens are in `localStorage`, so an injected script could read them. | The production proxy sends a policy allowing only the site's own scripts and its own API ([Caddyfile](../frontend/Caddyfile)). **Not yet exercised in a browser against a deployed site.** |
| 28 known vulnerabilities in pinned Python packages and 5 high-severity ones in frontend packages. | Among them the JWT library that authenticates every request. | Django 6.0.8, djangorestframework 3.17.2, PyJWT 2.15.0, sqlparse 0.6.0; `npm audit fix`. Both audits now report none, and a daily job re-runs them. |

### Checked, no change needed

- **Data isolation.** Every per-user model is filtered to its owner, and writes that refer to another user's object are refused (`tests/test_isolation.py`, `OwnedRelationsMixin`).
- **Search input.** Search terms reach PostgreSQL as parameters, and the one hand-built full-text expression contains only word characters, inside quotes. Quotes, operators, other scripts and 300-word queries all return normally (a test covers these).
- **Uploads.** Stored under a generated name in a per-owner directory, never under the name supplied; accepted by extension and then by whether the matching reader can open them; never served back, only their extracted text. Word files are parsed with entity resolution off.
- **Rendering.** The frontend never inserts HTML: model output goes through a Markdown reader that produces components, not markup, and there is no `v-html` anywhere.
- **API keys at rest.** AI provider keys are encrypted with a key derived from `DJANGO_SECRET_KEY` and shown masked. The consequence is in deployment.md: whoever holds the secret key and the database holds the provider keys.
- **Device tokens.** 256 bits of randomness, stored only as a SHA-256 hash, shown once, revocable; sync endpoints accept nothing else.
- **Staff endpoints** (crawler, coverage, AI configuration) require a staff account; ordinary accounts get 403 (`tests/test_admin_api.py`).
- **Password reset** does not reveal whether an address has an account, and its link works once.
- **Extension permissions.** The release build (`extension/build.mjs`) keeps only UYAP and the production API host; the development hosts in the manifest are stripped.

### Open

- **No independent review.** Before launch, someone who did not write this should attack it, the upload and UYAP sync paths first.
- **Tokens in `localStorage`.** Any script running on the page can read them. The content policy narrows that; moving the refresh token to an `HttpOnly` cookie would remove it, at the cost of CSRF handling. Not done.
- **No two-factor sign-in**, for users or for staff. Staff accounts reach the crawler controls and the AI provider key.
- **The Django admin is on the public address.** Rate-limited now, but restricting `/django-admin/` to known addresses at the proxy would be better.
- **Prompt injection through documents.** An uploaded or crawled document can contain instructions aimed at the model. The model has no tools and its output is shown as text, so the damage is a misleading answer; the citation check would flag invented references but not a persuasive false summary.
- **Uploaded files are not virus-scanned.** They are parsed, not executed or served, but they are stored.
- **No audit log** of staff actions or of access to case data.
- **Registration reveals whether an address is registered** (the usual trade-off; the reset form does not).

## 2. Load test

`backend/scripts/load_test.py` runs simulated users against a live server: each registers, then searches (four turns in five) or asks a chat question (one in five), pausing a second on average between turns.

Setup for the figures below: **one** server process (uvicorn, as in production, which runs four), the 155-document sample index, the semantic leg off, the stand-in model (so chat times are our code, not a provider), PostgreSQL in a container reached through Windows port forwarding (opening a connection costs about 40 ms here, and every request opens one).

| Simultaneous users | Search median | Search p95 | Chat, first words (median) | Requests/s | Failed |
|---|---|---|---|---|---|
| 30 | 156 ms | 1,078 ms | 781 ms | 20 | 0 of 595 |
| 60 | 688 ms | 1,750 ms | 1,218 ms | 28 | 0 of 837 |
| 100 | 1,406 ms | 2,656 ms | 2,172 ms | 34 | 0 of 1,018 |

What this says:

- One process serves about 20 to 30 requests a second on this machine and then queues. Past roughly 30 simultaneous active users per process, search stops meeting the one-second target. Nothing failed up to 100; it got slow.
- It says nothing reliable about four processes, a real index, the semantic leg, or a real model. Those have to be measured on the production machine with the real corpus, before the beta.

### Two failures the test found, both fixed

1. **PostgreSQL ran out of connections at 30 users.** Connections were kept open for reuse (`conn_max_age=60`), but under ASGI each request runs on its own thread and a kept connection belongs to its thread, so they accumulated: 70 open for 30 users, then refusals. Connections are now closed at the end of each request; after each run above, none were left open.
2. **A connection pool made it worse.** Django's built-in pool was tried as the fix. When a request failed with an unhandled error, Django produced the error report on a different thread; the report touched the database there, and that pooled connection was never returned. A burst of errors emptied the pool permanently: every later request waited 15 seconds and failed, until the process was restarted. The pool was removed. If connection set-up becomes the bottleneck, the answer is PgBouncer in front of PostgreSQL, not a pool inside the process.

Also changed: a request that cannot get a database connection is now answered 503 with a "busy, try again" message and `Retry-After`, where it used to be an unexplained 500.

### Not measured

- Sign-in cost: one password check takes about 1.4 seconds of CPU on this machine (Django's deliberate slowness). Sixty simultaneous sign-ups took 35 seconds to clear on one process. The sign-in rate limit bounds abuse of this; a launch-day rush of registrations would still queue.
- Crawling and embedding running at the same time as user traffic.
- Memory over hours, and behaviour over a day.

## 3. Daily checks

`.github/workflows/daily.yml` runs every morning:

- **Live source checks**: asks each government site one real question through its adapter and checks the shape of the answer (`pytest -m live`). A failure means a site changed or is refusing us. **Unverified from GitHub's network**: the workflow has not run yet, and those sites may treat requests from outside Turkey differently. If it fails for that reason, run it from the production host instead.
- **Dependency audit**: `pip-audit` and `npm audit`.

## 4. Still to do in this phase

These need people, not code:

- **A full manual pass through [features.md](features.md)**, every item marked pass or fail. The browser tests cover 46 journeys; they do not replace a person using each screen.
- **A closed beta with 10 to 20 lawyers**, and fixing what they report.
- **The load test repeated on the production machine**, with the real index.
