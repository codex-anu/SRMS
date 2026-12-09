# Deployment and operations

## Configuration

Set environment variables through the hosting secret manager, never a committed `.env` file:

- `DJANGO_DEBUG=false`
- `DJANGO_SECRET_KEY`: unique high-entropy secret
- `DJANGO_ALLOWED_HOSTS`: exact public hostnames, comma-separated
- `DATABASE_URL`: managed PostgreSQL URL for a shared deployment; install `requirements-postgres.txt`
- `DB_CONN_MAX_AGE=0` for serverless deployments; this avoids retaining database connections across function invocations
- `SECURE_SSL_REDIRECT=true` (the production default); set false only when the host already forces HTTPS
- `SECURE_HSTS_SECONDS`: set after confirming every route/domain is HTTPS-only; do not enable subdomains without verifying them
- `SECURE_HSTS_INCLUDE_SUBDOMAINS=true` and `SECURE_HSTS_PRELOAD=true`: optional, only after verifying every affected subdomain supports HTTPS and accepting the long-lived browser policy
- `DB_SSLMODE=require` when required by the database provider

If a reverse proxy needs trusted origins or forwarded-protocol settings, configure them to match the hosting provider's documented behavior. Do not trust arbitrary forwarded headers.

## Vercel

The Django project can run as a Vercel Python Function. Create the Vercel project from this repository with the repository root (`.`) as its root directory. The root `requirements.txt` delegates to `frontend/requirements-postgres.txt`; the root is required because the existing grading service imports `backend/student_result_management_system.py`. Do not set the root directory to `frontend`, because Vercel would exclude that dependency. Vercel detects the Django `manage.py` and WSGI application, collects static assets from `STATIC_ROOT`, and serves them through its CDN. WhiteNoise's compressed manifest backend is supported.

Set `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and `DATABASE_URL` in Vercel environment variables. Use the exact Vercel hostname in the host and trusted-origin settings. Use a managed PostgreSQL connection string with TLS; for Neon, choose its pooled connection endpoint. Keep `DB_CONN_MAX_AGE=0` for the serverless runtime. The application now refuses to start on Vercel or in non-debug mode when `DATABASE_URL` is absent, so production cannot silently fall back to an ephemeral SQLite file.

Do not run `migrate` as a build step. After the production database URL is securely configured, take a provider backup and run `python manage.py migrate` once as a release action from a trusted environment. Create the initial administrator separately with `createsuperuser`; do not add credentials to source control or build logs.

## Release procedure

1. Take and verify a database backup; retain the legacy source file privately until migration reconciliation is complete.
2. Build dependencies and collect static assets.
3. Apply `python manage.py migrate` once as a release step.
4. For a new database, run `python manage.py import_legacy_results --dry-run`, reconcile the count, then run the import. Existing IDs are skipped.
5. Create an administrator with `createsuperuser`; create faculty and student profiles in Django admin.
6. Run `python manage.py check --deploy`; verify HTTPS, allowed hosts, backups, logging, and error monitoring.
7. On staging, verify role boundaries, record CRUD, exports, and the selected database before promotion.

## Recovery

Restore from the latest verified database backup using the provider's recovery process. Keep the legacy source as a separate, access-controlled archive until record counts and selected records reconcile. Do not use destructive cleanup as a recovery shortcut.

## AI configuration

External AI is disabled by default. Before enabling it, confirm institutional approval and provider retention terms. The integration sends the redacted question and aggregate counts/averages; known record names, IDs, totals, percentages, and marks are removed from the question. Provider outages return local guidance.
