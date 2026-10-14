# Deployment

How to run Hukuk Asistanı as a public service on one machine. Everything here is in [deploy/](../deploy/).

**Status: running, pre-launch.** Deployed on 2026-10-14 to a Hetzner Cloud CX33 (4 vCPU, 8 GB, Nuremberg) at `https://2-28-206-199.sslip.io`, a temporary address that needs no DNS and gets a real certificate. Mail is written to the container log (`EMAIL_BACKEND=…console.EmailBackend`) and e-mail verification is not required, until a mail provider is chosen. Nightly backups run from cron on the server; a backup and a restore into a scratch database were run there once. Backups are not yet copied off the machine.

To update the running server from a developer machine (the deploy key is `~/.ssh/lawintel_hetzner`):

```
git archive --format=tar HEAD | ssh -i ~/.ssh/lawintel_hetzner root@2.28.206.199   "tar -x -C /srv/lawintel && cd /srv/lawintel/deploy && docker compose up -d --build"
```

Moving to a real domain: point its A record at the server, set `SITE_ADDRESS` in `/srv/lawintel/deploy/.env`, and run `docker compose up -d`.

## What runs

| Container | What it is |
|---|---|
| `site` | Caddy. Serves the built frontend, obtains and renews the TLS certificate, and passes `/api`, `/admin` and `/static` to `web`. |
| `web` | The API (Django under uvicorn). Applies database migrations when it starts. |
| `worker` | Celery worker for the default queue: embeddings, reminders, the digest, starting the daily runs. |
| `crawler` | Celery worker for crawl steps only, with 8 slots (`CRAWL_CONCURRENCY`): a step mostly waits on a court's site, so it needs many cheap slots. |
| `beat` | Celery scheduler: nightly crawls (03:00), the operations digest (07:30), deadline reminders (08:00), the embedding backlog (every 2 minutes). Run exactly one. |
| `postgres` | PostgreSQL 16 with pgvector. |
| `redis` | Task queue and the cache that holds the rate-limit counters. |

Frontend and API share one origin, so there is no CORS to configure.

## Requirements

- A Linux machine with Docker (or Podman) and Compose. The embedding model needs about 1 GB of memory in each of `web` and `worker`; plan for 8 GB in total before the index is large.
- A domain name whose DNS points at the machine, with ports 80 and 443 open.
- An SMTP account for outgoing mail. The service refuses to start without one, because e-mail verification and password reset depend on it.

Where the machine is matters for KVKK: the privacy texts in the app name the hosting provider and its country, and are placeholders until that is decided.

## First start

```
cd deploy
cp .env.example .env        # fill it in; the file explains each value
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```

Then:

1. Open `https://<domain>/` and sign in with the superuser.
2. Admin Paneli → LLM Ayarları: choose the AI provider and enter its key.
3. Admin Paneli → Crawler: start the crawls that fill the index. Nothing is searchable until they have run.
4. Register an ordinary account and check that the verification e-mail arrives.

## Updating

```
git pull
cd deploy && docker compose up -d --build
```

`web` applies new migrations as it starts. There is no zero-downtime procedure: requests fail for the few seconds the containers restart.

## Backups

`deploy/backup.sh` writes a compressed database dump and an archive of uploaded files to `deploy/backups/` and deletes those older than 14 days. Run it daily from cron (the script's header has the line) and copy the directory to another machine or to object storage; a backup on the same disk does not survive losing the disk.

`deploy/restore.sh <dump>` restores into a scratch database and prints row counts, without touching the live one. Do that first. `deploy/restore.sh <dump> lawintel` then replaces the live database, after asking for confirmation; stop `web`, `worker` and `beat` before it.

Practise a restore on the production machine once before launch. It has only been done on a developer machine.

## Knowing when something is wrong

- **`GET /api/v1/health/ready/`** answers 200 when the database and cache work, 503 naming what does not. Point an external uptime monitor at it. None is set up.
- **Operations digest.** Each morning the addresses in `ADMIN_EMAILS` are e-mailed if, in the last day, a crawl ended in error, a crawl has sat paused for more than a day, UYAP sync failed on any device, wrong-citation reports are waiting, or documents a day old still have no embedding. No e-mail means none of those.
- **Daily checks** in GitHub Actions: each government site is asked one real question, and dependencies are audited. A failed run e-mails the repository's watchers.
- **Errors.** Set `SENTRY_DSN` to send unhandled errors to Sentry (request bodies and user details are not sent). Without it, errors are e-mailed to `ADMIN_EMAILS` and written to the container logs.
- **Logs** are the containers' output: `docker compose logs -f web worker`. Nothing ships or retains them beyond Docker's own rotation, which is not configured here.

Not covered: failures of the AI provider are shown to the user who hit them and are not counted or alerted on.

## Settings that matter

| Variable | Meaning |
|---|---|
| `DJANGO_SECRET_KEY` | Signs sessions, tokens and e-mailed links, and encrypts the AI provider keys saved in the admin panel. Changing it signs everyone out and means entering those keys again. |
| `EMAIL_VERIFICATION_REQUIRED` | On by default in production: AI features refuse an account until its address is verified. |
| `NUM_PROXIES` | Set to 1 by the compose file (Caddy). If another proxy or a CDN is put in front, raise it, or rate limits will count every visitor as one address. |
| `WEB_CONCURRENCY` | API worker processes (default 4). On a developer machine one process kept search under a second up to about 30 simultaneous active users and served 100 without failures, slowly ([hardening.md](hardening.md)). Measure again on the real machine before relying on that. |
| `PLAN_LIMITS` | Monthly allowances per plan are set in code (`apps/accounts/plans.py`) and can be overridden in a settings file. The shipped numbers are placeholders. |

## Database connections

Each request opens a database connection and closes it when it finishes. Do not turn on Django's persistent connections (`conn_max_age`) or its connection pool (`OPTIONS['pool']`): both were tried under load and both failed, the pool permanently (the reasons are in `config/settings/base.py` and hardening.md). PostgreSQL's default limit of 100 connections is therefore also the limit on simultaneous requests across all processes. If that is reached, requests are answered 503 "busy"; the remedy is PgBouncer in front of PostgreSQL.

## Not built

- **Payments.** There is no way to buy a plan. A user's plan is changed by hand in the Django admin (`/django-admin/` → Users → tier).
- **Object storage.** Uploaded files live on the `media` volume.
- **Staging environment**, automatic deployment from CI, log shipping, and an uptime monitor.
- **More than one machine.** The compose file assumes one host; `web` and `worker` share the `media` volume.
