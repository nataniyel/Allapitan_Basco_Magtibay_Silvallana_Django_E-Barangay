# Barangay e-Services - Document Request Portal (Django)

Residents request a barangay clearance or certificate online, sign in with an
emailed 6-digit code (no passwords), and claim the document at the Barangay
Hall using a QR stub. Barangay staff review requests in a simple queue.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

python manage.py makemigrations accounts documents
python manage.py migrate
python manage.py seed_demo        # document types + demo accounts + sample requests
python manage.py runserver
```

Open http://127.0.0.1:8000/

| Role     | Sign in with                | How                                    |
|----------|-----------------------------|----------------------------------------|
| Resident | `juan@example.com`          | "Sign In" > resident > code            |
| Staff    | `staff@barangay.gov.ph`     | "Sign In" > barangay staff > code      |

While developing, the code is shown on the verify screen (demo mode) and also
printed in the terminal. Demo mode turns off automatically when `DJANGO_DEBUG=False`.

Admin site (needs a password): `python manage.py createsuperuser` then `/admin/`.
Use it to edit document types, fees and requirements, and to add staff accounts
(tick "barangay staff").

## What is where

```
config/        settings, urls
accounts/      custom user (email login), emailed one-time codes, sign in/up views
documents/     document types, requests, status log, QR stub, resident + staff views
templates/     all pages (base, partials, accounts, documents, staff)
static/        css/app.css, js/app.js
private_media/ uploaded IDs (NOT publicly served; staff-only view)
```

## Pages

Public: Home, Services & Fees, How It Works, Track a Request, Data Privacy Notice  
Auth: Sign In (resident / staff), Sign Up, Verify code  
Resident: My Requests, New Request (3 steps), Request detail with QR stub (printable)  
Staff: Request Queue (search, scan QR, filter), Review & update status

## Going live checklist

1. Set environment variables (see `.env.example`): secret key, `DJANGO_DEBUG=False`,
   allowed hosts, real SMTP email settings, barangay name/address/phone.
2. Use PostgreSQL or keep SQLite for a small barangay; back up `db.sqlite3` and `private_media/`.
3. `python manage.py collectstatic` and serve static files (WhiteNoise or your web server).
4. Serve over HTTPS. Run with gunicorn/uwsgi behind nginx.
5. Have your Data Protection Officer review `templates/documents/privacy.html`.
6. Consider adding rate limiting (e.g. django-ratelimit) on sign-in and the track page.
