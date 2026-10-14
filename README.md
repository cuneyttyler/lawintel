# Hukuk Asistanı

A legal research and practice platform for Turkish lawyers: case-law and legislation search across Yargıtay, Danıştay, the Anayasa Mahkemesi and mevzuat.gov.tr, an AI assistant that answers only from retrieved sources and shows its citations, matter workspaces, deadlines, calculators, and a browser extension that syncs a lawyer's UYAP case files.

## Documentation

| Document | What it covers |
|---|---|
| [docs/features.md](docs/features.md) | Every feature the app has today, screen by screen |
| [docs/product-v2.md](docs/product-v2.md) | What the public launch release must contain |
| [docs/development-plan-v2.md](docs/development-plan-v2.md) | The build plan for v2, phase by phase |
| [docs/competitive-platforms.md](docs/competitive-platforms.md) | Survey of competing Turkish legal products |
| [docs/product.md](docs/product.md), [docs/technical.md](docs/technical.md) | Original vision and architecture |
| [docs/uyap.md](docs/uyap.md), [extension/README.md](extension/README.md) | Testing and finishing the UYAP extension |
| [docs/deployment.md](docs/deployment.md) | Running it as a public service: containers, backups, monitoring |
| [docs/hardening.md](docs/hardening.md) | Security review, dependency audit and load test: findings and what is open |

## Prerequisites

- Python 3.12 (on Windows, the `py` launcher)
- Node 20.19+ or 22.12+
- Docker or Podman, for PostgreSQL, Redis and object storage
- `make` (Windows: `choco install make`); recipes run through Git Bash

## Setup

```
make install      # backend virtualenv + dependencies, frontend npm install
make services     # start PostgreSQL, Redis and object storage containers
cp backend/.env.example backend/.env    # then set DJANGO_SECRET_KEY
make migrate
make seed         # sample decisions, legislation, deadline rules, templates
make superuser    # optional: a staff account for the admin panel
```

The containers publish PostgreSQL on port 5433 and Redis on 6380, so they do not collide with anything already installed on the usual ports.

## Running

```
make dev          # backend on :5001, frontend on :5181 and a worker, in the background
make status       # confirm the two servers are listening
make stop
```

Crawls started from Admin Paneli → Crawler run on the worker. `make dev` does not start the scheduler; run `make beat` for the nightly crawls, the embedding backlog and the 08:00 deadline reminders, or `make embed` to work through the embedding backlog once.

E-mails (verification, password reset, reminders) are printed to the console of the process that sends them unless `EMAIL_BACKEND` and the `EMAIL_*` variables in `backend/.env` point at a real mail server. Uploaded documents are stored under `backend/media/`, which is not in git.

Open `http://localhost:5181/` and register. The API is at `http://127.0.0.1:5001/api/v1/` and the Django admin at `http://127.0.0.1:5001/django-admin/`.

Background jobs and the production server, each in the foreground:

```
make worker        # Celery worker (already started by `make dev`)
make beat          # Celery scheduler: nightly crawls, embedding backlog every 2 minutes, deadline reminders
make worker-check  # sends a test task and prints "pong" when a worker answers
make serve         # backend under uvicorn (ASGI), as it runs in production
```

To use AI Sohbet, sign in as a staff user and add a provider and API key under Admin Paneli → LLM Ayarları. Without one the chat still lists the sources it found.

## Tests and checks

```
make test         # backend tests, against PostgreSQL
make lint         # ruff on the backend, vue-tsc on the frontend
make e2e          # browser tests; first run `make e2e-install` once
make test-live    # checks the government sites still answer as expected
make benchmark    # question benchmark on the sample set, retrieval only (no model calls)
```

A load test against a running server: `python backend/scripts/load_test.py --base http://127.0.0.1:5001/api/v1 --users 20` (the script's header explains the options).

The backend tests never reach a government site or load the embedding model. The browser tests start their own backend and frontend on ports 5011 and 5191 against a separate `lawintel_e2e` database that is rebuilt on every run, so they do not touch development data.

`make test` keeps the test database between runs. After adding a migration, run `make test ARGS=--create-db` once. CI (`.github/workflows/ci.yml`) runs lint, a missing-migration check, the tests and the frontend build on every push and pull request.

## Sharing a running instance

`make tunnel` (localtunnel, fixed subdomain) or `make tunnel-cf` (Cloudflare quick tunnel, random URL) expose both servers publicly. `make help` lists every target, and the comments in the [Makefile](Makefile) explain the trade-offs.

## Layout

```
backend/     Django + DRF
  apps/      accounts, jurisdictions, documents, search, rag (chat),
             ingestion (crawler), practice, uyap, api
  config/    settings (base / development / test / production), Celery, URLs
  tests/     pytest suite and shared factories
frontend/    Vue 3 + TypeScript + Vite + Pinia + Tailwind
extension/   UYAP bridge browser extension (Manifest V3); build.mjs makes the release build
deploy/      production compose file, backup and restore scripts
docs/        product, planning and reference documents
scripts/     tunnel helpers
```
