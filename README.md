# Greystones & Beyond API

Backend system of record for [thewellnesshubireland.com](https://thewellnesshubireland.com), replacing Wix for the public site (`/`, `/events`, `/directory`, `/pass`, `/magazine`, `/contact`) and operator publishing.

Phase 1 covers slices B0–B3: identity, events and registrations, the directory, magazine content, the membership catalogue, newsletter signups, and contact enquiries. Payments, bookings, active subscriptions, shop, and waitlists are later slices.

Timestamps are stored in UTC. Clients render them in Europe/Dublin. Money is integer cents.

Phase 1 registration behaviour to be aware of:

- `members_offer` events are labelled for members but registration does not verify an active membership yet.
- `paid_ticket` registrations stay `pending_payment` and count toward capacity until a later payments slice confirms or cancels them (no expiry in this slice).
- Confirmation and enquiry emails are deferred only after the request transaction commits, so a rolled-back write cannot enqueue mail.

## Roles

Accounts store one or more roles. Privileges live in `src/wellness_api/modules/identity/roles.py`.

- `member`, `practitioner`, and `business` are accepted and do not grant access yet.
- `operator` grants `publish`, which allows the existing `/v1/admin` publishing routes.
- `admin` grants `publish` and `manage_accounts`. `manage_accounts` allows `POST /v1/admin/create-account`.

That endpoint can assign only the roles in `ASSIGNABLE_ROLES`, which is `operator` today. Create the first admin with `scripts/seed_admin.py`. The endpoint cannot create another admin.

To add a role, add it to the `Role` enum, ship a migration that updates `ck_users_roles_allowed`, and add it to the privilege sets it should grant. Add it to `ASSIGNABLE_ROLES` only when an admin may create that role. `AssignableRole` must list the same values as `ASSIGNABLE_ROLES`.

## Local setup

```bash
docker compose up -d
cp .env.example .env
uv sync --all-groups
uv run alembic upgrade head
uv run python scripts/seed_admin.py --email you@example.com --password 'choose-a-password'
uv run python scripts/seed_dev_data.py
uv run uvicorn wellness_api.main:app --reload
```

Mailpit receives outbound mail on SMTP port 1025 and shows it at http://localhost:8025.

The worker uses the same Postgres database:

```bash
uv run procrastinate -a wellness_api.modules.communications.tasks.procrastinate_app worker
```

## Staging

Staging runs on Fly.io as `greystones-api-staging` in `lhr`. `Dockerfile` builds one image. `fly.toml` starts the API and the Procrastinate worker from it, and each deploy runs `alembic upgrade head` before traffic shifts. `docker-compose.yml` stays the local Postgres and Mailpit only.

`ENV=staging` is set in `fly.toml`. In that environment `JWT_SECRET` must be at least 32 characters. `fly postgres attach` sets `DATABASE_URL` to a `postgres://...?sslmode=require` URL; the app rewrites that for asyncpg and for the worker's psycopg connection.

```bash
fly apps create greystones-api-staging
fly postgres create --name greystones-db-staging --region lhr
fly postgres attach greystones-db-staging --app greystones-api-staging

fly apps create greystones-mailpit-staging
fly machine run axllent/mailpit \
  --app greystones-mailpit-staging \
  --region lhr \
  --name mailpit \
  --restart always

fly secrets set --app greystones-api-staging \
  JWT_SECRET="$(openssl rand -base64 48)" \
  CORS_ORIGINS="https://<staging-frontend-origin>" \
  SMTP_HOST="greystones-mailpit-staging.internal"

fly deploy
fly scale count app=1 worker=1 --app greystones-api-staging
```

Choose Postgres 16 when the database command prompts. Leave Mailpit without a public IP. The API reaches it on the private network at port 1025. Read captured mail with `fly proxy 8025:8025 -a greystones-mailpit-staging`, then open http://localhost:8025. Outbound mail is plain SMTP with no authentication, which matches Mailpit.

After the first deploy, create the admin. If this email was previously seeded as an operator, the script replaces that account's roles with `admin`. Log in again so the token includes `admin`.

```bash
fly ssh console --app greystones-api-staging \
  -C "python scripts/seed_admin.py --email you@example.com --password '<password>'"
```

`scripts/seed_dev_data.py` is for local sample data only. To load the events currently listed under Coming Up Next on thewellnesshubireland.com, run the Wix snapshot import. It upserts by Wix event id, so a second run updates the same rows. Deploy this revision first. The command runs the copy of the script baked into the image.

```bash
fly ssh console --app greystones-api-staging \
  -C "python scripts/wix/import_site_events.py"
```

```bash
curl https://greystones-api-staging.fly.dev/v1/health
```

A healthy app returns `{"status":"ok","db":"connected"}`. A registration or contact enquiry should appear in Mailpit, which shows the worker is consuming jobs.

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run python scripts/export_openapi.py
git diff --exit-code docs/openapi.yaml
uv run pytest -v --cov=wellness_api --cov-report=term-missing
```

Coverage uses `greenlet` concurrency so SQLAlchemy's async greenlet hops are counted. The report fails under 90%.

`docs/openapi.yaml` is the generated OpenAPI 3.1 contract. Regenerate it with `scripts/export_openapi.py` whenever the API changes.

Wix import scripts belong in `scripts/wix/`. Imported rows keep their source id in `wix_id` so a second import updates the same record. `scripts/wix/import_site_events.py` is the 7 December 2026 snapshot of the homepage event list. Run it locally with `uv run python scripts/wix/import_site_events.py`.
