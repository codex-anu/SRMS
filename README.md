# Student Result Management System (SRMS)

A Django-based Student Result Management System for managing student records, academic terms, semester results, RTU-oriented SGPA/CGPA calculations, and academic reports.

> **Active development:** SRMS 2.0 is available on `feature/srms-2.0`. The default `main` branch currently contains an earlier implementation. Switch to the feature branch to use the setup and functionality described below.

## Features

### Student record management
- Add, view, search, and update student records.
- Validate marks and calculate totals, percentages, and grades.
- Generate unique student IDs.
- View student details and class performance summaries.

### Academic management — SRMS 2.0
- Configure academic terms, semesters, schemes, subjects, maximum marks, and credits.
- Enter semester-wise marks, course status, and awarded grades.
- Calculate SGPA and cumulative CGPA using configured RTU scheme and repeat-attempt policies.
- Store calculation snapshots for traceability.
- Use a standalone GPA calculator without saving calculator input.

### Roles and access control — SRMS 2.0
- Login-based access for administrators, faculty, and students.
- Students can view only results linked to their own profile.
- Faculty access is restricted to assigned student records.
- Administrative management of users, student profiles, terms, and subjects.
- CSRF-protected POST operations for logout and record deletion.

### Reports and AI assistance
- Dashboard metrics, grade distribution, pass/fail rates, and highest/lowest results.
- CSV exports for student and semester results, plus a text class report.
- Audit events for important record operations.
- Optional AI assistant with local guidance fallback. External AI is disabled unless explicitly configured and data sharing is enabled.

## Tech stack

| Layer | Technology |
|---|---|
| Language | Python |
| Web framework | Django 5.2 |
| Local database | SQLite |
| Production database | PostgreSQL |
| Application server | Gunicorn |
| Static files | WhiteNoise |
| Configuration | Environment variables / `.env` |

## Project structure

```text
SRMS/
├── backend/
│   ├── student_result_management_system.py   # Original CLI application
│   └── student_results.txt                    # Legacy sample data
└── frontend/
    ├── manage.py
    ├── requirements.txt
    ├── requirements-local.txt
    ├── requirements-postgres.txt
    ├── build.sh
    ├── srms_project/                          # Django project settings
    └── records/
        ├── migrations/
        ├── services/
        ├── templates/
        ├── static/
        ├── models.py
        ├── views.py
        ├── urls.py
        ├── admin.py
        └── tests.py
```

The `backend/` directory contains the original terminal-based result manager. The `frontend/` directory contains the Django web application.

## Getting started

### Requirements
- Python 3.10 or later
- Git and pip
- SQLite for local development

### 1. Clone and select SRMS 2.0

```bash
git clone https://github.com/codex-anu/SRMS.git
cd SRMS
git checkout feature/srms-2.0
```

### 2. Create a virtual environment

**Windows PowerShell**

```powershell
cd frontend
py -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
cd frontend
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements-local.txt
```

### 4. Configure local environment

Copy the example environment file:

**Windows PowerShell**
```powershell
Copy-Item .env.example .env
```

**macOS / Linux**
```bash
cp .env.example .env
```

The example configuration is intended for local development and uses SQLite. Replace the example secret with a unique development key. Never commit your real `.env` file or production secrets.

### 5. Run migrations and create an administrator

```bash
python manage.py migrate
python manage.py createsuperuser
```

### 6. Start the server

```bash
python manage.py runserver
```

Open **http://127.0.0.1:8000/**.

The administrator can manage users, student profiles, terms, and subjects through Django Admin at **http://127.0.0.1:8000/admin/**. Create faculty and student accounts there, assign their role, and link each student account to the appropriate student record.

## Using the application

1. Sign in with an administrator, faculty, or student account.
2. Administrators configure academic terms and subjects in **Academic Setup**.
3. Faculty and administrators enter semester marks and grades in **Semester Results**.
4. Students view results associated with their linked profile.
5. Use **GPA Calculator** for an independent calculation; its input is not saved.
6. Use available report pages and CSV exports according to the permissions assigned to your role.

The application includes RTU B.Tech CBCS scheme configurations. Always confirm the applicable university scheme, official grade mapping, credits, rounding, and repeat-attempt rules with the institution before treating calculated values as official academic results.

## Importing legacy records

SRMS 2.0 includes a command for importing records from the original text-file format. Back up the database and source file before importing.

Run from the `frontend/` directory:

```bash
python manage.py migrate
python manage.py import_legacy_results --dry-run
python manage.py import_legacy_results
```

Use `--source PATH` to import from a separate file. The import is additive: it skips IDs that already exist and does not delete or overwrite database records. Review the dry-run output before importing.

Student records are confidential. Use institution-approved storage and do not put real student information in public issues, commits, or test fixtures.

## Production deployment

Use PostgreSQL for production or shared multi-worker deployments. Install production dependencies from `frontend/`:

```bash
pip install -r requirements-postgres.txt
```

Set the following environment variables in your hosting provider:

| Variable | Description |
|---|---|
| `DJANGO_DEBUG` | Set to `false` in production |
| `DJANGO_SECRET_KEY` | Unique random key of at least 50 characters |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames |
| `DATABASE_URL` | PostgreSQL connection URL |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated trusted HTTPS origins, where required |
| `SECURE_SSL_REDIRECT` | Keep enabled when HTTPS redirection is supported by the host |
| `SECURE_HSTS_SECONDS` | Enable only after HTTPS is fully verified |

Optional database settings include `DB_CONN_MAX_AGE` and `DB_SSLMODE`.

PostgreSQL URL format:

```text
postgresql://USER:PASSWORD@HOST:5432/DATABASE
```

Keep credentials and API keys in your hosting provider's secret settings. Do not commit them to the repository.

The `frontend/build.sh` script installs PostgreSQL dependencies, collects static files, and applies migrations. If your platform separates build and release phases, collect static files during build and run migrations once during a controlled release after backing up the database. Do not run migrations concurrently from multiple workers.

A typical Gunicorn start command (from `frontend/`) is:

```bash
gunicorn srms_project.wsgi:application
```

Configure your host to use `frontend/` as the application root, install the production requirements, provide the environment variables, and run migrations as a release step.

## AI assistant and privacy

Local aggregate-only guidance is available. External AI use is disabled by default. To configure an OpenAI-compatible provider, set the provider, base URL, model, and API key, then explicitly enable data sharing:

```env
SRMS_AI_DATA_SHARING_ALLOWED=true
```

Enable external sharing only after reviewing institutional privacy requirements and obtaining the necessary authorization. Keep API keys secret. The application includes redaction of known student identifiers and result values before external transmission, but this does not replace a privacy review.

## Run checks

Run from `frontend/`:

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

## Original command-line version

The legacy application can be run from the repository root:

```bash
python backend/student_result_management_system.py
```

It provides a terminal menu for adding, displaying, searching, and updating records, saving/loading results, and exporting a class report.

## Contributing

Contributions, bug reports, and suggestions are welcome.

1. Fork the repository.
2. Create a focused feature branch.
3. Make your changes and add or update tests.
4. Run the checks above.
5. Open a pull request describing the change.

Do not include real student records, database dumps, passwords, API keys, or other confidential information in contributions.

## License

No license file is currently specified. Unless a license is added, the project should not be assumed to grant permission for reuse, modification, or redistribution.

## Author

**Anuj Chandel** · [GitHub @codex-anu](https://github.com/codex-anu)

[Repository](https://github.com/codex-anu/SRMS)
