import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import HttpResponse, Http404
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
from django.db import transaction
from django.utils import timezone
from .models import Application, InterviewSlot, InterviewTimeRequest
from .forms import ApplicationForm
from core.services import send_templated_email
from core.utils import is_rate_limited
from accounts.models import MemberProfile
from .emails import (
    send_verification_email,
    send_interview_confirmation,
    send_interview_cancellation,
    build_ics_data,
)

logger = logging.getLogger(__name__)


def apply(request):
    if request.method == 'POST':
        # Honeypot: discard silently
        if request.POST.get('website'):
            return redirect('applications:success')

        # Rate limit check (max 5 submissions per 10 minutes per IP)
        if is_rate_limited(request, scope='application_submit', limit=5, window_seconds=600):
            form = ApplicationForm(request.POST)
            return render(request, 'applications/apply.html', {
                'form': form,
                'error': 'Too many submissions from your network. Please wait a few minutes and try again.',
            }, status=429)

        form = ApplicationForm(request.POST)
        if form.is_valid():
            application = form.save(commit=False)

            if form.cleaned_data.get('consent'):
                application.consent_at = timezone.now()

            # Extract optional skill comfort levels
            selected_skills = form.cleaned_data.get('skills', '').split(',')
            skill_levels = {}
            for skill_key in selected_skills:
                if skill_key:
                    level_val = request.POST.get(f'level_{skill_key}', 'Beginner')
                    skill_levels[skill_key] = level_val
            application.skill_levels = skill_levels
            application.save()

            # 1. Send combined confirmation + verification email
            if application.email:
                send_verification_email(application)

            # 2. Send notification to Reviewers and Core Team Leads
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
                    application=application,
                )

            request.session['applied_email'] = application.email
            return redirect('applications:success')
    else:
        form = ApplicationForm()
    return render(request, 'applications/apply.html', {'form': form})


def success(request):
    email = request.session.pop('applied_email', None)
    return render(request, 'applications/success.html', {'email': email})


def verify_email(request, token):
    """
    Validates a 3-day signed email verification token and marks application as verified.
    """
    signer = TimestampSigner()
    try:
        data = signer.unsign(token, max_age=3 * 86400)
        # Token signs "verify:<app_id>"
        if not data.startswith("verify:"):
            raise BadSignature("Invalid verification format.")
        app_id = int(data.split("verify:")[1])
    except SignatureExpired:
        return render(request, 'applications/verify_expired.html', {'expired': True})
    except (BadSignature, ValueError):
        raise Http404("Invalid or corrupted verification link.")

    application = get_object_or_404(Application, pk=app_id)
    application.email_verified = True
    application.email_verified_at = timezone.now()
    application.email_status = 'ok'
    application.save(update_fields=['email_verified', 'email_verified_at', 'email_status'])

    return render(request, 'applications/verify_success.html', {'application': application})


def book_interview(request, token):
    """
    Public signed interview slot booking page. Valid for 7 days.
    If the candidate's decision is held, treats them by status_before_hold.
    If candidate is accepted, rejected, or waitlisted, shows a friendly non-booking screen.
    Handles 'book', 'cancel', and 'request_time' ('None of these times work').
    """
    signer = TimestampSigner()
    try:
        app_id = signer.unsign(token, max_age=7 * 86400)
    except SignatureExpired:
        return render(request, 'applications/interview_expired.html', {'expired': True})
    except BadSignature:
        raise Http404("Invalid or corrupted interview scheduling link.")

    application = get_object_or_404(Application, pk=app_id)

    # Effective candidate-facing status (held decisions remain masked)
    if application.decision_state == 'held':
        effective_status = application.status_before_hold or 'shortlisted'
    else:
        effective_status = application.status

    if effective_status in ('accepted', 'rejected', 'waitlisted'):
        return render(request, 'applications/interview_not_eligible.html', {
            'application': application,
            'status': effective_status,
            'status_display': dict(Application.STATUS_CHOICES).get(effective_status, effective_status)
        })

    if effective_status != 'shortlisted':
        return render(request, 'applications/interview_not_eligible.html', {
            'application': application,
            'status': effective_status,
            'status_display': dict(Application.STATUS_CHOICES).get(effective_status, effective_status)
        })

    first_name = application.name.split()[0] if application.name else 'Candidate'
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
                slot = InterviewSlot.objects.select_for_update().filter(pk=slot_id, is_booked=False).first()
                if not slot:
                    messages.error(request, 'Sorry, this slot was just booked by another applicant. Please select another slot.')
                    return redirect('applications:book_interview', token=token)

                is_reschedule = bool(current_booking)
                old_slot_copy = current_booking

                if current_booking:
                    current_booking.is_booked = False
                    current_booking.application = None
                    current_booking.save()

                slot.is_booked = True
                slot.application = application
                slot.save()

                transaction.on_commit(
                    lambda a=application, s=slot, old=old_slot_copy:
                    send_interview_confirmation(a, s, rescheduled_from=old)
                )

            local_time = timezone.localtime(slot.start_time)
            messages.success(request, f'Interview confirmed for {local_time.strftime("%A, %B %d at %I:%M %p")}!')
            return redirect('applications:book_interview', token=token)

        if action == 'request_time':
            msg_text = request.POST.get('message', '').strip()
            if not msg_text:
                messages.error(request, 'Please provide details on your time constraints.')
            else:
                InterviewTimeRequest.objects.create(application=application, message=msg_text)
                # Notify reviewers
                lead_profiles = MemberProfile.objects.filter(
                    role__in=['core_team_lead', 'application_reviewer', 'super_admin'],
                    is_active=True
                ).select_related('user')
                recipients = {p.user.email for p in lead_profiles if p.user.email}
                for rec in recipients:
                    send_templated_email(
                        recipient=rec,
                        subject=f"Alternative Time Request: {application.name}",
                        html_template="emails/interview_reviewer_notification.html",
                        context={
                            'event_label': 'Time Conflict Request',
                            'candidate_name': application.name,
                            'candidate_email': application.email,
                            'candidate_branch': application.get_branch_display(),
                            'candidate_year': application.year,
                            'slot_date_str': 'Requested Custom Window',
                            'slot_time_str': msg_text,
                            'reviewer_name': 'Reviewer Team',
                        },
                        email_type='reviewer_alert',
                        dedup_key=f"time_req:{application.id}:{int(timezone.now().timestamp())}",
                        application=application,
                    )
                messages.success(request, 'Thank you! Your time request has been submitted. Our team will review and reach out.')
            return redirect('applications:book_interview', token=token)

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
        'has_open_time_request': application.time_requests.filter(resolved=False).exists(),
    }
    return render(request, 'applications/book_interview.html', context)


def download_ics(request, token):
    """Generates an RFC 5545 .ics calendar invite for the booked interview."""
    signer = TimestampSigner()
    try:
        app_id = signer.unsign(token, max_age=7 * 86400)
    except Exception:
        raise Http404("Invalid link.")

    application = get_object_or_404(Application, pk=app_id)
    slot = application.interview_slots.filter(is_booked=True).first()
    if not slot:
        raise Http404("No active interview booked.")

    ics_content = build_ics_data(slot, application, host=request.get_host())
    response = HttpResponse(ics_content, content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="omnimatrix-interview-{slot.id}.ics"'
    return response


def email_template_preview(request):
    """Placeholder or redirect for template preview."""
    return redirect('accounts:admin_portal')
