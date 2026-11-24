# Greystones & Beyond API

Backend system of record for [thewellnesshubireland.com](https://thewellnesshubireland.com), replacing Wix for the public site (`/`, `/events`, `/directory`, `/pass`, `/magazine`, `/contact`) and operator publishing.

Phase 1 covers slices B0–B3: identity, events and registrations, the directory, magazine content, the membership catalogue, newsletter signups, and contact enquiries. Payments, bookings, active subscriptions, shop, and waitlists are later slices.

Timestamps are stored in UTC. Clients render them in Europe/Dublin. Money is integer cents.

Phase 1 registration behaviour to be aware of:

- `members_offer` events are labelled for members but registration does not verify an active membership yet.
- `paid_ticket` registrations stay `pending_payment` and count toward capacity until a later payments slice confirms or cancels them (no expiry in this slice).
- Confirmation and enquiry emails are deferred only after the request transaction commits, so a rolled-back write cannot enqueue mail.

## Local setup

```bash
docker compose up -d
cp .env.example .env
uv sync --all-groups
uv run alembic upgrade head
uv run python scripts/seed_operator.py --email you@example.com --password 'choose-a-password'
uv run python scripts/seed_dev_data.py
uv run uvicorn wellness_api.main:app --reload
```

Mailpit receives outbound mail on SMTP port 1025 and shows it at http://localhost:8025.

The worker uses the same Postgres database:

```bash
uv run procrastinate -a wellness_api.modules.communications.tasks.procrastinate_app worker
```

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

Wix import scripts belong in `scripts/wix/`. Imported rows keep their source id in `wix_id` so a second import updates the same record.
