# Digital Seva Kendra / CSC Center

A Django application for a local CSC/cyber center: public service information, customer accounts, service applications, document uploads, appointments, manual UPI/cash payment verification, receipts, notifications, admin operations, reports, government schemes, jobs, gallery, downloads and reviews.

## Citizen-first interface refresh

The public website and admin dashboard use a calmer, locally familiar visual system: warm sandalwood surfaces, kumkum and saffron accents, and turmeric-gold success states (no green or blue). Light and dark appearance preferences are available. The interface uses larger form controls and touch targets, simpler navigation, a plain-language homepage story, a three-step service guide, and shared loading feedback for navigation and form submissions. The site now includes a persistent English/Hindi/Marathi language selector, with translated shared navigation, footer notices, homepage introduction, sign-in and registration screens, service discovery, service details, application tracking and the customer application list. Database-managed service names/descriptions, uploaded content, most admin screens and some deeper workflow forms still display in the language entered by staff or in their existing default language.

The footer includes practical online-safety guidance and clarifies that Digital Seva Kendra is an independent service centre, not a government department. Government authorities retain control over approvals, official fees and processing times. Hard-coded customer/experience counts were removed from the About page so the site does not publish unverified statistics.

## Production-ready changes in this version

- Public informational pages no longer require login.
- Password-reset templates are included.
- Applications receive a customer-facing number such as `DSK-20261008-000123`.
- Application status history, customer notifications and admin audit logs are stored.
- Appointment double-booking is blocked for active slots.
- Customer documents are served through an authenticated download endpoint instead of exposing direct file URLs.
- Document verification has pending/verified/rejected states.
- Manual UPI/cash is the default payment flow and does not add gateway fees.
- Razorpay is optional and only enabled when explicitly configured.
- Email supports free HTTP providers (Brevo/Resend) and a console fallback for development.
- Render no longer provisions its expiring free PostgreSQL database; provide an external PostgreSQL `DATABASE_URL` such as a free Supabase project.
- Cloudinary is optional locally and becomes the media backend when credentials are configured.
- Demo/test people, fake jobs, fake payment numbers and known test credentials were removed.
- Sitemap now covers public pages and service detail URLs.
- Gallery editing is supported in the custom admin dashboard.
- `.env.example` documents configuration.

## Local setup

1. Create a virtual environment.
2. Install `requirements.txt`.
3. Copy `.env.example` to `.env` and set a `SECRET_KEY`.
4. Leave `DATABASE_URL` empty for local SQLite.
5. Run:

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

6. Open `/admin/` and configure **Business Information**, **Payment Settings**, services, charges and required documents.

No fake business/customer data is seeded automatically.

## Free-first production setup

Recommended architecture:

- Render Free web service
- External free PostgreSQL provider (for example Supabase Free)
- Cloudinary Free for media
- Brevo Free or Resend Free for transactional email
- Manual UPI/cash verification as the default payment path

Free services have quotas, inactivity limits or other conditions. They should not be treated as an unlimited production SLA.

## Email

Set `EMAIL_PROVIDER=brevo` and `BREVO_API_KEY`, or `EMAIL_PROVIDER=resend` and `RESEND_API_KEY`. Keep `EMAIL_PROVIDER=console` for local development. Password reset uses the same provider abstraction.

## Payments

`PAYMENT_GATEWAY=manual` is the free-first default. Customers submit UPI transaction details/UTR or choose cash; staff verifies the payment and then marks it paid. Receipts are generated after verification.

Razorpay remains optional and payment processing fees are set by the provider. If enabled, configure the key ID, key secret and webhook secret. The webhook accepts only requests with a valid HMAC signature, verifies captured status/currency/amount against the stored order total, and is idempotent for duplicate captured events. Configure the same webhook secret in the provider dashboard before enabling event delivery.

## Sensitive documents

Customer identity documents are application-private. Use the protected document download route and keep production media storage private where the chosen provider supports it. Do not expose raw document URLs in customer-facing templates.

## Deployment

**Deployment error triage:** See [`DEPLOYMENT_ERROR_FIX.md`](DEPLOYMENT_ERROR_FIX.md) for the `Cannot resolve keyword 'published' into field` error reported by the Render service and how to verify that Render is deploying this project rather than a different/older repository revision.


The included `render.yaml` expects `DATABASE_URL` to be supplied manually. Do not use Render's expiring free Postgres for permanent customer records. Configure Cloudinary and an email provider in the Render environment.

## Operational checklist

Before opening the site to customers:

- Configure real business details and remove placeholders.
- Configure the actual UPI QR/UPI ID and payment instructions.
- Verify every advertised CSC/government service is actually authorized and offered by the center.
- Verify government scheme/job links and dates before publishing.
- Create a real superadmin account and disable/delete unused accounts.
- Configure external PostgreSQL and backups.
- Configure Cloudinary/private document storage.
- Configure a free transactional email provider.
- Set `DEBUG=False`.
- Set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` to the real domain.
- Run migrations and `collectstatic`.
- Test registration, password reset, application submission, document upload/download, appointment booking, payment submission/verification, receipt generation and admin permissions on mobile and desktop.

## Authentication and application security

The app uses Django's session authentication and password hashing, with CSRF-protected forms, HTTP-only/Lax session cookies, role checks for administrative pages, and audit events for login, logout, registration, social sign-in and profile changes. Password login, Django admin login, registration, password reset, Google OAuth and public application tracking are database-rate-limited; the counter keys are HMAC fingerprints rather than raw IP addresses or account identifiers. The database table is shared by app workers and does not require Redis.

### Google sign-in (free)

1. In the Google Cloud Console, create/select a project, configure the OAuth consent screen, and create an OAuth **Web application** client. Configure the correct authorized origin and callback URI. Google does not charge for the OAuth protocol itself, but its account/setup policies apply.
2. Set `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, and `GOOGLE_OAUTH_REDIRECT_URI` in your local `.env` or deployment environment. The callback must exactly match the redirect URI registered with Google (for local development, use `http://localhost:8000/auth/google/callback/`).
3. Restart the app and use **Continue with Google**. Existing password accounts are deliberately not auto-linked by matching email; sign in with the password account first and use **Profile → Connect Google**.

OAuth uses one-time session state and PKCE, exchanges the authorization code server-side, retrieves identity through Google's HTTPS userinfo endpoint, and requires a verified email. If the client ID/secret are absent, password authentication continues to work.

### Encryption at rest and file migration

New application document uploads are encrypted with Fernet authenticated encryption before being written to the configured local or Cloudinary media backend (new files are stored under `encrypted-documents/`). The key is read from `FILE_ENCRYPTION_KEY`; if unset, a domain-separated key is derived from `SECRET_KEY`. For production, configure a dedicated Fernet key and keep it stable in secret management/backups; losing or changing it makes encrypted documents unreadable. Generate one with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

After deploying the new code, back up your media and database, set the key, then migrate legacy unencrypted uploads:

```bash
python manage.py migrate
python manage.py encrypt_existing_documents --dry-run
python manage.py encrypt_existing_documents
```

The command keeps legacy files in place if encryption fails. Existing legacy documents remain readable until migrated. Database encryption-at-rest is provided by the chosen database host/disk, not by Django itself; choose a provider/plan with at-rest encryption and use PostgreSQL TLS (`DB_SSL=True`) in production. The application cannot make a provider encrypt its disks by itself.

### Production checklist

- Keep `DEBUG=False`, use a long random `SECRET_KEY`, set exact `ALLOWED_HOSTS`, and set HTTPS `CSRF_TRUSTED_ORIGINS`.
- Use HTTPS end-to-end, set `BASE_URL` and `GOOGLE_OAUTH_REDIRECT_URI` to HTTPS, and configure a trusted TLS proxy. Do not set `RATE_LIMIT_TRUST_X_FORWARDED_FOR=True` unless your ingress proxy strips/sets that header and is trusted.
- Use PostgreSQL rather than SQLite for multi-worker deployment, run `python manage.py migrate`, `python manage.py check --deploy`, and `python manage.py test` during release.
- Configure regular encrypted backups and retain `FILE_ENCRYPTION_KEY` separately from the database/media backup. Restrict staff accounts and audit-log access; use separate named accounts instead of sharing administrator credentials.
- `RateLimitBucket` uses the database and needs cleanup; the app opportunistically removes expired counters. At high traffic, use edge/WAF limits in addition to application limits.
- Logs avoid passwords/tokens. Review operational logs and set log retention/access controls. Application-level encryption of documents does not replace disk/database encryption or least-privilege storage controls.

---

## Wake-up loader (hides Render's "Service waking up" page)

Render's free web services sleep after 15 minutes without traffic, and Render shows its own
wake-up page while they start. That page cannot be customised, so the project ships a tiny
**static site** (`loader/index.html`, deployed as `digital-seva-kendra-loader` via `render.yaml`).
Static sites never sleep. The loader shows "Application loading…", polls
`/healthz/?deep=1` on the Django service (which also wakes the database), and redirects the
visitor as soon as the site answers.

**Use the loader URL as the public address** (e.g. `https://digital-seva-kendra-loader.onrender.com`,
or a custom domain pointed at the static site) for QR codes, social profiles, WhatsApp
shares and Google Business listings. Deep links work: `…loader…/services/` opens `/services/`
on the main site after the wake-up.

Notes
- If the Django service URL differs from `https://digital-seva-kendra.onrender.com`, change the
  `SITE` constant at the top of the script in `loader/index.html`.
- `/healthz/` must stay reachable without login and keep its `Access-Control-Allow-Origin`
  header, otherwise the loader cannot read the answer.
- Someone who opens the Django URL directly (old bookmark, Google result) still gets Render's
  own page. To avoid that entirely, keep the service awake with a free uptime monitor
  (e.g. UptimeRobot, 5-minute interval) pinging `https://digital-seva-kendra.onrender.com/healthz/`.
  Render gives 750 free instance hours per workspace per month; one always-on service uses
  about 744, so this only fits if it is your only free web service.


## Customer workflow upgrades

### Document checklist and private locker

- `/document-checklist/` lets a customer select a service and see its `RequiredDocument` checklist. Signed-in customers also see which names match their private locker.
- `/document-locker/` stores customer documents separately from an application, using the existing encrypted document storage backend. Customers can download or remove only their own files.
- Configure `FILE_ENCRYPTION_KEY` and keep it backed up. Locker files use the same key and encrypted storage approach as existing application uploads.

### OCR application prefill

The application form includes a document assistant that reads JPG/PNG/TIFF/WEBP images and text PDFs; scanned PDFs are rendered via Poppler and read by Tesseract (first three pages). OCR is local to the web container and extracted text is returned to the signed-in customer, not stored. Suggested name, phone, email and address fields are editable and must be reviewed before submission. Deploy with the provided Dockerfile to include `tesseract-ocr` and `poppler-utils`; on a host without those binaries, OCR returns a clear setup message. Optional `TESSERACT_CMD` and `TESSERACT_LANG` configure the engine; the provided Docker image installs English and Marathi language data (`eng+mar`).

### SMS notifications (Fast2SMS only)

Automated application-status updates, appointment updates and scheduled reminders use `FAST2SMS_API_KEY` only. No external WhatsApp messaging provider is configured, so you do not need an SMS sender number or paid WhatsApp sender account. Customers explicitly opt in using an unchecked SMS-consent checkbox on the appointment/application form; messages and reminders are not sent without consent. When `FAST2SMS_API_KEY` is missing, the app records `not_configured` instead of pretending a message was sent. Delivery attempts are logged and use idempotency keys to avoid duplicate reminders.

The API key itself is free, but SMS delivery is not permanently free: Fast2SMS currently advertises ₹50 test credit for new accounts, then charges per sent SMS from its prepaid wallet (currently a minimum ₹100 recharge). Check the live Fast2SMS dashboard for current rates and account requirements. The current integration uses Quick SMS (`route=q`), which also requires Quick API Access to be enabled and the account's cumulative recharge to reach ₹100. For zero ongoing messaging cost, leave `FAST2SMS_API_KEY` unset; automated SMS dispatches will be recorded as `not_configured`, and customers can still check application status in the portal.

WhatsApp contact buttons on the public website remain as click-to-chat links. Those open the customer's WhatsApp app for a human-initiated conversation and do not send automated notifications or require an API sender.

### Appointment availability

`/appointment/available-slots/?date=YYYY-MM-DD` returns 15-minute slots from 09:00–17:00, with already-booked slots marked unavailable. The booking form refreshes the slot calendar when a date is picked; server-side form validation (including the 15-minute increment) and the database uniqueness constraint remain authoritative. Appointment bookings and staff edits to status/date/time can trigger notifications.

### QR-verifiable receipts

Paid receipt PDFs now include a signed QR verification URL. `/receipt/verify/<token>/` checks the signature, receipt number, payment state and application record; it does not expose customer phone/email/address.

### Scheduled job feed and reminders

Run `python manage.py refresh_job_feed` to scrape external job sources and persist the result in `JobFeedSnapshot`. The web app reads that shared PostgreSQL snapshot, so web and cron processes do not depend on separate in-memory caches. Run `python manage.py send_pending_reminders` for stale pending applications and next-day appointments. Pending applications are reminded at most once per ISO week while they remain in the same status; appointment reminders are keyed to each appointment date. `python manage.py run_scheduled_tasks` runs both jobs independently, so a scrape failure does not suppress customer reminders. The Render Blueprint includes a Cron service scheduled every six hours; Render cron jobs are separately billed and currently have a minimum monthly charge, so remove that service if you prefer another scheduler. See [Render Cron Jobs](https://render.com/docs/cronjobs).

### Form time measurement

The application form records elapsed time from the form GET to a successful submit, grouping submissions by whether the OCR assistant was used. Admins can view `/form-efficiency/`, which reports manual and OCR-assisted averages and an observed time difference when both groups contain data. Use a sufficiently large, representative sample and compare manual vs OCR-assisted averages; the instrumentation is not a controlled experiment and should not be presented as causal proof until evaluated.

### CI and Docker

- `Dockerfile` installs PostgreSQL client build tools, Tesseract and Poppler, then runs migrations, collects static assets and starts Gunicorn.
- `docker-compose.yml` starts Django with PostgreSQL and persistent media volumes. Copy `.env.example` to `.env` before running `docker compose up --build`.
- `.github/workflows/ci.yml` compiles Python, runs Django checks, checks for migration drift, and runs the test suite on push and pull request.
- `core/views/` now splits the former monolithic `views.py` into authentication, public, dashboard, applications, payments, reports, system and shared helper modules. `core.views` re-exports them to keep the URL configuration stable.

## Design system: Indian-inspired palette (light + dark)

No green or blue is used anywhere. Colours live in `static/css/citizen-theme.css` (public site) and
`static/css/dashboard-citizen.css` (admin dashboard). Open `design/palette-preview.html` to preview
both modes (append `#dark` to the URL for dark mode).

| Role | Light | Dark | Notes |
|------|-------|------|-------|
| Page background | `#FFF8EE` sandalwood | `#1B0F12` deep wine | cards `#FFFFFF` / `#2D1B20` |
| Body text | `#2A1519` | `#FBF1E8` | 16:1 contrast |
| Primary (links, headings accent) | `#A31D4F` kumkum-rani | `#FF8FB3` | `--neon-magenta` |
| Accent (focus, highlights) | `#B8470B` saffron | `#FFB15E` | `--neon-cyan` |
| Button gradient | `#C2490B` → `#A31D4F` | `#B8490E` → `#9E2350` | white text, 4.9:1+ |
| Success / paid / confirmed | turmeric gold `#FFF3C9` / `#5B4300` | `#3E3314` / `#FFEBAF` | plus a ✓ symbol |
| Warning / pending | `#FFE7D0` / `#7A3200` | `#4A2A15` / `#FFDDBE` | plus a ⏳ symbol |
| Error / cancelled | `#FDE3E3` / `#7F1522` | `#4A2024` / `#FFD9DB` | plus a ✕ symbol |
| Info | plum `#F6E8F7` / `#55205F` | `#3A2340` / `#F0D8F4` | |

Legacy variable names (`--neon-cyan`, `--neon-magenta`, ...) are kept so existing templates keep working.
Every text/background pair meets WCAG AA (4.5:1). Status is never conveyed by colour alone.


## Citizen-facing service catalogue and account profiles

The citizen portal now includes searchable services, grouped required-document lists, searchable official government portals, service-charge visibility (unpublished charges show “Confirm at centre”), improved application tracking, a private document locker, a profile-photo option, and a measured form-efficiency report. Migration `0037_user_profile_image` adds the optional profile image field. Migration `0038_seed_citizen_services` adds common assistance service entries and the Aadhaar checklist supplied by the centre. Review the seeded services in the admin dashboard and deactivate any service that the centre does not currently provide.

Official portal links are external references. Applicants should confirm current eligibility, forms, fees and document rules on the department's own site before submitting.

## Production security

- Keep `DEBUG=False` in Render. The application also forces debug mode off whenever Render's `RENDER_EXTERNAL_HOSTNAME` or `RENDER_SERVICE_ID` is present, even if an old environment variable says otherwise.
- The detailed Django debug page must never be exposed publicly. If a debug page has been exposed, inspect and rotate credentials if any sensitive values were visible or logged.
- Apply database migrations during deployment before accepting traffic.
- Do not put production secrets, database dumps, customer files or uploaded application documents in Git or project ZIPs.

## Profile images

Customers can add or replace their profile photo from My Profile. JPG, PNG and WebP images are accepted, maximum 5 MB. The profile image is stored through the configured media storage backend.


## Rebranding and compatibility

The public identity is now **Digital Seva Kendra** and the selected text-free symbol is stored at `static/images/digital-seva-mark.png`. The Django Python packages are `config` and `core`. The historical Django app label and PostgreSQL Compose identifiers are intentionally retained so existing tables, migrations, local database volumes, encrypted document files and previously issued receipt QR codes continue to work. They are internal compatibility identifiers, not visible brand names.

The Render blueprint now uses `digital-seva-kendra` service names. Before deploying, make sure the corresponding Render service hostname exists and update the Google OAuth redirect URI in the Google Cloud console to match the deployed domain.

## Language support (English, Hindi and Marathi)

The site uses Django internationalization. The language selector in the header saves the visitor's choice in the `django_language` cookie and applies it across requests. English is the default; Hindi and Marathi catalogs live in `locale/hi/LC_MESSAGES/django.po` and `locale/mr/LC_MESSAGES/django.po`.

When running locally, install GNU gettext and compile the catalogs before starting Django:

```bash
python manage.py compilemessages -l hi -l mr
```

The Docker image installs gettext and compiles these catalogs during the image build. The primary customer-facing journeys listed above are translated. Service names, descriptions and other admin-managed database content remain exactly as entered by the administrator; fully translating those requires storing locale-specific values in the database rather than automatically translating official or customer-entered content.


## Repairing a database created under the old app label

If `python manage.py migrate` fails with
`InconsistentMigrationHistory: Migration admin.0001_initial is applied before its dependency core.0001_initial`,
the database still carries the pre-rebrand app label. Nothing needs to be deleted:

1. Take a Neon backup branch (or `pg_dump`) first.
2. `python manage.py repair_migration_history` – dry run, shows exactly what would change.
3. `python manage.py repair_migration_history --apply` – renames old tables/content types/migration rows to `core` in one transaction.
4. `python manage.py migrate --plan`, then `python manage.py migrate`.

On Render you can set `AUTO_REPAIR_MIGRATIONS=True` for a single deploy instead (set it back to `False` afterwards).
Do not change the key-derivation string in `core/storage.py` – it protects already-encrypted documents.
