# Omnimatrix Email Infrastructure & Deliverability Guide

This document details the configuration, DNS records, warm-up strategy, and operational procedures for reliable transactional and recruitment email delivery from `omnimatrix.club` via Brevo (formerly Sendinblue).

---

## 1. Domain Authentication & DNS Configuration

To prevent emails from landing in applicant spam folders or being rejected outright by institutional servers, authenticate the `omnimatrix.club` domain with SPF, DKIM, and DMARC.

### A. SPF (Sender Policy Framework)
SPF designates Brevo's mail servers as authorized to send on behalf of `omnimatrix.club`.

- **Type**: `TXT`
- **Host / Name**: `@` (or `omnimatrix.club`)
- **Value**:
  ```text
  v=spf1 include:spf.brevo.com ~all
  ```
  *(If an existing SPF record exists for Google Workspace or Microsoft 365, append `include:spf.brevo.com` prior to `~all`, e.g., `v=spf1 include:_spf.google.com include:spf.brevo.com ~all`)*

### B. DKIM (DomainKeys Identified Mail)
DKIM cryptographically signs outgoing emails, verifying that messages were not forged or tampered with in transit.

- **Type**: `TXT`
- **Host / Name**: `mail._domainkey` (or the selector provided in your Brevo Senders & IP panel)
- **Value**:
  ```text
  k=rsa; p=MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDe...[Key Generated in Brevo Dashboard]...AQAB
  ```

### C. DMARC (Domain-based Message Authentication, Reporting, and Conformance)
DMARC instructs receiving mail servers how to treat messages failing SPF or DKIM checks and sends aggregate reports back to the club administrators.

- **Type**: `TXT`
- **Host / Name**: `_dmarc.omnimatrix.club`
- **Value (Staged Rollout - Monitoring Mode)**:
  ```text
  v=DMARC1; p=none; rua=mailto:dmarc-reports@omnimatrix.club; ruf=mailto:dmarc-forensics@omnimatrix.club; fo=1; pct=100
  ```
- **Value (Enforced Quarantine Mode - After 2 Weeks Clean Monitoring)**:
  ```text
  v=DMARC1; p=quarantine; rua=mailto:dmarc-reports@omnimatrix.club; pct=100
  ```

---

## 2. Sender Address & Reply-To Policies

### A. From Address & Display Name
- **Display Name**: `Omnimatrix`
- **From Address**: `noreply@omnimatrix.club`
- **Configuration**:
  ```python
  DEFAULT_FROM_EMAIL = 'Omnimatrix <noreply@omnimatrix.club>'
  SERVER_EMAIL = 'noreply@omnimatrix.club'
  ```

### B. Reply-To Header
Applicants often reply directly to status update, interview invite, or reminder emails. Sending to an unmonitored `noreply` mailbox without a valid `Reply-To` causes applicant frustration.

The platform automatically sets the `Reply-To` header on all candidate-facing and transactional emails:
1. First priority: `settings.EMAIL_REPLY_TO` (configured in `.env` as `EMAIL_REPLY_TO=recruitment@omnimatrix.club` or `hello@omnimatrix.club`).
2. Second priority: `SiteConfig.get_solo().onboarding_contact_email` or `SiteConfig.get_solo().email` configured via the Admin Portal (`/admin-portal/?tab=site_config`).
3. Fallback: `DEFAULT_FROM_EMAIL`.

Ensure the mailbox designated as `EMAIL_REPLY_TO` is actively monitored by the recruitment committee or forwards to the Core Team Leads.

---

## 3. Deliverability to College & Institutional Domains (`.edu`, `.ac.in`)

University and engineering college spam filters (such as Microsoft 365 Defender, Barracuda, and FortiMail) are notoriously aggressive with incoming emails sent to student accounts (`@college.ac.in`, `@mit.edu`, `@iit.ac.in`).

### Crucial Best Practices
1. **Plain Text Twins**: Every transactional HTML template must have a corresponding `.txt` twin rendered alongside it (`EmailMultiAlternatives`). Omnimatrix implements dual rendering for 100% of recruitment emails.
2. **Neutral Keyword Profile**: Avoid spam triggers such as "URGENT", "ACTION REQUIRED IN 24H", excessive capitalization, or exclamation marks in email subjects.
3. **Escaped Inputs**: Never render raw HTML or untrusted candidate text as `|safe`. All applicant names and comments are strictly HTML escaped.
4. **Calendar Attachment Formatting**: Calendar `.ics` invites must use UTC timestamps (`%Y%m%dT%H%M%SZ`), RFC 5545 compliant CRLF (`\r\n`) line endings, and proper `text/calendar; method=REQUEST` MIME types.
5. **Pre-Announcement Warm-Up**:
   - Before launching an email blast to 500+ student applicants, send a test announcement or welcome email to a pilot batch of 25–50 internal members.
   - Instruct core team members using institutional email addresses to open the email, click the links, and mark the sender as "Not Spam" / "Add to Safe Senders List".
   - Stagger bulk applicant email dispatches using the asynchronous `EmailOutbox` background queue (`send_queued_emails --batch-size 30 --interval 10`) rather than firing all emails concurrently in a single thread.

---

## 4. Brevo Webhook Configuration

Omnimatrix listens for delivery, bounce, spam complaint, and unsubscribe events via an HMAC-secured webhook endpoint.

### Step-by-Step Setup
1. Log into your **Brevo Dashboard** (`https://app.brevo.com`).
2. Navigate to **Transactional** → **Settings** → **Webhooks**.
3. Click **Add a new webhook**.
4. Configure the following fields:
   - **URL to track**: `https://omnimatrix.club/webhooks/brevo/`
   - **Events to track**:
     - *Delivered*
     - *Hard bounce*
     - *Soft bounce*
     - *Complaint / Spam*
     - *Unsubscribed*
     - *Blocked*
5. Copy the generated **Webhook Signing Secret** or provide your own authorization token.
6. Add the secret to your production environment configuration (`.env`):
   ```bash
   BREVO_WEBHOOK_SECRET=your_secret_signing_key_here
   ```

### Webhook Event Handling in Omnimatrix
- **Hard Bounce**: Marks the application's `email_status='bounced'`, records `EmailLog(bounce_type='hard')`, and flags the applicant record in the Admin Portal so reviewers can correct the email address.
- **Soft Bounce**: Increments bounce attempts. If soft bounces persist across 3 consecutive attempts, marks `email_status='bounced'`.
- **Spam Complaint**: Marks `email_status='complained'` and automatically adds the email to `EmailSuppression` to prevent all future outreach.
- **Unsubscribe**: Creates an entry in `EmailSuppression`. Suppresses all non-essential club announcements and newsletters while keeping direct interview and decision notifications functional.

---

## 5. Unsubscribe & Compliance

- **Transactional Emails**: Direct application status updates, interview slot confirmations, and slot cancellations do not require an unsubscribe link under CAN-SPAM / GDPR because they are 100% transactional.
- **Non-Essential Emails**: Event announcements, newsletters, and pitch status notices automatically include a one-click unsubscribe URL (`/email/unsubscribe/<signed_token>/`) and RFC 8058 compliant `List-Unsubscribe` headers.

---

## 6. Pre-Launch Deliverability Checklist

Before opening the recruitment portal to external applicants, verify the following:

- [ ] DNS propagation verified for SPF: `nslookup -type=TXT omnimatrix.club` includes `spf.brevo.com`.
- [ ] DNS propagation verified for DKIM: `nslookup -type=TXT mail._domainkey.omnimatrix.club`.
- [ ] DNS propagation verified for DMARC: `nslookup -type=TXT _dmarc.omnimatrix.club`.
- [ ] Brevo API / SMTP credentials tested with `python manage.py preview_email shortlisted`.
- [ ] Production `.env` contains:
  - [ ] `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`
  - [ ] `EMAIL_HOST=smtp-relay.brevo.com`
  - [ ] `EMAIL_PORT=587`
  - [ ] `EMAIL_USE_TLS=True`
  - [ ] `EMAIL_HOST_USER=<brevo_account_login>`
  - [ ] `EMAIL_HOST_PASSWORD=<brevo_smtp_master_key>`
  - [ ] `BREVO_WEBHOOK_SECRET=<webhook_secret>`
  - [ ] `EMAIL_REPLY_TO=recruitment@omnimatrix.club`
  - [ ] `EMAIL_SEND_IMMEDIATELY=False` (enables database outbox queue)
- [ ] Background daemon worker active: `python manage.py send_queued_emails --loop --interval 10`
- [ ] Crontab scheduled for reminders: `python manage.py send_interview_reminders` (every 15 minutes)
- [ ] Crontab scheduled for daily database backups: `python manage.py backup_db` (daily at 02:00)
- [ ] Admin Portal Health Dashboard checked at `/admin-portal/health/` (all metrics green).
