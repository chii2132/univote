# NEMSU E-Boto

A Django-based university voting application. HTML templates, CSS, and JavaScript are separated under `templates/` and `static/`. Django authentication and the configured database persist user accounts, elections, candidates, ballots, and audit events.

## Run locally

Python 3.12 or newer is recommended.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Sign in with the superuser, create an election from **Election Settings**, add candidates, then approve student registrations. Students can register at `/register/`; an approved student can cast one ballot while the election is scheduled/open and within its configured voting period. Student-facing results remain hidden until an administrator publishes them.

The local development database is `db.sqlite3` in the project root. Vercel deployments require a persistent PostgreSQL database; SQLite on the serverless filesystem is read-only and cannot store login sessions.

## Election administration

Election Officers can review voter registrations and manage candidates. Administrators can also configure and schedule elections, close voting, publish results, view audit logs, review aggregate turnout, and assign staff roles. Election readiness checks require candidates, approved voters, and a valid future voting window before scheduling. Start/end times gate ballot submission on each request; no background worker is required. Candidate and election details become read-only after voting closes or ballots have been cast.

Completed elections are retained in a read-only archive. Turnout reports show aggregate totals by academic program and year level, suppressing groups with fewer than five currently approved voters; reports never include ballot selections or a voter-to-ballot mapping. Audit logs can be filtered and exported as CSV.

## Configuration and deployment

### Vercel

Vercel detects Django from `manage.py`, uses `eboto.wsgi.application`, collects static assets from `STATIC_ROOT`, and serves them from its CDN. No custom serverless handler is required.

Configure these Vercel project environment variables for **Production**, and for **Preview** if preview deployments need to run:

Use `.env.example` as a key/value template when importing variables. Replace every `REPLACE_WITH_...` placeholder with values from your secret generator, PostgreSQL provider, and private storage provider before importing; the template is not deployable as-is.

- `DJANGO_SECRET_KEY`: a private, randomly generated secret. Do not reuse the development key.
- `DJANGO_DEBUG`: `0`.
- `DATABASE_URL`: the connection URL for a persistent PostgreSQL database. Use the provider's pooled URL for web requests when available.
- Enrollment-proof uploads are disabled on Vercel by default, so a paid object-storage service is not required to deploy. The registration page explains that supporting documents must be requested separately.
- To enable uploads, set `DJANGO_ENABLE_ENROLLMENT_UPLOADS=1` and configure `AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_S3_REGION_NAME` for a private S3-compatible object store.
- `AWS_S3_ENDPOINT_URL`: set this for S3-compatible providers such as Cloudflare R2; leave it unset for AWS S3. Only needed when uploads are enabled.
- `DJANGO_ALLOWED_HOSTS`: optional comma-separated custom domains. Vercel's `VERCEL_URL` and `VERCEL_PROJECT_PRODUCTION_URL` are also added automatically, without allowing arbitrary `vercel.app` subdomains.
- `DJANGO_CSRF_TRUSTED_ORIGINS`: optional comma-separated `https://` origins for custom domains when needed.

If enrollment uploads are enabled, proofs are private documents. Keep the bucket private; the app generates authenticated, time-limited URLs for staff access. Vercel's local function filesystem is ephemeral/read-only, so do not use it for the database or uploaded documents.

Before serving traffic to the new database, apply migrations using the linked Vercel environment:

```powershell
vercel env run -- python manage.py migrate
```

Create the first administrator against that database with:

```powershell
vercel env run -- python manage.py createsuperuser
```

HSTS is enabled for one year on Vercel and includes subdomains by default. Preloading is intentionally disabled; only enable `DJANGO_SECURE_HSTS_PRELOAD=1` after confirming the domain and all subdomains meet browser preload requirements.

The local SQLite database is not copied to the hosted database automatically. If existing accounts or election records must be retained, migrate them deliberately before launch; uploaded proof files also need to be copied to the private object store. Do not export production data into a public repository.

The original browser-only authentication and local-storage records were demo data, not migrated accounts. No demo passwords, voters, elections, or votes are created automatically. The application does not implement email delivery or MFA; configure and independently review production election security before using it for a live election.
