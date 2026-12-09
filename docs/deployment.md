# Deployment and operations

## Configuration

Set environment variables through the hosting secret manager, never a committed `.env` file:

- `DJANGO_DEBUG=false`
- `DJANGO_SECRET_KEY`: unique high-entropy secret
- `DJANGO_ALLOWED_HOSTS`: exact public hostnames, comma-separated
- `DATABASE_URL`: managed PostgreSQL URL for a shared deployment; install `requirements-postgres.txt`
- `SECURE_SSL_REDIRECT=true` (the production default); set false only when the host already forces HTTPS
- `SECURE_HSTS_SECONDS`: set after confirming every route/domain is HTTPS-only; do not enable subdomains without verifying them
- `SECURE_HSTS_INCLUDE_SUBDOMAINS=true` and `SECURE_HSTS_PRELOAD=true`: optional, only after verifying every affected subdomain supports HTTPS and accepting the long-lived browser policy
- `DB_SSLMODE=require` when required by the database provider

If a reverse proxy needs trusted origins or forwarded-protocol settings, configure them to match the hosting provider's documented behavior. Do not trust arbitrary forwarded headers.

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
