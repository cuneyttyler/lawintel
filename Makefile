# Hukuk Asistanı — dev + tunnel commands.
# Windows/Git-Bash oriented (matches how this repo has been run so far):
# `make` runs each recipe line through Git Bash's sh.exe, so netstat/taskkill/
# npx all behave the same way they do when run by hand in this repo.

BACKEND_PORT         := 5001
FRONTEND_PORT        := 5181
TUNNEL_SUBDOMAIN      := lawintel-app
TUNNEL_API_SUBDOMAIN  := lawintel-app-api
TUNNEL_PID_DIR        := .tunnel-pids

VENV_PY  := backend/venv/Scripts/python.exe
VENV_PIP := backend/venv/Scripts/pip.exe

# Backing services (PostgreSQL, Redis, object storage) run in containers —
# see docker-compose.yml. Uses Docker if it's installed, Podman otherwise.
COMPOSE := $(shell command -v docker >/dev/null 2>&1 && echo "docker compose" || echo "podman compose")

.PHONY: help install install-backend install-frontend venv \
        services stop-services migrate seed superuser \
        dev dev-backend dev-frontend serve worker beat worker-check embed stop status \
        test test-live e2e e2e-install lint benchmark \
        tunnel stop-tunnel tunnel-cf stop-tunnel-cf

help:
	@echo "Setup:"
	@echo "  make install          create backend venv + install deps, npm install frontend"
	@echo "  make services         start PostgreSQL, Redis and object storage containers"
	@echo "  make stop-services    stop those containers (data is kept)"
	@echo "  make migrate          run Django migrations"
	@echo "  make seed             seed sample karar/mevzuat + practice reference data"
	@echo "  make superuser        create a Django admin superuser"
	@echo ""
	@echo "Local dev (fixed ports: backend $(BACKEND_PORT), frontend $(FRONTEND_PORT)):"
	@echo "  make dev              start backend, frontend and a worker in the background (logs: *.dev.log)"
	@echo "  make dev-backend      start backend only, in the foreground"
	@echo "  make dev-frontend     start frontend only, in the foreground"
	@echo "  make status           show what's listening on the dev ports"
	@echo "  make stop             stop whatever is listening on the dev ports"
	@echo "  make serve            run the backend under the production ASGI server (uvicorn)"
	@echo "  make worker           run a Celery worker in the foreground"
	@echo "  make beat             run the Celery beat scheduler in the foreground"
	@echo "  make worker-check     send a test task and wait for a worker to answer"
	@echo "  make embed            compute embeddings for documents that lack one, once"
	@echo ""
	@echo "Quality:"
	@echo "  make test             run backend tests (needs 'make services')"
	@echo "  make test-live        check each government site still answers in the expected format"
	@echo "  make e2e              run the browser tests (starts its own servers and database)"
	@echo "  make e2e-install      one-time: download the browser the e2e tests use"
	@echo "  make lint             lint the backend and type-check the frontend"
	@echo "  make benchmark        run a question benchmark, retrieval only (FILE=..., ARGS=...)"
	@echo ""
	@echo "Public tunnel, option A — localtunnel (fixed domain: $(TUNNEL_SUBDOMAIN), no account needed,"
	@echo "but the free relay has been unstable — drops every few minutes under real use):"
	@echo "  make tunnel           start backend+frontend and expose both via localtunnel"
	@echo "  make stop-tunnel      stop the localtunnel processes"
	@echo ""
	@echo "Public tunnel, option B — Cloudflare quick tunnel (no account needed, far more stable,"
	@echo "but the URL is random and changes every run — no fixed 'lawintel' name):"
	@echo "  make tunnel-cf        start backend+frontend and expose both via a Cloudflare quick tunnel"
	@echo "  make stop-tunnel-cf   stop the cloudflared processes"

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

venv:
	cd backend && py -m venv venv

install-backend: venv
	$(VENV_PIP) install --upgrade pip
	$(VENV_PIP) install -r backend/requirements-dev.txt

install-frontend:
	cd frontend && npm install

install: install-backend install-frontend

services:
	$(COMPOSE) up -d

stop-services:
	$(COMPOSE) stop

migrate:
	$(VENV_PY) backend/manage.py migrate

seed:
	$(VENV_PY) backend/manage.py seed_sample_data
	$(VENV_PY) backend/manage.py seed_practice_data

superuser:
	$(VENV_PY) backend/manage.py createsuperuser

# ---------------------------------------------------------------------------
# Local dev
# ---------------------------------------------------------------------------

# HF_HOME keeps the embeddings model (product.md §14.2) cached on D:, not
# C: — C: is chronically near-full on this dev machine, and without this
# huggingface_hub falls back to its default C:\Users\...\.cache location
# and would re-download the ~500MB model there on first embedding call.
HF_CACHE_ENV := HF_HOME="$(CURDIR)/backend/.cache/huggingface"

dev-backend:
	cd backend && $(HF_CACHE_ENV) ./venv/Scripts/python.exe manage.py runserver $(BACKEND_PORT)

dev-frontend:
	cd frontend && npm run dev

dev: stop
	@echo "Starting backend (:$(BACKEND_PORT)) and frontend (:$(FRONTEND_PORT)) in the background..."
	@(cd backend && $(HF_CACHE_ENV) ./venv/Scripts/python.exe manage.py runserver $(BACKEND_PORT) > ../backend.dev.log 2>&1 &)
	@(cd frontend && npm run dev > ../frontend.dev.log 2>&1 &)
	@(cd backend && $(HF_CACHE_ENV) ./venv/Scripts/python.exe -m celery -A config worker -Q celery,crawl --pool=solo --loglevel=info > ../worker.dev.log 2>&1 &)
	@sleep 4
	@echo "Backend:  http://127.0.0.1:$(BACKEND_PORT)   (log: backend.dev.log)"
	@echo "Frontend: http://localhost:$(FRONTEND_PORT)   (log: frontend.dev.log)"
	@echo "Worker:   crawls started from the admin panel run here   (log: worker.dev.log)"
	@echo "(Django can take a few more seconds to finish binding on a cold start — 'make status' to confirm.)"
	@echo "The scheduler is not started: run 'make beat' for the nightly crawls and the embedding"
	@echo "backlog, or 'make embed' to work through the embedding backlog once."
	@echo "Run 'make stop' to stop all three."

# Production-style processes, each in the foreground. `--pool=solo` because
# Celery's default prefork pool does not work on Windows; on Linux (CI,
# production) drop the flag.
serve:
	cd backend && DJANGO_SETTINGS_MODULE=config.settings.development $(HF_CACHE_ENV) ./venv/Scripts/python.exe -m uvicorn config.asgi:application --port $(BACKEND_PORT)

worker:
	cd backend && $(HF_CACHE_ENV) ./venv/Scripts/python.exe -m celery -A config worker -Q celery,crawl --pool=solo --loglevel=info

beat:
	cd backend && ./venv/Scripts/python.exe -m celery -A config beat --loglevel=info

# Works through the embedding backlog once, in this process. The same task
# the scheduler runs every two minutes; loads the embedding model (~1 GB).
embed:
	cd backend && $(HF_CACHE_ENV) ./venv/Scripts/python.exe -c "import django; django.setup(); from apps.search.tasks import embed_pending_documents as t; print(t(), 'documents embedded')"

worker-check:
	cd backend && ./venv/Scripts/python.exe -c "import django; django.setup(); from apps.api.tasks import ping; print(ping.delay().get(timeout=20))"

# --reuse-db keeps the test database between runs (creating it takes ~30s
# on this machine). After adding a migration, run once with --create-db.
test:
	cd backend && ./venv/Scripts/python.exe -m pytest --reuse-db $(ARGS)

# Hits the four real government sites, a handful of requests in total.
test-live:
	cd backend && ./venv/Scripts/python.exe -m pytest --reuse-db -m live $(ARGS)

# PLAYWRIGHT_BROWSERS_PATH=0 keeps the downloaded browser inside
# frontend/node_modules instead of the user profile on C:.
e2e-install:
	cd frontend && PLAYWRIGHT_BROWSERS_PATH=0 npx playwright install chromium

e2e:
	cd frontend && PLAYWRIGHT_BROWSERS_PATH=0 npx playwright test $(ARGS)

# Retrieval only by default: free, no model calls. To include answers and
# citation checking (this calls the configured model and costs money), run
# manage.py run_benchmark directly without --retrieval-only.
FILE ?= benchmarks/seed_sample.json
benchmark:
	cd backend && ./venv/Scripts/python.exe manage.py run_benchmark $(FILE) --retrieval-only $(ARGS)

lint:
	cd backend && ./venv/Scripts/python.exe -m ruff check .
	cd frontend && npx vue-tsc -b

status:
	@echo "--- port $(BACKEND_PORT) (backend) ---"
	@netstat -ano 2>/dev/null | grep ":$(BACKEND_PORT) " | grep LISTENING || echo "  (nothing listening)"
	@echo "--- port $(FRONTEND_PORT) (frontend) ---"
	@netstat -ano 2>/dev/null | grep ":$(FRONTEND_PORT) " | grep LISTENING || echo "  (nothing listening)"

stop:
	@for port in $(BACKEND_PORT) $(FRONTEND_PORT); do \
		pids=$$(netstat -ano 2>/dev/null | grep ":$$port " | grep LISTENING | awk '{print $$NF}' | sort -u); \
		if [ -n "$$pids" ]; then \
			for pid in $$pids; do taskkill //PID $$pid //F >/dev/null 2>&1 && echo "Stopped port $$port (PID $$pid)" || true; done; \
		else \
			echo "Nothing listening on port $$port"; \
		fi; \
	done
	@# The worker and scheduler listen on no port, so find them by command line.
	@pids=$$(wmic process where "name='python.exe' and CommandLine like '%celery -A config%'" get ProcessId 2>/dev/null | grep -oE '[0-9]+'); \
	if [ -n "$$pids" ]; then \
		for pid in $$pids; do taskkill //PID $$pid //F >/dev/null 2>&1 && echo "Stopped Celery process (PID $$pid)" || true; done; \
	fi

# ---------------------------------------------------------------------------
# Public tunnel (localtunnel)
#
# Frontend: https://$(TUNNEL_SUBDOMAIN).loca.lt          Backend API: https://$(TUNNEL_API_SUBDOMAIN).loca.lt
# (currently lawintel-app / lawintel-app-api — not lawintel/lawintel-api, which
# got hammered with 30+ rapid reconnects during debugging and are in a bad
# state on the relay as a result; swap TUNNEL_SUBDOMAIN/TUNNEL_API_SUBDOMAIN
# back once that's had time to clear and stays connected without intervention)
#
# A browser loading the frontend from its tunnel URL can't reach the backend
# at 127.0.0.1 (that means "the visitor's own machine" to them), so the
# frontend runs in a separate Vite mode (--mode tunnel, see
# frontend/.env.tunnel) that points it at the backend's own tunnel URL
# instead of localhost. The backend needs its own ALLOWED_HOSTS/CORS opened
# up for the *.loca.lt hostnames, which this target sets inline rather than
# permanently in .env — local dev stays locked down to localhost by default.
#
# First-time visitors to a loca.lt URL see a one-time localtunnel "click to
# continue" warning page — that's localtunnel's anti-abuse interstitial, not
# an error in this app.
#
# localtunnel's free relay drops connections after a while (idle timeout,
# network hiccups) and the `lt` CLI has no reconnect/keepalive option of its
# own (checked: `npx localtunnel --help` exposes no timeout flag at all) — so
# each tunnel runs under scripts/tunnel-watch.sh, a restart-on-exit loop,
# instead of the bare client. Its PID is tracked in .tunnel-pids/ so
# `make stop-tunnel` can kill the *loop*, not just whatever client instance
# happens to be running at that moment.
# ---------------------------------------------------------------------------

tunnel: stop stop-tunnel
	@mkdir -p $(TUNNEL_PID_DIR)
	@rm -f backend.tunnel-url.log frontend.tunnel-url.log
	@echo "Starting backend + frontend configured for tunnel access..."
	@(cd backend && DJANGO_ALLOWED_HOSTS="localhost,127.0.0.1,.loca.lt" CORS_ALLOWED_ORIGINS="https://$(TUNNEL_SUBDOMAIN).loca.lt,http://localhost:$(FRONTEND_PORT),http://127.0.0.1:$(FRONTEND_PORT)" ./venv/Scripts/python.exe manage.py runserver $(BACKEND_PORT) > ../backend.tunnel.log 2>&1 &)
	@(cd frontend && npm run dev -- --mode tunnel > ../frontend.tunnel.log 2>&1 &)
	@sleep 3
	@echo "Opening tunnels (auto-restarting on drop — see scripts/tunnel-watch.sh)..."
	@(bash scripts/tunnel-watch.sh $(BACKEND_PORT) $(TUNNEL_API_SUBDOMAIN) backend.tunnel-url.log & echo $$! > $(TUNNEL_PID_DIR)/backend.pid)
	@(bash scripts/tunnel-watch.sh $(FRONTEND_PORT) $(TUNNEL_SUBDOMAIN) frontend.tunnel-url.log & echo $$! > $(TUNNEL_PID_DIR)/frontend.pid)
	@sleep 6
	@echo "----------------------------------------------------------------"
	@tail -n 5 frontend.tunnel-url.log 2>/dev/null
	@tail -n 5 backend.tunnel-url.log 2>/dev/null
	@echo "----------------------------------------------------------------"
	@echo "Frontend: https://$(TUNNEL_SUBDOMAIN).loca.lt"
	@echo "Backend:  https://$(TUNNEL_API_SUBDOMAIN).loca.lt"
	@echo "If a subdomain shows as taken, localtunnel silently assigns a random one instead —"
	@echo "check the two .tunnel-url.log files for the URL actually granted, and again any time"
	@echo "you suspect a drop/reconnect happened (each retry is logged there with a timestamp)."
	@echo "Run 'make stop-tunnel' to close the tunnels ('make stop' also stops the dev servers)."

stop-tunnel:
	@for f in $(TUNNEL_PID_DIR)/backend.pid $(TUNNEL_PID_DIR)/frontend.pid; do \
		if [ -f "$$f" ]; then \
			pid=$$(cat "$$f"); \
			taskkill //PID $$pid //T //F >/dev/null 2>&1 && echo "Stopped watch loop + client (PID $$pid)" || true; \
			rm -f "$$f"; \
		fi; \
	done
	@# Belt-and-suspenders: the pidfile above can go stale (e.g. a previous
	@# `make tunnel` run whose pidfile got overwritten by a later one) and
	@# leave its loop running untracked, so also sweep for the loop script
	@# and any localtunnel client directly by command line, however they
	@# were started.
	@pids=$$(wmic process where "name='bash.exe' and CommandLine like '%scripts/tunnel-watch.sh%'" get ProcessId 2>/dev/null | grep -oE '[0-9]+'); \
	if [ -n "$$pids" ]; then \
		for pid in $$pids; do taskkill //PID $$pid //T //F >/dev/null 2>&1 && echo "Stopped orphaned watch loop (PID $$pid)" || true; done; \
	fi
	@pids=$$(wmic process where "name='node.exe' and CommandLine like '%localtunnel%'" get ProcessId 2>/dev/null | grep -oE '[0-9]+'); \
	if [ -n "$$pids" ]; then \
		for pid in $$pids; do taskkill //PID $$pid //F >/dev/null 2>&1 && echo "Stopped leftover localtunnel client (PID $$pid)" || true; done; \
	fi

# ---------------------------------------------------------------------------
# Public tunnel, option B — Cloudflare quick tunnel
#
# No account needed, runs on Cloudflare's real edge network rather than a
# single community relay — should hold up where localtunnel's free tier has
# not. Trade-off: no fixed subdomain, a new random *.trycloudflare.com URL
# every run. Orchestration (backend must start + report its URL before the
# frontend can be told where to find it) lives in scripts/start-tunnel-cf.sh
# rather than here — that dependency is awkward to express reliably across
# separate Make recipe lines.
# ---------------------------------------------------------------------------

tunnel-cf: stop stop-tunnel stop-tunnel-cf
	@bash scripts/start-tunnel-cf.sh $(BACKEND_PORT) $(FRONTEND_PORT)

stop-tunnel-cf:
	@for f in $(TUNNEL_PID_DIR)/backend-cf.pid $(TUNNEL_PID_DIR)/frontend-cf.pid; do \
		if [ -f "$$f" ]; then \
			pid=$$(cat "$$f"); \
			taskkill //PID $$pid //T //F >/dev/null 2>&1 && echo "Stopped watch loop + client (PID $$pid)" || true; \
			rm -f "$$f"; \
		fi; \
	done
	@pids=$$(wmic process where "name='bash.exe' and CommandLine like '%scripts/cf-tunnel-watch.sh%'" get ProcessId 2>/dev/null | grep -oE '[0-9]+'); \
	if [ -n "$$pids" ]; then \
		for pid in $$pids; do taskkill //PID $$pid //T //F >/dev/null 2>&1 && echo "Stopped orphaned watch loop (PID $$pid)" || true; done; \
	fi
	@pids=$$(wmic process where "name='cloudflared.exe'" get ProcessId 2>/dev/null | grep -oE '[0-9]+'); \
	if [ -n "$$pids" ]; then \
		for pid in $$pids; do taskkill //PID $$pid //F >/dev/null 2>&1 && echo "Stopped leftover cloudflared client (PID $$pid)" || true; done; \
	fi
