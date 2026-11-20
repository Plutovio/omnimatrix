import hashlib
import logging
from datetime import datetime
from datetime import timezone as dt_timezone
from django.conf import settings
from django.core.signing import TimestampSigner
from django.utils import timezone

from core.services import send_templated_email
from core.models import SiteConfig
from accounts.models import MemberProfile

logger = logging.getLogger(__name__)


def generate_booking_token(application):
    """Generates a secure signed token valid for 7 days for interview booking."""
    signer = TimestampSigner()
    return signer.sign(str(application.id))


def generate_verification_token(application):
    """Generates a secure signed token valid for 3 days for email verification."""
    signer = TimestampSigner()
    return signer.sign(f"verify:{application.id}")


def get_reviewer_display_name(reviewer_profile):
    """Returns a clean display name for a reviewer profile."""
    if not reviewer_profile:
        return None
    if getattr(reviewer_profile, 'team_member', None) and reviewer_profile.team_member.name:
        return reviewer_profile.team_member.name
    if getattr(reviewer_profile, 'user', None):
        return reviewer_profile.user.get_full_name() or reviewer_profile.user.username
    return "Reviewer"


def build_booking_link(application):
    """Constructs the full absolute booking link for an applicant."""
    site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008').rstrip('/')
    token = generate_booking_token(application)
    return f"{site_url}/apply/interview/book/{token}/"


def build_verification_link(application):
    """Constructs the full absolute verification link for an applicant."""
    site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008').rstrip('/')
    token = generate_verification_token(application)
    return f"{site_url}/apply/verify-email/{token}/"


def build_ics_data(slot, application, host='omnimatrix.club'):
    """Generates RFC 5545 compliant .ics calendar content in UTC with CRLF."""
    dt_start = slot.start_time.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dt_end = slot.end_time.astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    now_str = timezone.now().astimezone(dt_timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def escape_ics(text):
        if not text:
            return ''
        return str(text).replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\n', '\\n').replace('\r', '')

    summary = escape_ics(f"Omnimatrix Candidate Interview ({application.name})")
    description = escape_ics("Omnimatrix recruitment discussion and technical walkthrough.")
    location = escape_ics(slot.location_or_link)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Omnimatrix//Interview Schedule//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:REQUEST",
        "BEGIN:VEVENT",
        f"UID:omnimatrix-interview-{slot.id}@{host}",
        f"DTSTAMP:{now_str}",
        f"DTSTART:{dt_start}",
        f"DTEND:{dt_end}",
        f"SUMMARY:{summary}",
        f"DESCRIPTION:{description}",
        f"LOCATION:{location}",
        "STATUS:CONFIRMED",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(lines) + "\r\n"


def send_application_status_email(application, old_status=None, send_email=True):
    """
    Central dispatcher for application status change emails.
    Called by change_status() and admin actions.
    """
    if not send_email:
        logger.info(f"Email suppressed for application #{application.id} ({application.status})")
        return 'skipped_suppressed'

    if not application.email:
        logger.warning(f"Application #{application.id} has no email address. Skipping status email.")
        return 'skipped_no_email'

    if getattr(application, 'email_status', 'ok') in ('bounced', 'complained'):
        logger.warning(f"Application #{application.id} email {application.email} is {application.email_status}. Skipping.")
        return 'skipped_bounced'

    if old_status is not None and old_status == application.status:
        return 'skipped_no_change'

    first_name = application.name.split()[0] if application.name else 'Candidate'
    status_time = application.status_changed_at if hasattr(application, 'status_changed_at') and application.status_changed_at else timezone.now()
    epoch = f"{int(status_time.timestamp())}_{getattr(status_time, 'microsecond', 0)}"

    if application.status == 'shortlisted':
        return send_interview_invite(application)

    elif application.status == 'accepted':
        try:
            config = SiteConfig.get_solo()
        except Exception:
            config = None

        whatsapp_group_url = getattr(config, 'whatsapp_group_url', '') or getattr(settings, 'ONBOARDING_WHATSAPP_URL', '')
        discord_invite_url = getattr(config, 'discord_invite_url', '') or getattr(settings, 'ONBOARDING_DISCORD_URL', '')
        orientation_date = getattr(config, 'orientation_date', '') or getattr(settings, 'ONBOARDING_ORIENTATION_DATE', '')
        contact_email = getattr(config, 'onboarding_contact_email', '') or getattr(settings, 'ONBOARDING_CONTACT_EMAIL', 'recruitment@omnimatrix.club')
        assigned_div_name = application.assigned_division.name if application.assigned_division else None

        context = {
            'first_name': first_name,
            'application': application,
            'assigned_division_name': assigned_div_name,
            'whatsapp_group_url': whatsapp_group_url,
            'discord_invite_url': discord_invite_url,
            'orientation_date': orientation_date,
            'contact_email': contact_email,
        }

        dedup_key = f"status:{application.id}:accepted:{epoch}"
        sent = send_templated_email(
            recipient=application.email,
            subject="Welcome to Omnimatrix 🎉",
            html_template="emails/application_accepted.html",
            text_template="emails/application_accepted.txt",
            context=context,
            email_type='application_status',
            dedup_key=dedup_key,
            application=application,
        )
        return 'queued' if sent else 'skipped_duplicate'

    elif application.status == 'waitlisted':
        context = {
            'first_name': first_name,
            'application': application,
        }
        dedup_key = f"status:{application.id}:waitlisted:{epoch}"
        sent = send_templated_email(
            recipient=application.email,
            subject="Your Omnimatrix application: you're on our waitlist",
            html_template="emails/application_waitlisted.html",
            text_template="emails/application_waitlisted.txt",
            context=context,
            email_type='application_status',
            dedup_key=dedup_key,
            application=application,
        )
        return 'queued' if sent else 'skipped_duplicate'

    elif application.status == 'rejected':
        context = {
            'first_name': first_name,
            'application': application,
        }
        dedup_key = f"status:{application.id}:rejected:{epoch}"
        sent = send_templated_email(
            recipient=application.email,
            subject="Your Omnimatrix application: update",
            html_template="emails/application_rejected.html",
            text_template="emails/application_rejected.txt",
            context=context,
            email_type='application_status',
            dedup_key=dedup_key,
            application=application,
        )
        return 'queued' if sent else 'skipped_duplicate'

    elif application.status == 'reviewed':
        if not getattr(settings, 'SEND_REVIEWED_EMAIL', True):
            return 'skipped'

        context = {
            'first_name': first_name,
            'application': application,
        }
        dedup_key = f"status:{application.id}:reviewed:{epoch}"
        sent = send_templated_email(
            recipient=application.email,
            subject="Omnimatrix Application: Under Review",
            html_template="emails/application_reviewed.html",
            text_template="emails/application_reviewed.txt",
            context=context,
            email_type='application_status',
            dedup_key=dedup_key,
            application=application,
        )
        return 'queued' if sent else 'skipped_duplicate'

    return 'skipped'


def send_interview_invite(application, resend=False):
    """Sends shortlisted candidate an invitation email containing their signed booking link."""
    if not application.email:
        return 'skipped_no_email'

    if getattr(application, 'email_status', 'ok') in ('bounced', 'complained'):
        return 'skipped_bounced'

    first_name = application.name.split()[0] if application.name else 'Candidate'
    booking_link = build_booking_link(application)
    status_time = application.status_changed_at if hasattr(application, 'status_changed_at') and application.status_changed_at else timezone.now()
    epoch = f"{int(status_time.timestamp())}_{getattr(status_time, 'microsecond', 0)}"

    if resend:
        now_epoch = int(timezone.now().timestamp())
        dedup_key = f"invite:{application.id}:{epoch}:resend:{now_epoch}"
    else:
        dedup_key = f"invite:{application.id}:{epoch}"

    context = {
        'first_name': first_name,
        'application': application,
        'booking_link': booking_link,
    }

    sent = send_templated_email(
        recipient=application.email,
        subject="You're shortlisted for Omnimatrix: pick your interview slot",
        html_template="emails/application_shortlisted.html",
        text_template="emails/application_shortlisted.txt",
        context=context,
        email_type='application_shortlisted',
        dedup_key=dedup_key,
        application=application,
    )
    return 'queued' if sent else 'skipped_duplicate'


def send_interview_confirmation(application, slot, rescheduled_from=None):
    """Sends interview slot booking or rescheduling confirmation with an attached .ics invite."""
    if not application or not application.email:
        return 'skipped_no_email'

    if getattr(application, 'email_status', 'ok') in ('bounced', 'complained'):
        return 'skipped_bounced'

    first_name = application.name.split()[0] if application.name else 'Candidate'
    local_start = timezone.localtime(slot.start_time)
    local_end = timezone.localtime(slot.end_time)

    slot_date_str = local_start.strftime("%A, %B %d, %Y")
    slot_time_str = f"{local_start.strftime('%I:%M %p')} - {local_end.strftime('%I:%M %p')}"

    is_reschedule = rescheduled_from is not None
    old_slot_time = None
    if is_reschedule and rescheduled_from:
        old_start = timezone.localtime(rescheduled_from.start_time)
        old_end = timezone.localtime(rescheduled_from.end_time)
        old_slot_time = f"{old_start.strftime('%A, %b %d')} • {old_start.strftime('%I:%M %p')} - {old_end.strftime('%I:%M %p')}"

    token = generate_booking_token(application)
    site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008').rstrip('/')
    ics_url = f"{site_url}/apply/interview/download-ics/{token}/"
    booking_link = f"{site_url}/apply/interview/book/{token}/"

    reviewer_name = get_reviewer_display_name(slot.reviewer)

    # Generate .ics attachment
    ics_text = build_ics_data(slot, application)
    attachments = [("omnimatrix-interview.ics", ics_text, "text/calendar")]

    subject = "Interview Rescheduled: Omnimatrix Technical Walkthrough" if is_reschedule else "Interview Confirmed: Omnimatrix Technical Walkthrough"
    event_key = "rescheduled" if is_reschedule else "booked"
    dedup_key = f"slot:{slot.id}:{application.id}:{event_key}:{int(slot.start_time.timestamp())}"

    context = {
        'first_name': first_name,
        'application': application,
        'slot': slot,
        'slot_date_str': slot_date_str,
        'slot_time_str': slot_time_str,
        'is_reschedule': is_reschedule,
        'old_slot_time': old_slot_time,
        'reviewer_name': reviewer_name,
        'ics_url': ics_url,
        'booking_link': booking_link,
    }

    sent = send_templated_email(
        recipient=application.email,
        subject=subject,
        html_template="emails/interview_confirmation.html",
        text_template="emails/interview_confirmation.txt",
        context=context,
        email_type='interview_confirmation',
        dedup_key=dedup_key,
        attachments=attachments,
        application=application,
    )

    # Trigger reviewer notification
    send_interview_reviewer_notification(slot, event_key, old_slot=rescheduled_from)
    return 'queued' if sent else 'skipped_duplicate'


def send_interview_cancellation(application, slot, cancelled_by='staff'):
    """Sends interview cancellation notification to candidate and reviewer."""
    if not application or not application.email:
        return 'skipped_no_email'

    if getattr(application, 'email_status', 'ok') in ('bounced', 'complained'):
        return 'skipped_bounced'

    first_name = application.name.split()[0] if application.name else 'Candidate'
    local_start = timezone.localtime(slot.start_time)
    local_end = timezone.localtime(slot.end_time)

    slot_date_str = local_start.strftime("%A, %B %d, %Y")
    slot_time_str = f"{local_start.strftime('%I:%M %p')} - {local_end.strftime('%I:%M %p')}"

    is_shortlisted = application.status == 'shortlisted'
    booking_link = build_booking_link(application) if is_shortlisted else ''

    dedup_key = f"slot:{slot.id}:{application.id}:cancelled_{cancelled_by}:{int(timezone.now().timestamp())}"

    context = {
        'first_name': first_name,
        'application': application,
        'slot': slot,
        'slot_date_str': slot_date_str,
        'slot_time_str': slot_time_str,
        'cancelled_by': cancelled_by,
        'is_shortlisted': is_shortlisted,
        'booking_link': booking_link,
    }

    sent = send_templated_email(
        recipient=application.email,
        subject="Interview Cancelled: Omnimatrix",
        html_template="emails/interview_cancellation.html",
        text_template="emails/interview_cancellation.txt",
        context=context,
        email_type='interview_cancellation',
        dedup_key=dedup_key,
        application=application,
    )

    if cancelled_by != 'staff':
        send_interview_reviewer_notification(slot, 'cancelled')
    return 'queued' if sent else 'skipped_duplicate'


def send_interview_reviewer_notification(slot, event, old_slot=None):
    """Notifies the assigned reviewer or lead reviewers of slot changes."""
    recipients = []
    reviewer_name = None

    if slot.reviewer and slot.reviewer.user and slot.reviewer.user.email:
        recipients = [slot.reviewer.user.email]
        reviewer_name = get_reviewer_display_name(slot.reviewer)
    else:
        lead_profiles = MemberProfile.objects.filter(
            role__in=['core_team_lead', 'application_reviewer', 'super_admin'],
            is_active=True
        ).select_related('user')
        recipients = list({p.user.email for p in lead_profiles if p.user.email})
        reviewer_name = "Team Lead / Reviewer Committee"

    if not recipients:
        return 'skipped_no_email'

    app = slot.application
    local_start = timezone.localtime(slot.start_time)
    local_end = timezone.localtime(slot.end_time)

    slot_date_str = local_start.strftime("%A, %B %d, %Y")
    slot_time_str = f"{local_start.strftime('%I:%M %p')} - {local_end.strftime('%I:%M %p')}"

    old_slot_time = None
    if old_slot:
        old_start = timezone.localtime(old_slot.start_time)
        old_end = timezone.localtime(old_slot.end_time)
        old_slot_time = f"{old_start.strftime('%A, %b %d')} • {old_start.strftime('%I:%M %p')} - {old_end.strftime('%I:%M %p')}"

    candidate_name = app.name if app else 'Candidate'
    candidate_email = app.email if app else ''
    candidate_branch = app.get_branch_display() if app else ''
    candidate_year = app.year if app else ''

    subject = f"Interview {event.capitalize()}: {candidate_name}"
    epoch = int(timezone.now().timestamp())

    context = {
        'event_label': event.capitalize(),
        'candidate_name': candidate_name,
        'candidate_email': candidate_email,
        'candidate_branch': candidate_branch,
        'candidate_year': candidate_year,
        'slot': slot,
        'slot_date_str': slot_date_str,
        'slot_time_str': slot_time_str,
        'old_slot_time': old_slot_time,
        'reviewer_name': reviewer_name,
    }

    for recipient in recipients:
        dedup_key = f"slot_reviewer:{slot.id}:{recipient}:{event}:{epoch}"
        send_templated_email(
            recipient=recipient,
            subject=subject,
            html_template="emails/interview_reviewer_notification.html",
            text_template="emails/interview_reviewer_notification.txt",
            context=context,
            email_type='reviewer_alert',
            dedup_key=dedup_key,
            application=app,
        )

    return 'queued'


def send_interview_reminder(slot, window):
    """
    Sends interview reminder to the applicant (24h or 1h before start).
    Idempotent per slot and window.
    """
    app = slot.application
    if not app or not app.email:
        return 'skipped_no_email'

    if getattr(app, 'email_status', 'ok') in ('bounced', 'complained'):
        return 'skipped_bounced'

    local_start = timezone.localtime(slot.start_time)
    local_end = timezone.localtime(slot.end_time)
    first_name = app.name.split()[0] if app.name else 'Candidate'

    dedup_key = f"reminder:{slot.id}:{window}"
    subject = f"Reminder: Your Omnimatrix interview is in {window} ({local_start.strftime('%I:%M %p')})"

    context = {
        'first_name': first_name,
        'application': app,
        'slot': slot,
        'window': window,
        'slot_date_str': local_start.strftime("%A, %B %d, %Y"),
        'slot_time_str': f"{local_start.strftime('%I:%M %p')} - {local_end.strftime('%I:%M %p')}",
        'location_or_link': slot.location_or_link,
        'reviewer_name': get_reviewer_display_name(slot.reviewer),
    }

    sent = send_templated_email(
        recipient=app.email,
        subject=subject,
        html_template="emails/interview_reminder.html",
        text_template="emails/interview_reminder.txt",
        context=context,
        email_type='interview_reminder',
        dedup_key=dedup_key,
        application=app,
    )
    return 'queued' if sent else 'skipped_duplicate'


def send_verification_email(application):
    """
    Sends verification link merged with application receipt confirmation.
    """
    if not application.email:
        return 'skipped_no_email'

    if getattr(application, 'email_status', 'ok') in ('bounced', 'complained'):
        return 'skipped_bounced'

    email_hash = hashlib.sha256(application.email.lower().strip().encode('utf-8')).hexdigest()[:12]
    dedup_key = f"verify:{application.id}:{email_hash}"
    verification_link = build_verification_link(application)

    context = {
        'application': application,
        'first_name': application.name.split()[0] if application.name else 'Candidate',
        'verification_link': verification_link,
    }

    sent = send_templated_email(
        recipient=application.email,
        subject="Omnimatrix Application Received & Verify Email",
        html_template="emails/application_confirmation.html",
        text_template="emails/application_confirmation.txt",
        context=context,
        email_type='verification',
        dedup_key=dedup_key,
        application=application,
    )
    return 'queued' if sent else 'skipped_duplicate'
