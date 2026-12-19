# Omnimatrix — AI, Robotics, Research & Innovation Student Club

Omnimatrix is a complete, production-ready web platform for a premier student club focused on Artificial Intelligence, Robotics, Academic Research, and Technological Innovation. Built with Python and Django with a modern, futuristic dark cyber/gothic aesthetic.

---

## ⚡ Tech Stack & Architecture

- **Backend**: Python 3.12 and 3.13 supported; Django 4.2 LTS (with clean upgrade compatibility path for Django 5.2 LTS). PostgreSQL-ready configuration via `psycopg2-binary` and SQLite for local development.
- **Styling**: "Minecraft-meets-futuristic tech club" aesthetic featuring dark green background (`#060b09`), neon green accents (`#19f58b`, hover `#5dffb0`), glassmorphic panels (`rgba(8,16,13,0.72)` with blur), pixel typography (`Pixelify Sans`), Space Grotesk / Inter body, and JetBrains Mono code tags. Responsive and respects `prefers-reduced-motion`.
- **CSS Delivery**: Tailwind CSS CDN is loaded for rapid development and styling. For production deployments with strict CSP headers or offline capability, a standalone Tailwind CLI or Node build pipeline can compile static CSS to `static/css/` alongside `CompressedManifestStaticFilesStorage`.
- **Architecture**: Modular Django app per domain (`core`, `projects`, `ideas`, `events`, `memories`, `community`, `applications`, `accounts`).
- **CMS**: 100% database-driven content managed through a deeply customized in-website Admin Control Center (`/admin-portal/`) and Django Admin suite with tabular inlines, actions, custom filters, and CSV export capabilities.
- **Authentication & RBAC**: Role-based access control with custom `MemberProfile`, Division-scoped permissions, audit logging (`ActivityLog`), lockout protection, and member self-service portal (`/dashboard`).
- **Email Notifications**: Asynchronous non-blocking email engine (`send_templated_email`) with Brevo-compatible SMTP, console backend for dev, `.env.example`, deduplication keys, and `EmailLog` auditing.
- **Calendar & Scheduling**: RFC-5545 `.ics` generation, `TimestampSigner` 7-day signed privacy tokens, and `select_for_update` database race condition prevention.

---

## 🚀 Quickstart Guide

### 1. Environment Setup
```bash
# Clone or navigate to the project directory
cd d:\Projects\Omnimatrix

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment (Optional for SMTP / PostgreSQL)
Copy `.env.example` to `.env` to configure Brevo SMTP or PostgreSQL:
```bash
copy .env.example .env
```
*(By default, development uses the console email backend and SQLite.)*

### 3. Database Migrations
```bash
python manage.py migrate
```

### 4. Seed Database with Comprehensive Sample Data
```bash
python manage.py seed_data
```

This single command populates:
- Site configuration & hero copy
- Animated live counters (`SiteStat`)
- Engineering divisions & core team leads
- Featured projects (e.g. *NeuroVision*, *AutoBot-X*, *ResearchPulse*) with tech tags
- Roadmap concepts & visual stage progress trackers (e.g. *SwarmBot Network*, *EduLens AI*)
- Upcoming Competitions (*Sorting Systems* theme across National Dec/Jan/Feb & International, team leads, squad rosters, and live countdowns)
- Public Idea Submissions (*Accepted*, *Under Review*, *New*)
- Learn & Build Skill Tracks (*Software Languages*, *Hardware*, *AI/ML*, *Others*) across Basic, Intermediate, and Advanced tiers with curated resource links
- Events with 3-tier registration rules (On-site capacity & waitlist, external application, and archived highlights)
- Interview scheduling slots (unbooked and booked)
- Visual archives & digital albums with section breakdowns
- Live club announcements & update feeds
- Demo role accounts across all permission tiers

### 5. Run the Automated Test Suite
```bash
python manage.py test
```
Executes 52 comprehensive unit and integration tests verifying search privacy guarantees, autocomplete JSON suggestions, interview booking race conditions, email outbox delivery, model context serialization/rehydration, deduplication keys, Brevo webhooks, decision hold workflows, interview conflicts, applicant consent, retention anonymization, hot database backups, funnel analytics, and granular RBAC portal clearances.

### 6. Run the Development Server
```bash
python manage.py runserver 127.0.0.1:8008
```
Visit `http://127.0.0.1:8008/` in your browser.

---

## 📬 Reliable Recruitment & Email System (Phases 1–6)

Omnimatrix features a production-grade recruitment and email engine backed by a database-backed `EmailOutbox` queue, asynchronous background delivery, transactional audit logs (`EmailLog`), HMAC-secured Brevo webhooks, decision hold workflows, interview scheduling, applicant data privacy, and SQLite hot backups.

For comprehensive DNS authentication (SPF, DKIM, DMARC), college spam filter guidelines, and Brevo setup, consult **[`docs/EMAIL_SETUP.md`](docs/EMAIL_SETUP.md)**.

### Configuration & Environment Variables
| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `EMAIL_BACKEND` | `django.core.mail.backends.console.EmailBackend` | Dev email backend (`smtp.EmailBackend` in prod) |
| `EMAIL_SEND_IMMEDIATELY` | `True` (dev) / `False` (prod) | In prod (`False`), emails are queued to `EmailOutbox` for background delivery |
| `EMAIL_REPLY_TO` | `recruitment@omnimatrix.club` | Default `Reply-To` header for applicant communications |
| `EMAIL_MAX_ATTEMPTS` | `3` | Max retry attempts for outbox items with exponential backoff (1m, 5m, 30m) |
| `BREVO_WEBHOOK_SECRET` | `""` | HMAC-SHA256 secret for verifying incoming Brevo bounce/spam webhooks |
| `DECISION_HOLD_REQUIRED` | `False` (dev) | When `True`, decision status changes are held until released by Core Leads |
| `APPLICATION_RETENTION_DAYS`| `365` | Days before rejected/completed applications are eligible for anonymization |
| `BACKUP_DIR` | `backups` | Target directory for online SQLite hot backups |
| `BACKUP_KEEP` | `14` | Number of recent database backup snapshots to retain |
| `REQUIRE_2FA_FOR_ADMINS` | `not settings.DEBUG` | Enforces TOTP 2FA for Super Admins and Core Team Leads |

### Background Daemons & Scheduled Tasks (Cron)
```cron
# 1. Asynchronous outbox email sender (runs continuously or on 10s interval)
* * * * * cd /var/www/omnimatrix && /var/www/omnimatrix/venv/bin/python manage.py send_queued_emails >> /var/log/omnimatrix_outbox.log 2>&1

# 2. Automated interview slot reminders (scans 24h and 1h windows every 15 minutes)
*/15 * * * * cd /var/www/omnimatrix && /var/www/omnimatrix/venv/bin/python manage.py send_interview_reminders >> /var/log/omnimatrix_reminders.log 2>&1

# 3. Daily SQLite database hot backup (rotates and prunes snapshots older than 14 days)
0 2 * * * cd /var/www/omnimatrix && /var/www/omnimatrix/venv/bin/python manage.py backup_db >> /var/log/omnimatrix_backup.log 2>&1

# 4. Weekly applicant privacy retention cleaner (anonymizes candidates older than retention threshold)
0 3 * * 0 cd /var/www/omnimatrix && /var/www/omnimatrix/venv/bin/python manage.py anonymize_old_applications --apply >> /var/log/omnimatrix_privacy.log 2>&1
```

### System Health & Monitoring
Authenticated Core Team Leads and Super Admins can monitor queue depth, bounce rates, background worker heartbeat, database backup status, and recent delivery failures in real time via the **System Health Dashboard** at:
`http://127.0.0.1:8008/admin-portal/health/`

---

## 📬 Applicant Email System & Automated Reminders

The applicant lifecycle features a unified email engine (`applications/emails.py`) utilizing `core.services.send_templated_email` with deduplication keys, atomic logging (`EmailLog`), and `.ics` calendar generation.

### Configuration & Environment Variables
| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `APPLICANT_EMAILS_ENABLED` | `True` | Global kill-switch for applicant/interview emails (disable in staging) |
| `SEND_REVIEWED_EMAIL` | `True` | Whether to send preliminary "under review" emails upon review |
| `ONBOARDING_WHATSAPP_URL` | `https://chat.whatsapp.com/...` | Cohort WhatsApp group link in acceptance emails |
| `ONBOARDING_DISCORD_URL` | `https://discord.gg/...` | Discord community invite link in acceptance emails |
| `ONBOARDING_ORIENTATION_DATE` | `Saturday, Nov 28 • 5:00 PM IST` | Orientation schedule in acceptance emails |
| `ONBOARDING_CONTACT_EMAIL` | `recruitment@omnimatrix.club` | Point of contact for onboarding inquiries |

*(Note: Onboarding URLs and dates can also be dynamically configured without server restarts via `SiteConfig` in the Admin Portal or Django Admin.)*

### Periodic Interview Reminders (Cron)
Booked candidates receive automated reminders ~24 hours and ~1 hour before their slot. Set up a cron task to run every 15 minutes:
```cron
*/15 * * * * cd /var/www/omnimatrix && /var/www/omnimatrix/venv/bin/python manage.py send_interview_reminders >> /var/log/omnimatrix_reminders.log 2>&1
```

### Previewing Email Templates
Inspect branded email renderings without sending messages:
```bash
# Terminal preview (plain text + HTML snippet)
python manage.py preview_email shortlisted
python manage.py preview_email accepted
python manage.py preview_email rejected
python manage.py preview_email confirmation
python manage.py preview_email cancellation
```
Authenticated staff can also view live iframe renders at `http://127.0.0.1:8008/apply/email-preview/`.

---

## 🔐 Demo Credentials (Development Use)

| Role | Username | Password | Clearances & Responsibilities |
| :--- | :--- | :--- | :--- |
| **Super Admin / Founder** | `admin` | `Admin@123` | Full access across all apps, user management, site configuration & audit logs |
| **Core Team Lead** | `corelead` | `Demo@123` | Manage content across sections & review student applications |
| **Division Member** | `divmember` | `Demo@123` | Division-scoped contributor (Robotics) — can manage only competitions/projects belonging to their division |
| **Application Reviewer** | `appreviewer` | `Demo@123` | Read & status applications, convert idea submissions to public ideas, schedule interview slots |
| **Content Contributor** | `contributor` | `Demo@123` | Contributor for Events, Announcements & Memories |

---

## 🧭 Platform Sections Overview

1. **Home (`/`)**: Hero banner with futuristic cyber effects, live metrics, "Upcoming Competitions" block with live countdown timers, "Skill Tracks" curriculum preview, featured projects, upcoming events, and highlighted "Join the Matrix" CTA.
2. **Projects (`/projects/`)**: Full showcase of Omnimatrix creations with live category filters, search bar, status tags, tech stacks, GitHub/Demo/Paper links, and media galleries.
3. **Ideas & Roadmap (`/ideas/`)**: Dynamic roadmap detailing concepts moving through stages (*Idea → Research → Prototype → Development → Completed*), progress update timelines, and links to realized projects.
4. **Submit Your Ideas (`/ideas/submit/`)**: Public pitch portal welcoming students to submit concepts. Features spam protection, confirmation emails, and reviewer dashboard (`/ideas/manage/`) with one-click **"Convert to Idea"**.
5. **Upcoming Competitions (`/events/`)**: Tournament section with theme *"Sorting Systems"*, filtering by level (*National / International*), track (*Robotics / AI-ML / Other*), and month. Cards display live countdowns (highlighted if `< 7 days`), team leads, and member rosters. Dedicated detail pages at `/events/competitions/<slug>/`.
6. **Events & Operations (`/events/`)**: 3-tier action system:
   - **Tier 1 (On-Site)**: Direct registration with capacity limits, live remaining spots counter, and automatic waitlisting.
   - **Tier 2 (External)**: Direct link to external hackathon portal.
   - **Tier 3 (Archived/Info)**: View details only with post-event outcome reports.
7. **Learn & Build / Skill Tracks (`/community/skills/`)**: Multi-track engineering curriculum (*Software Languages*, *Hardware*, *AI/ML*, *Others*) broken down into *Basic*, *Intermediate*, and *Advanced* tiers with topics, language tags, and curated external learning links.
8. **Interview Scheduling (`/interview/book/<token>/`)**: Self-service calendar booking for shortlisted applicants using signed expiring tokens (`TimestampSigner`, 7 days, candidate first-name privacy). Atomic race condition protection (`select_for_update`), slot rescheduling/cancellation, and downloadable RFC `.ics` invites.
9. **Site-Wide Instant Search (`Ctrl+K` or `/search/`)**: Quick-action modal with keyboard navigation and live JSON suggestions (`/api/search-suggestions/`). Strictly excludes private applicant data, interview slots, and activity logs.
10. **Join the Matrix (`/apply/`)**: ModelForm application featuring welcoming copy for beginners, optional skill tags with comfort level selectors (*Beginner*, *Intermediate*, *Advanced*), honeypot spam protection, and admin review queue with CSV export.
11. **Team Portal & RBAC (`/login/`, `/dashboard/`)**: Dedicated dashboard for authenticated members displaying role clearances, division scopes, module shortcuts (Competitions, Idea Pitches, Interview Slots, Event Registrations), and recent audit logs.
12. **Queries & FAQ (`/queries/`)**: Public question form with reference IDs (`QRY-0001`), duplicate/rate/honeypot protection, searchable category-filtered FAQ accordions, public Answered Queries feed (first name & category only), team portal reply/assign/promote-to-FAQ workflow, and daily digest command (`python manage.py send_query_digest`).

---

## ☁️ Deploying to Render

This project includes a [render.yaml](render.yaml) Blueprint and [build.sh](build.sh):

- **Build command**: `./build.sh` (`pip install -r requirements.txt`, `collectstatic --no-input`, `migrate`)
- **Start command**: `gunicorn omnimatrix.wsgi:application --bind 0.0.0.0:$PORT --workers 2`
- **Health check path**: `/health/` (returns `{"status": "ok"}` HTTP 200 when database is reachable)
- **Database**: Set `DATABASE_URL` to your PostgreSQL connection string (e.g. Neon or Render Postgres).
- **Static files**: Served automatically via WhiteNoise (`CompressedManifestStaticFilesStorage`).
- **Uploaded media**: Render's local filesystem is ephemeral on restarts/redeploys. Set **either**:
  - S3-compatible storage (AWS S3, Cloudflare R2, Neon Object Storage): `AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_S3_REGION_NAME`, and optional `AWS_S3_ENDPOINT_URL`, **or**
  - Cloudinary: `CLOUDINARY_URL` (requires `django-cloudinary-storage` if used).
- **Required environment variables**: `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `DATABASE_URL`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`, `QUERIES_NOTIFICATION_EMAIL`.
- **Cold-start note (Render Free Tier)**: Free Render web services spin down after inactivity; the first request after idle may take 30–60 seconds to wake up. The site includes a lightweight navigation loading bar and delayed wake-up notice toast for visitors. You can also seed placeholder data once with `python manage.py seed_demo`.

### Repo Hygiene & Rotating Credentials
- Never commit or ship `.env`, `.env.local`, `db.sqlite3`, `backups/`, `media/`, `node_modules/`, or `.neon` (all listed in `.gitignore` and marked `export-ignore` in `.gitattributes`).
- **Rotate credentials**: If `.env`, `.env.local`, database passwords, SMTP keys, or webhook secrets were ever committed, shared, or exposed outside your host environment, immediately rotate `SECRET_KEY`, `DATABASE_URL` password, `EMAIL_HOST_PASSWORD`, `AWS_SECRET_ACCESS_KEY`, and `BREVO_WEBHOOK_SECRET` in Render and your providers.
