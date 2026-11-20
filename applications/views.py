from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import HttpResponse, Http404
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
from django.db import transaction
from django.utils import timezone
from django.contrib.auth.models import User
from .models import Application, InterviewSlot
from .forms import ApplicationForm
from core.services import send_templated_email
from accounts.models import MemberProfile
from .emails import send_interview_confirmation, send_interview_cancellation


def apply(request):
    if request.method == 'POST':
        # Honeypot: discard silently
        if request.POST.get('website'):
            return redirect('applications:success')

        form = ApplicationForm(request.POST)
        if form.is_valid():
            application = form.save(commit=False)

            # Extract optional skill comfort levels
            selected_skills = form.cleaned_data.get('skills', '').split(',')
            skill_levels = {}
            for skill_key in selected_skills:
                if skill_key:
                    level_val = request.POST.get(f'level_{skill_key}', 'Beginner')
                    skill_levels[skill_key] = level_val
            application.skill_levels = skill_levels
            application.save()

            # 1. Send applicant confirmation email
            if application.email:
                send_templated_email(
                    recipient=application.email,
                    subject="Application Received: Welcome to the Omnimatrix Gateway",
                    html_template="emails/application_confirmation.html",
                    context={'application': application},
                    email_type='application_received',
                    dedup_key=f'app_received_{application.id}',
                )

            # 2. Send notification to all Application Reviewers and Core Team Leads
            lead_profiles = MemberProfile.objects.filter(
                role__in=['core_team_lead', 'application_reviewer', 'super_admin'],
                is_active=True
            ).select_related('user')
            reviewer_emails = {p.user.email for p in lead_profiles if p.user.email}
            for reviewer_email in reviewer_emails:
                send_templated_email(
                    recipient=reviewer_email,
                    subject=f"New Applicant: {application.name} ({application.get_branch_display()})",
                    html_template="emails/application_notification_reviewers.html",
                    context={'application': application},
                    email_type='reviewer_alert',
                    dedup_key=f'reviewer_alert_{application.id}_{reviewer_email}',
                )

            return redirect('applications:success')
    else:
        form = ApplicationForm()
    return render(request, 'applications/apply.html', {'form': form})


def success(request):
    return render(request, 'applications/success.html')


def book_interview(request, token):
    """
    Public signed interview slot booking page.
    Valid for 7 days. Displays available slots and first name only for candidate privacy.
    Uses select_for_update inside transaction to prevent race conditions.
    """
    signer = TimestampSigner()
    try:
        app_id = signer.unsign(token, max_age=7 * 86400)
    except SignatureExpired:
        return render(request, 'applications/interview_expired.html', {'expired': True})
    except BadSignature:
        raise Http404("Invalid or corrupted interview scheduling link.")

    application = get_object_or_404(Application, pk=app_id)

    # Privacy: only first name
    first_name = application.name.split()[0] if application.name else 'Candidate'

    # Check if already booked
    current_booking = application.interview_slots.filter(is_booked=True).first()

    if request.method == 'POST':
        action = request.POST.get('action')
        slot_id = request.POST.get('slot_id')

        if action == 'cancel' and current_booking:
            old_slot = current_booking
            with transaction.atomic():
                current_booking.is_booked = False
                current_booking.application = None
                current_booking.save()
                transaction.on_commit(lambda a=application, s=old_slot: send_interview_cancellation(a, s, cancelled_by='candidate'))
            messages.success(request, 'Your interview slot has been cancelled. You may choose a new one below.')
            return redirect('applications:book_interview', token=token)

        if action == 'book' and slot_id:
            with transaction.atomic():
                # Lock row to avoid double booking race condition
                slot = InterviewSlot.objects.select_for_update().filter(pk=slot_id, is_booked=False).first()
                if not slot:
                    messages.error(request, 'Sorry, this slot was just booked by another applicant. Please select another slot.')
                    return redirect('applications:book_interview', token=token)

                is_reschedule = bool(current_booking)
                old_slot_copy = current_booking

                # Free up old booking if rescheduling
                if current_booking:
                    current_booking.is_booked = False
                    current_booking.application = None
                    current_booking.save()

                slot.is_booked = True
                slot.application = application
                slot.save()

                transaction.on_commit(
                    lambda a=application, s=slot, r=is_reschedule, old=old_slot_copy:
                    send_interview_confirmation(a, s, is_reschedule=r, old_slot=old)
                )

            messages.success(request, f'Interview confirmed for {slot.start_time.strftime("%A, %B %d at %I:%M %p")}!')
            return redirect('applications:book_interview', token=token)

    # Available slots: either unbooked or currently booked by this application
    upcoming_slots = InterviewSlot.objects.filter(
        start_time__gte=timezone.now()
    ).filter(
        is_booked=False
    ).order_by('start_time')

    context = {
        'first_name': first_name,
        'token': token,
        'current_booking': current_booking,
        'available_slots': upcoming_slots,
    }
    return render(request, 'applications/book_interview.html', context)


def download_ics(request, token):
    """Generates an RFC 5545 .ics calendar invite for the booked interview."""
    import datetime as dt_module
    signer = TimestampSigner()
    try:
        app_id = signer.unsign(token, max_age=7 * 86400)
    except Exception:
        raise Http404("Invalid link.")

    application = get_object_or_404(Application, pk=app_id)
    slot = application.interview_slots.filter(is_booked=True).first()
    if not slot:
        raise Http404("No active interview booked.")

    # Convert to UTC before formatting
    dt_start = slot.start_time.astimezone(dt_module.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dt_end = slot.end_time.astimezone(dt_module.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    now_str = timezone.now().astimezone(dt_module.timezone.utc).strftime("%Y%m%dT%H%M%SZ")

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
        f"UID:omnimatrix-interview-{slot.id}@{request.get_host()}",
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
    ics_content = "\r\n".join(lines) + "\r\n"

    response = HttpResponse(ics_content, content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="omnimatrix-interview.ics"'
    return response


def email_template_preview(request):
    """Superuser/staff preview interface for inspecting candidate email templates with sample data."""
    if not (request.user.is_authenticated and (request.user.is_superuser or request.user.is_staff)):
        raise Http404("Preview only available to authenticated staff.")

    from datetime import timedelta
    from core.models import SiteConfig
    from django.conf import settings

    template_key = request.GET.get('template', 'shortlisted')
    raw_mode = request.GET.get('raw', 'false') == 'true'

    app = Application.objects.first()
    first_name = app.name.split()[0] if (app and app.name) else 'Alex'
    now = timezone.now()
    sample_slot = InterviewSlot.objects.filter(is_booked=True).first()
    if not sample_slot:
        sample_slot = InterviewSlot(
            start_time=now + timedelta(days=2, hours=10),
            end_time=now + timedelta(days=2, hours=10, minutes=30),
            location_or_link='Omnimatrix Lab / Google Meet: https://meet.google.com/xyz-abc',
        )

    local_start = timezone.localtime(sample_slot.start_time)
    local_end = timezone.localtime(sample_slot.end_time)
    slot_date_str = local_start.strftime("%A, %B %d, %Y")
    slot_time_str = f"{local_start.strftime('%I:%M %p')} - {local_end.strftime('%I:%M %p')}"

    try:
        config = SiteConfig.get_solo()
    except Exception:
        config = None

    context = {
        'site_url': getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008'),
        'club_name': 'Omnimatrix',
        'tagline': "Build What's Next",
        'first_name': first_name,
        'application': app,
        'booking_link': f"{getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008')}/apply/interview/book/preview-token/",
        'assigned_division_name': app.assigned_division.name if (app and app.assigned_division) else 'Robotics & Autonomous Systems',
        'whatsapp_group_url': getattr(config, 'whatsapp_group_url', '') or getattr(settings, 'ONBOARDING_WHATSAPP_URL', ''),
        'discord_invite_url': getattr(config, 'discord_invite_url', '') or getattr(settings, 'ONBOARDING_DISCORD_URL', ''),
        'orientation_date': getattr(config, 'orientation_date', '') or getattr(settings, 'ONBOARDING_ORIENTATION_DATE', ''),
        'contact_email': getattr(config, 'onboarding_contact_email', '') or getattr(settings, 'ONBOARDING_CONTACT_EMAIL', 'recruitment@omnimatrix.club'),
        'slot': sample_slot,
        'slot_date_str': slot_date_str,
        'slot_time_str': slot_time_str,
        'is_reschedule': False,
        'old_slot_time': None,
        'reviewer_name': 'Dr. Marcus Vance (AI Research Lead)',
        'ics_url': f"{getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008')}/apply/interview/ics/preview-token/",
        'cancelled_by': 'staff',
        'is_shortlisted': True,
        'event_label': 'Booked',
        'candidate_name': app.name if app else 'Alex Rivera',
        'candidate_email': app.email if app else 'alex@example.com',
        'candidate_branch': app.get_branch_display() if app else 'CSE',
        'candidate_year': app.year if app else '2',
        'timing_label': f"tomorrow ({slot_time_str})",
    }

    template_map = {
        'shortlisted': 'emails/application_shortlisted.html',
        'accepted': 'emails/application_accepted.html',
        'rejected': 'emails/application_rejected.html',
        'reviewed': 'emails/application_reviewed.html',
        'confirmation': 'emails/interview_confirmation.html',
        'cancellation': 'emails/interview_cancellation.html',
        'reviewer': 'emails/interview_reviewer_notification.html',
        'reminder': 'emails/interview_reminder.html',
    }

    selected_tpl = template_map.get(template_key, 'emails/application_shortlisted.html')

    if raw_mode:
        from django.template.loader import render_to_string
        return HttpResponse(render_to_string(selected_tpl, context))

    return render(request, 'applications/email_preview.html', {
        'template_key': template_key,
        'template_options': [
            ('shortlisted', 'Shortlisted / Interview Invite'),
            ('accepted', 'Accepted / Welcome Packet'),
            ('rejected', 'Rejected / Reapplication Warmth'),
            ('reviewed', 'Reviewed / Under Review Notice'),
            ('confirmation', 'Interview Confirmed'),
            ('cancellation', 'Interview Cancelled'),
            ('reviewer', 'Reviewer Notification'),
            ('reminder', 'Interview 24h/1h Reminder'),
        ],
        'selected_tpl': selected_tpl,
        'preview_url': f"{request.path}?template={template_key}&raw=true",
    })

