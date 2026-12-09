# Student Result Management System

SRMS is a Django application for managing student results, viewing class analytics, and producing reports. It keeps the existing template theme and legacy five-mark grading path while adding term-specific courses and an RTU CBCS GPA workflow.

## Requirements

- Python 3.10 or later
- SQLite locally; PostgreSQL for shared multi-worker deployments

## Local setup (PowerShell)

```powershell
cd frontend
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-local.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The administrator created with `createsuperuser` can sign in at `/login/` and manage terms, subjects, student records, and role profiles at `/admin/`. Create faculty and student users under **Student profiles**; each student profile must be linked to that student's record. Use unique strong passwords and avoid shared accounts.

Faculty and administrators can use **Academic Setup** to create terms and add as many subjects as needed, then use **Semester Results** to record marks and the official awarded grade. Students see only results belonging to their linked record. **GPA Calculator** is available to every signed-in SRMS role and does not save calculator input. RTU scheme applicability, grade mapping, formulas, rounding, and repeat-attempt policy are described in [RTU academic policy](docs/rtu-academic-policy.md).

## Migrating existing records

Back up the database and legacy text file first. Import is additive: it recalculates totals and grades using the existing grading rules, skips IDs already in the database, and does not delete or overwrite database rows.

```powershell
cd frontend
python manage.py migrate
python manage.py import_legacy_results --dry-run
python manage.py import_legacy_results
```

Use `--source PATH` for a separately secured copy. Keep student data in approved private storage; do not attach it to issues or commit additional copies.

## Roles and data access

- Administrators are Django staff/superusers.
- Faculty accounts need a Faculty StudentProfile.
- Student accounts need a Student StudentProfile linked to their record and can only see that record.
- Only faculty and administrators can create, change, delete, or export records. Deletion uses a CSRF-protected POST form.
- Faculty assignments are controlled by administrators in the profile record. Student create/update/delete/export actions append to an administrator-readable audit log. CSV export is available alongside the original text report.

## Database and deployment

For production, set `DJANGO_DEBUG=false`, a unique random `DJANGO_SECRET_KEY`, and exact comma-separated `DJANGO_ALLOWED_HOSTS`. Configure `DATABASE_URL` for PostgreSQL and install `requirements-postgres.txt`. Production enables secure session/CSRF cookies and HTTPS redirection by default. Set `SECURE_SSL_REDIRECT=false` only when the hosting layer already redirects HTTP to HTTPS. Set `SECURE_HSTS_SECONDS` only after confirming the domain is fully HTTPS. Run migrations as a controlled release step after a backup. See [deployment and operations](docs/deployment.md).

The existing `build.sh` collects static assets and applies migrations. Platforms with separate build/release phases should collect static assets during build and run `migrate` once in release.

## AI assistant

Local aggregate-only guidance works by default. The summary contains no names, IDs, or row-level marks; known record names, IDs, totals, percentages, and marks are redacted from the question before external transmission. An OpenAI-compatible endpoint is used only when the provider, endpoint, model, and key are configured and `SRMS_AI_DATA_SHARING_ALLOWED=true`. Review institutional privacy requirements before enabling transmission. Provider failures fall back to local guidance.

## Checks

```powershell
cd frontend
python manage.py makemigrations --check --dry-run
python manage.py check
python manage.py test
```
