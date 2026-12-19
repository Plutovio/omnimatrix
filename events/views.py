from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from .models import Event, EventType, Competition, EventRegistration
from community.models import Division
from core.services import send_templated_email


from django.core.paginator import Paginator


def event_list(request):
    events_qs = Event.objects.select_related('event_type').prefetch_related('announcements', 'photos')
    status_filter = request.GET.get('status', '')
    event_type = request.GET.get('type', '')
    level_filter = request.GET.get('level', '')
    track_filter = request.GET.get('track', '')
    month_filter = request.GET.get('month', '').strip()

    # Build dynamic month choices from real Event.date values (YYYY-MM)
    month_dates = Event.objects.dates('date', 'month', order='ASC')
    month_choices = [
        (d.strftime('%Y-%m'), d.strftime('%B %Y'))
        for d in month_dates
    ]

    if status_filter:
        events_qs = events_qs.filter(status=status_filter)
    if event_type:
        events_qs = events_qs.filter(event_type__slug=event_type)
    if month_filter:
        # Support YYYY-MM format (dynamic) or month name fallback
        if '-' in month_filter and len(month_filter) == 7:
            try:
                y_str, m_str = month_filter.split('-', 1)
                events_qs = events_qs.filter(date__year=int(y_str), date__month=int(m_str))
            except ValueError:
                pass
        else:
            events_qs = events_qs.filter(date__month__isnull=False)

    paginator = Paginator(events_qs, 6)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)

    upcoming = Event.objects.filter(status='upcoming').order_by('date')
    ongoing = Event.objects.filter(status='ongoing').order_by('date')
    completed = Event.objects.filter(status='completed').order_by('-date')
    event_types = EventType.objects.all()

    # Competitions section & filters
    competitions = Competition.objects.select_related('track', 'team_lead', 'linked_project').prefetch_related('team_roster__member')
    if level_filter:
        competitions = competitions.filter(level=level_filter)
    if track_filter:
        competitions = competitions.filter(track__slug=track_filter)
    if month_filter:
        label_match = dict(month_choices).get(month_filter, month_filter)
        month_name = label_match.split()[0] if label_match else month_filter
        competitions = competitions.filter(month_window__icontains=month_name)

    divisions = Division.objects.all()

    context = {
        'events': page_obj,
        'page_obj': page_obj,
        'query_string': params.urlencode(),
        'upcoming': upcoming,
        'ongoing': ongoing,
        'completed': completed,
        'event_types': event_types,
        'status_filter': status_filter,
        'competitions': competitions,
        'divisions': divisions,
        'level_filter': level_filter,
        'track_filter': track_filter,
        'month_filter': month_filter,
        'month_choices': month_choices,
    }
    return render(request, 'events/list.html', context)


def event_detail(request, slug):
    event = get_object_or_404(Event, slug=slug)
    user_registered = False

    if request.method == 'POST':
        if not event.registration_open:
            messages.error(request, 'Registration is currently closed for this event.')
            return redirect('events:detail', slug=slug)

        # Website event registration
        honeypot = request.POST.get('website', '')
        if honeypot:
            return redirect('events:registration_success', slug=slug)

        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        college = request.POST.get('college', '').strip()
        year = request.POST.get('year', '1').strip()
        branch = request.POST.get('branch', '').strip()
        phone = request.POST.get('phone', '').strip()

        if not name or not email:
            messages.error(request, 'Name and Email are required.')
            return redirect('events:detail', slug=slug)

        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError
        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, 'Please provide a valid email address.')
            return redirect('events:detail', slug=slug)

        valid_years = [str(c[0]) for c in EventRegistration.YEAR_CHOICES]
        if year not in valid_years:
            year = '1'

        from django.db import IntegrityError
        try:
            with transaction.atomic():
                locked_event = Event.objects.select_for_update().get(pk=event.pk)

                # Duplicate prevention inside transaction
                existing = EventRegistration.objects.filter(event=locked_event, email=email).first()
                if existing:
                    messages.warning(request, f'You are already registered for this event (Status: {existing.get_status_display()}).')
                    return redirect('events:detail', slug=slug)

                confirmed_count = EventRegistration.objects.filter(event=locked_event, status='confirmed').count()
                if locked_event.max_capacity > 0 and confirmed_count >= locked_event.max_capacity:
                    if locked_event.allow_waitlist:
                        status = 'waitlisted'
                    else:
                        messages.error(request, 'Sorry, registration for this event has reached full capacity.')
                        return redirect('events:detail', slug=slug)
                else:
                    status = 'confirmed'

                reg = EventRegistration.objects.create(
                    event=locked_event,
                    name=name,
                    email=email,
                    college=college,
                    year=year,
                    branch=branch,
                    phone=phone,
                    status=status,
                )
        except IntegrityError:
            messages.warning(request, 'You are already registered for this event.')
            return redirect('events:detail', slug=slug)

        # Send confirmation email with conditional subject
        subject_prefix = "Registration Confirmed" if status == 'confirmed' else "Waitlist Confirmed"
        send_templated_email(
            recipient=email,
            subject=f"{subject_prefix}: {event.name} - Omnimatrix",
            html_template="emails/event_registration_confirmation.html",
            context={'registration': reg, 'event': event},
            email_type='event_registration',
            dedup_key=f'event_reg_{reg.id}',
        )

        return redirect('events:registration_success', slug=slug)

    context = {
        'event': event,
        'confirmed_count': event.registrations.filter(status='confirmed').count(),
        'waitlisted_count': event.registrations.filter(status='waitlisted').count(),
    }
    return render(request, 'events/detail.html', context)


def competition_detail(request, slug):
    competition = get_object_or_404(
        Competition.objects.select_related('track', 'team_lead', 'linked_project').prefetch_related('team_roster__member'),
        slug=slug
    )
    return render(request, 'events/competition_detail.html', {'competition': competition})


def registration_success(request, slug):
    event = get_object_or_404(Event, slug=slug)
    return render(request, 'events/registration_success.html', {'event': event})

