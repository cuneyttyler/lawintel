# Hukuk Asistanı — dev setup

First working slice of the app described in [product.md](product.md) / [technical.md](technical.md):
login, a left-nav shell, unified karar+mevzuat search, and an AI chat that only answers from
retrieved sources and shows its citations.

## What's real vs. seeded here

- **Real and working:** Django + DRF backend, JWT auth, the `Country`/`Source` adapter data model,
  the search endpoint, the RAG chat endpoint (retrieval → Claude → citation-grounded answer, or an
  honest "no source found" instead of guessing), and the full Vue frontend wired to all of it.
- **Seeded, not scraped:** the 10 sample documents (6 clearly-labeled `[DEMO]` decisions + 4 genuine
  Turkish statute excerpts) come from `seed_sample_data`, not from Yargıtay/Danıştay/AYM/mevzuat.gov.tr.
  Real ingestion adapters are a separate follow-on task — see `apps/search/adapters.py` in the
  backend and technical.md §6/§13.
- **Retrieval is keyword-overlap, not BM25/vector search.** Good enough to prove the architecture;
  swap for Postgres FTS + pgvector per technical.md §13 before this handles a real corpus.
- **Live-portal search leg (technical.md §7)** is an empty adapter registry right now — search and
  chat only query our own seeded index. That's the second half of "hybrid retrieval" to build next.

## Prerequisites

- Python 3.12+ (use the `py` launcher on Windows if `python` resolves to the Store stub)
- Node 20.19+ or 22.12+ and npm
- An Anthropic API key if you want the AI chat to actually generate answers (without one, it still
  returns the retrieved sources — see `backend/.env.example`)
- `make` (Windows: `choco install make`)

## Quickest path: the Makefile

```
make install    # backend venv + pip install, npm install
make migrate
make seed
make dev        # backend on :5001, frontend on :5181, both backgrounded
make status     # confirm both are up
make stop       # stop both
```

To expose the running app to the public internet (via [localtunnel](https://github.com/localtunnel/localtunnel),
no account needed):

```
make tunnel        # https://lawintel.loca.lt (frontend), https://lawintel-api.loca.lt (backend)
make stop-tunnel
```

First-time visitors to a `.loca.lt` URL see a one-time localtunnel "click to continue" warning page —
that's localtunnel's anti-abuse interstitial, not an error in this app. If the `lawintel`/`lawintel-api`
subdomains are still held by a just-stopped previous session, localtunnel silently falls back to a
random subdomain instead — `make tunnel`'s output prints whichever URL it actually got, so check that
if the fixed link doesn't respond. `make help` lists every target.

The sections below are the manual/step-by-step equivalent of `make install` + `make dev`, useful if
you want to run one side at a time or don't have `make`.

## Backend

```
cd backend
python -m venv venv
./venv/Scripts/pip install -r requirements.txt   # venv/bin/pip on macOS/Linux
copy .env.example .env                            # cp on macOS/Linux — then set ANTHROPIC_API_KEY
./venv/Scripts/python manage.py migrate
./venv/Scripts/python manage.py seed_sample_data
./venv/Scripts/python manage.py createsuperuser   # optional, for /admin/
./venv/Scripts/python manage.py runserver 5001
```

API base: `http://127.0.0.1:5001/api/v1/` · Admin: `http://127.0.0.1:5001/admin/`

## Frontend

```
cd frontend
npm install
npm run dev
```

Serves at `http://localhost:5181/` (port is fixed in `package.json`'s `dev` script and must match
`CORS_ALLOWED_ORIGINS` in the backend `.env`). `.env.development` already points it at the backend
on port 5001.

## Try it

1. Open `http://localhost:5181/`, register an account.
2. **Karar Arama:** search `kira` or `adil yargılanma` — results span both decisions and the
   mevzuat articles they cite.
3. **AI Sohbet:** ask e.g. *"Kiracı kira bedelini ödemezse ne olur?"* — the answer (once
   `ANTHROPIC_API_KEY` is set) cites the specific retrieved sources, expandable inline via the
   citation chips; without a key it still surfaces the sources it would have grounded on.
4. Open a decision from search results → **"Bu belge hakkında soru sor"** starts a chat scoped to
   just that document.
5. **Ayarlar** → switch between plain-language and professional/citation-dense response mode
   (product.md §3's "mode, not separate products" principle).

## Repo layout

```
backend/   Django + DRF — apps/{accounts,jurisdictions,documents,search,rag,api}
frontend/  Vue 3 + TS + Vite + Pinia + Tailwind
product.md, technical.md   the design docs this build follows
```
