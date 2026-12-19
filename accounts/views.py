import hmac
import io
import json
import logging
import base64
import secrets
from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib import messages
from django.conf import settings
from django.utils import timezone
from django.http import HttpResponse, HttpResponseForbidden, HttpResponseBadRequest, JsonResponse, Http404
from django.core.signing import TimestampSigner

from .models import MemberProfile, LoginAttempt, ActivityLog, EmailLog, EmailSuppression
from .forms import LoginForm, ForcePasswordChangeForm, ProfileUpdateForm
from core.utils import get_client_ip
from applications.models import Application
from projects.models import Project
from ideas.models import Idea
from events.models import Event
from community.models import TeamMember

logger = logging.getLogger(__name__)


def is_locked_out(ip, username):
    max_attempts = getattr(settings, 'LOGIN_MAX_ATTEMPTS', 5)
    lockout_minutes = getattr(settings, 'LOGIN_LOCKOUT_MINUTES', 15)
    cutoff = timezone.now() - timedelta(minutes=lockout_minutes)

    if LoginAttempt.objects.filter(ip_address=ip, success=False, timestamp__gte=cutoff).count() >= max_attempts:
        return True

    if username and LoginAttempt.objects.filter(username=username, success=False, timestamp__gte=cutoff).count() >= max_attempts:
        return True

    return False


def login_view(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)
        ip = get_client_ip(request)
        username = request.POST.get('username', '').strip()

        if is_locked_out(ip, username):
            messages.error(request, 'Too many failed attempts. Please try again later.')
            return render(request, 'accounts/login.html', {'form': form})

        if form.is_valid():
            user = form.get_user()
            ip = get_client_ip(request)

            is_admin_role = user.is_superuser or (
                hasattr(user, 'member_profile') and user.member_profile.role in ('super_admin', 'core_team_lead')
            )
            require_2fa = getattr(settings, 'REQUIRE_2FA_FOR_ADMINS', not settings.DEBUG)

            if is_admin_role and require_2fa:
                from django_otp.plugins.otp_totp.models import TOTPDevice
                totp_device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
                request.session['pre_2fa_user_id'] = user.id
                request.session['pre_2fa_remember_me'] = bool(request.POST.get('remember_me'))
                request.session['pre_2fa_next'] = request.POST.get('next') or request.GET.get('next') or ''
                LoginAttempt.objects.create(ip_address=ip, username=username, success=True)
                if totp_device:
                    return redirect('accounts:otp_verify')
                else:
                    return redirect('accounts:otp_setup')

            login(request, user)
            LoginAttempt.objects.create(ip_address=ip, username=username, success=True)
            ActivityLog.objects.create(user=user, action='login', details=f'Logged in from {ip}')

            if request.POST.get('remember_me'):
                request.session.set_expiry(30 * 86400)
            else:
                request.session.set_expiry(0)

            try:
                if user.member_profile.must_change_password:
                    return redirect('accounts:change_password')
            except MemberProfile.DoesNotExist:
                pass

            next_url = request.POST.get('next') or request.GET.get('next') or settings.LOGIN_REDIRECT_URL
            if not url_has_allowed_host_and_scheme(
                url=next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure()
            ):
                next_url = settings.LOGIN_REDIRECT_URL
            return redirect(next_url)
        else:
            ip = get_client_ip(request)
            LoginAttempt.objects.create(ip_address=ip, username=username, success=False)
            messages.error(request, 'Invalid username or password.')
    else:
        form = LoginForm(request)

    return render(request, 'accounts/login.html', {'form': form})


def otp_verify_view(request):
    user_id = request.session.get('pre_2fa_user_id')
    if not user_id:
        return redirect('accounts:login')
    user = get_object_or_404(User, pk=user_id)

    if request.method == 'POST':
        token = request.POST.get('token', '').strip().replace(' ', '')
        from django_otp.plugins.otp_totp.models import TOTPDevice
        from django_otp.plugins.otp_static.models import StaticDevice
        import django_otp

        verified = False
        device = None

        for dev in TOTPDevice.objects.filter(user=user, confirmed=True):
            if dev.verify_token(token):
                verified = True
                device = dev
                break

        if not verified:
            for sdev in StaticDevice.objects.filter(user=user, confirmed=True):
                if sdev.verify_token(token):
                    verified = True
                    device = sdev
                    break

        if verified:
            login(request, user)
            django_otp.login(request, device)
            remember_me = request.session.pop('pre_2fa_remember_me', False)
            next_url = request.session.pop('pre_2fa_next', None) or settings.LOGIN_REDIRECT_URL
            request.session.pop('pre_2fa_user_id', None)

            if remember_me:
                request.session.set_expiry(30 * 86400)
            else:
                request.session.set_expiry(0)

            messages.success(request, f'Welcome back, {user.first_name or user.username}. 2FA verified.')
            return redirect(next_url)
        else:
            messages.error(request, 'Invalid authentication code. Please check your authenticator or recovery codes.')

    return render(request, 'accounts/otp_verify.html', {'target_user': user})


def otp_setup_view(request):
    user_id = request.session.get('pre_2fa_user_id')
    if not user_id:
        if request.user.is_authenticated:
            user = request.user
        else:
            return redirect('accounts:login')
    else:
        user = get_object_or_404(User, pk=user_id)

    from django_otp.plugins.otp_totp.models import TOTPDevice
    from django_otp.plugins.otp_static.models import StaticDevice
    import qrcode

    device = TOTPDevice.objects.filter(user=user, confirmed=False, name='default').first()
    if not device:
        device = TOTPDevice.objects.create(user=user, confirmed=False, name='default')

    uri = device.config_url
    qr = qrcode.make(uri)
    buf = io.BytesIO()
    qr.save(buf, format='PNG')
    qr_b64 = base64.b64encode(buf.getvalue()).decode('ascii')

    if request.method == 'POST':
        token = request.POST.get('token', '').strip().replace(' ', '')
        if device.verify_token(token):
            device.confirmed = True
            device.save()

            sdev, _ = StaticDevice.objects.get_or_create(user=user, name='backup', confirmed=True)
            sdev.token_set.all().delete()
            recovery_codes = [secrets.token_hex(4).upper() for _ in range(5)]
            for code in recovery_codes:
                sdev.token_set.create(token=code)

            import django_otp
            login(request, user)
            django_otp.login(request, device)
            remember_me = request.session.pop('pre_2fa_remember_me', False)
            next_url = request.session.pop('pre_2fa_next', None) or settings.LOGIN_REDIRECT_URL
            request.session.pop('pre_2fa_user_id', None)

            if remember_me:
                request.session.set_expiry(30 * 86400)

            return render(request, 'accounts/otp_recovery_codes.html', {
                'recovery_codes': recovery_codes,
                'next_url': next_url,
            })
        else:
            messages.error(request, 'Invalid verification code. Please check the code in your authenticator app.')

    # Convert binary key to base32 for manual entry
    manual_secret = base64.b32encode(device.bin_key).decode('utf-8')

    return render(request, 'accounts/otp_setup.html', {
        'qr_b64': qr_b64,
        'manual_secret': manual_secret,
        'target_user': user,
    })


@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        ActivityLog.objects.create(user=request.user, action='logout')
    logout(request)
    return redirect('/')


def portal_redirect(request):
    return redirect('accounts:admin_portal')


def profile_redirect(request):
    return redirect('accounts:profile_edit')


@login_required
def dashboard(request):
    from django.db.models import Q
    from community.models import CommunityUpdate
    from .admin_portal import is_authorized_staff

    profile = None
    try:
        profile = request.user.member_profile
    except MemberProfile.DoesNotExist:
        pass

    can_access_admin = is_authorized_staff(request.user)
    is_admin = request.user.is_superuser or (profile and profile.is_admin_role)
    is_lead = bool(profile and profile.is_division_lead_role)
    my_division = profile.division if profile else None

    if my_division and not is_admin:
        my_projects = Project.objects.filter(
            Q(division__iexact=my_division.name) | Q(category__name__iexact=my_division.name)
        ).select_related('category')[:6]
        division_members = TeamMember.objects.filter(division=my_division, is_active=True).order_by('order', 'name')
        division_leads = division_members.filter(role__in=['lead', 'founder'])
        my_apps_count = Application.objects.filter(assigned_division=my_division, status='new').count() if is_lead else 0
    elif is_admin:
        my_projects = Project.objects.select_related('category')[:6]
        division_members = TeamMember.objects.filter(division=my_division, is_active=True) if my_division else TeamMember.objects.none()
        division_leads = division_members.filter(role__in=['lead', 'founder']) if my_division else TeamMember.objects.none()
        my_apps_count = Application.objects.filter(status='new').count()
    else:
        my_projects = Project.objects.none()
        division_members = TeamMember.objects.none()
        division_leads = TeamMember.objects.none()
        my_apps_count = 0

    today = timezone.now().date()
    upcoming_events = Event.objects.filter(date__gte=today).order_by('date')[:5]
    if not upcoming_events:
        upcoming_events = Event.objects.filter(status='upcoming').order_by('date')[:5]
    announcements = CommunityUpdate.objects.filter(is_active=True).order_by('-date')[:5]
    recent_logs = ActivityLog.objects.filter(user=request.user)[:10]

    # Role-scoped queries for dashboard
    from queries.models import Query as ClubQuery
    if is_admin or is_lead:
        dashboard_queries = ClubQuery.objects.filter(status__in=['new', 'in_progress']).select_related('assigned_to')[:5]
        unanswered_queries_count = ClubQuery.objects.filter(status__in=['new', 'in_progress']).count()
    elif profile and profile.team_member:
        dashboard_queries = ClubQuery.objects.filter(assigned_to=profile.team_member).order_by('-created_at')[:5]
        unanswered_queries_count = ClubQuery.objects.filter(
            assigned_to=profile.team_member, status__in=['new', 'in_progress']
        ).count()
    else:
        dashboard_queries = ClubQuery.objects.none()
        unanswered_queries_count = 0

    context = {
        'profile': profile,
        'role_label': profile.canonical_role if profile else ('Admin' if request.user.is_superuser else 'Member'),
        'can_access_admin': can_access_admin,
        'is_admin': is_admin,
        'is_lead': is_lead,
        'my_division': my_division,
        'division_members': division_members,
        'division_leads': division_leads,
        'my_projects': my_projects,
        'upcoming_events': upcoming_events,
        'announcements': announcements,
        'dashboard_queries': dashboard_queries,
        'unanswered_queries_count': unanswered_queries_count,
        'project_count': Project.objects.count() if is_admin else my_projects.count(),
        'idea_count': Idea.objects.filter(is_active=True).count(),
        'event_count': Event.objects.count(),
        'application_count': my_apps_count,
        'recent_activity': recent_logs,
        'recent_logs': recent_logs,
    }
    return render(request, 'accounts/dashboard.html', context)


@login_required
def change_password(request):
    if request.method == 'POST':
        form = ForcePasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            try:
                profile = user.member_profile
                profile.must_change_password = False
                profile.save()
            except MemberProfile.DoesNotExist:
                pass
            messages.success(request, 'Password changed successfully.')
            return redirect('accounts:dashboard')
    else:
        form = ForcePasswordChangeForm(request.user)
    return render(request, 'accounts/change_password.html', {'form': form})


@login_required
def profile(request):
    try:
        member_profile = request.user.member_profile
    except MemberProfile.DoesNotExist:
        member_profile = MemberProfile.objects.create(user=request.user)

    if request.method == 'POST':
        form = ProfileUpdateForm(request.POST, request.FILES, instance=member_profile, user=request.user)
        if form.is_valid():
            form.save()
            form.save_user(request.user)
            messages.success(request, 'Profile updated successfully.')
            return redirect('accounts:profile')
    else:
        form = ProfileUpdateForm(instance=member_profile, user=request.user)

    return render(request, 'accounts/profile_edit.html', {'form': form, 'profile': member_profile})


@csrf_exempt
@require_POST
def brevo_webhook(request):
    """
    Brevo (Sendinblue) webhook endpoint to receive delivery and engagement events:
    hard_bounce, soft_bounce, blocked, spam, complaint, unsubscribed.
    Protected by shared secret via header or query parameter compared with hmac.compare_digest.
    """
    configured_secret = (getattr(settings, 'BREVO_WEBHOOK_SECRET', '') or '').strip()
    if not configured_secret:
        logger.error("BREVO_WEBHOOK_SECRET is not configured; rejecting webhook request (fail closed).")
        return HttpResponseForbidden("Forbidden: Webhook secret not configured.")

    provided_secret = (
        request.headers.get('X-Brevo-Webhook-Secret') or
        request.headers.get('X-Webhook-Token') or
        request.GET.get('token') or
        request.GET.get('secret') or
        ''
    )

    if not hmac.compare_digest(provided_secret, configured_secret):
        logger.warning(f"Rejected unauthorized Brevo webhook call from {get_client_ip(request)}")
        return HttpResponseForbidden("Forbidden: Invalid webhook secret.")

    try:
        payload = json.loads(request.body)
    except Exception as exc:
        logger.error(f"Failed to parse Brevo webhook JSON: {exc}")
        return HttpResponseBadRequest("Malformed JSON.")

    events = payload if isinstance(payload, list) else [payload]
    now = timezone.now()

    for item in events:
        event = item.get('event', '').lower().strip()
        email = item.get('email', '').strip()
        msg_id = item.get('message-id') or item.get('id') or ''

        target_log = None
        if msg_id:
            target_log = EmailLog.objects.filter(provider_message_id=msg_id).first()
        if not target_log and email:
            target_log = EmailLog.objects.filter(recipient__iexact=email).order_by('-created_at').first()

        if event in ('hard_bounce', 'blocked'):
            if target_log:
                target_log.bounce_type = 'hard'
                target_log.bounced_at = now
                target_log.save(update_fields=['bounce_type', 'bounced_at'])
            else:
                EmailLog.objects.create(
                    recipient=email,
                    subject=f"Brevo Event: {event}",
                    email_type='webhook_event',
                    status='failed',
                    bounce_type='hard',
                    bounced_at=now,
                )
            if email:
                Application.objects.filter(email__iexact=email).update(email_status='bounced')
                EmailSuppression.objects.get_or_create(email=email.lower(), defaults={'reason': 'hard_bounce'})
            logger.info(f"Processed Brevo {event} for {email}")

        elif event == 'soft_bounce':
            if target_log:
                target_log.bounce_type = 'soft'
                target_log.bounced_at = now
                target_log.save(update_fields=['bounce_type', 'bounced_at'])
            logger.info(f"Processed Brevo soft_bounce for {email}")

        elif event in ('spam', 'complaint'):
            if target_log:
                target_log.bounce_type = 'spam'
                target_log.bounced_at = now
                target_log.save(update_fields=['bounce_type', 'bounced_at'])
            if email:
                Application.objects.filter(email__iexact=email).update(email_status='complained')
                EmailSuppression.objects.get_or_create(email=email.lower(), defaults={'reason': 'spam'})
            logger.info(f"Processed Brevo spam complaint for {email}")

        elif event == 'unsubscribed':
            if email:
                EmailSuppression.objects.get_or_create(email=email.lower(), defaults={'reason': 'unsubscribe'})
            logger.info(f"Processed Brevo unsubscribe for {email}")

    return JsonResponse({'status': 'ok'})


def unsubscribe_view(request, token):
    """
    One-click signed unsubscribe confirmation and execution page for non-essential emails.
    """
    signer = TimestampSigner()
    try:
        email = signer.unsign(token, max_age=30 * 86400)
    except Exception:
        raise Http404("Invalid or expired unsubscribe link.")

    if request.method == 'POST':
        EmailSuppression.objects.get_or_create(
            email=email.lower().strip(),
            defaults={'reason': 'unsubscribe'}
        )
        return render(request, 'accounts/unsubscribe_success.html', {'email': email})

    is_suppressed = EmailSuppression.objects.filter(email__iexact=email).exists()
    return render(request, 'accounts/unsubscribe_confirm.html', {
        'email': email,
        'token': token,
        'is_suppressed': is_suppressed
    })
