# UniTrack (WAMS) — Integrated Microservices Platform

University Attendance Management System for **Université M'hamed Bougara - Boumerdès (UMBB)**, integrated as a single Docker Compose stack matching the target microservices architecture.

## Architecture

- **Frontend**: `frontend/unitrack.html` served via Nginx behind Traefik (`http://localhost/`), zero hardcoded demo data, centralized `/api/*` gateway routing.
- **API Gateway**: **Traefik v3.1** (port `80`, dashboard `8080`) with Consul Catalog & Docker providers.
- **Message Broker**: **RabbitMQ 3.13** (AMQP `5672`, management UI `15672`) with durable topic exchange `unitrack.events` and dead-letter exchange `unitrack.dlx`.
- **Service Registry / Discovery**: **Consul 1.19** (port `8500`) with HTTP `/health/` checks on all 6 microservices.
- **Six Independent Django Microservices & Isolated PostgreSQL 16 Databases**:

| Service | Container | Port | Traefik Route | Database |
|---|---|---|---|---|
| **S1 — Auth & Security** | `s1-auth` | `8001` | `/api/auth` | `auth_db` (`db-s1`) |
| **S2 — User Management** | `s2-users` | `8002` | `/api/users`, `/api/students`, `/api/teachers` | `users_db` (`db-s2`) |
| **S3 — Academic & Timetable** | `s3-academic` | `8003` | `/api/academic` | `academic_db` (`db-s3`) |
| **S4 — Attendance** | `s4-attendance` | `8004` | `/api/attendance` | `attendance_db` (`db-s4`) |
| **S5 — Notifications & Alerts** | `s5-notifications` | `8005` | `/api/notifications` | `notifications_db` (`db-s5`) |
| **S6 — Statistics & Reports** | `s6-reports` | `8006` | `/api/statistics`, `/api/reports` | `statistics_db` (`db-s6`) |

- **Background Workers**: `s2-consumer`, `s4-consumer`, `s4-scheduler` (outbox flusher + non-held session detector), `s5-consumer`, `s6-consumer`.

## Prerequisites

- Docker Desktop / Docker Engine `24+` with Docker Compose v2 (`docker compose`)
- Python `3.11+` (optional, for running `tests/e2e_integration_test.py` from the host)

## Installation & Configuration

1. Copy the environment template and set strong secrets:
   ```bash
   cp .env.example .env
   ```
2. Edit `.env` and fill in:
   - `JWT_SECRET` (shared HS256 signing key across S1–S6)
   - `DJANGO_SECRET_KEY`
   - `POSTGRES_PASSWORD`
   - `RABBITMQ_PASSWORD`
   - `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD`
   - (Optional) `INITIAL_SUPERVISOR_EMAIL` and `INITIAL_SUPERVISOR_PASSWORD`

## Launching the Complete Application

```bash
docker compose up --build -d
```

Check container health:
```bash
docker compose ps
```

## Provisioning the Initial Administrator Account

When `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD` are set in `.env`, S1 automatically and idempotently runs `provision_admin --if-env-set` on startup (never creating duplicates on restart).

You can also provision or add a Department Administrator or Faculty Supervisor manually at any time:
```bash
docker compose exec s1-auth python manage.py provision_admin \
  --email admin@univ-boumerdes.dz \
  --password "<strong-password>" \
  --first-name Department \
  --last-name Administrator \
  --role ADMIN
```

## Accessing the Platform & Tools

| Interface | URL |
|---|---|
| **UniTrack Frontend** | `http://localhost/` |
| **Traefik Dashboard** | `http://localhost:8080/` |
| **Consul UI** | `http://localhost:8500/` |
| **RabbitMQ Management** | `http://localhost:15672/` |
| **S1 Auth Swagger** | `http://localhost/api/auth/docs/` |
| **S2 Users Swagger** | `http://localhost/api/users/docs/` |
| **S3 Academic Swagger** | `http://localhost/api/academic/docs/` |
| **S4 Attendance Swagger** | `http://localhost/api/attendance/docs/` |
| **S5 Notifications Swagger** | `http://localhost/api/notifications/docs/` |
| **S6 Statistics & Reports Swagger** | `http://localhost/api/statistics/docs/` |

## Running Tests

### 1. Static & Cross-Service Contract Verification (runs anywhere with Python 3)
```bash
python3 tests/verify_static_and_contracts.py
```

### 2. Individual Microservice Test Suites (inside containers)
```bash
docker compose exec s1-auth python manage.py test
docker compose exec s2-users pytest
docker compose exec s3-academic python manage.py test
docker compose exec s4-attendance pytest
docker compose exec s5-notifications python manage.py test
docker compose exec s6-reports python manage.py test
```

### 3. Full End-to-End Integration Test (against running stack)
```bash
set -a; source .env; set +a
python3 tests/e2e_integration_test.py
```

## Troubleshooting

- **401 Unauthorized across S2–S6**: Verify all containers share the exact same `JWT_SECRET` from `.env` and that `JWT_ALGORITHM=HS256`.
- **Sessions created in S3 do not appear in S4**: Check `docker compose logs s3-academic s4-consumer` and verify RabbitMQ (`http://localhost:15672/`) has `attendance.academic_events` bound to `academic.seance.#`.
- **Statistics not updating in S6**: Check `docker compose logs s4-scheduler s6-consumer` to verify S4's outbox is flushing to `unitrack.events` and S6 is consuming `attendance.#`.
- **Consul shows a service unhealthy**: Verify `docker compose exec <service> curl -s http://localhost:<port>/health/` returns HTTP 200.
