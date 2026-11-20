from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib import messages
from django.conf import settings
from django.utils import timezone
from datetime import timedelta
from .models import MemberProfile, LoginAttempt, ActivityLog
from .forms import LoginForm, ForcePasswordChangeForm, ProfileUpdateForm
from applications.models import Application
from projects.models import Project
from ideas.models import Idea
from events.models import Event
from community.models import TeamMember


def get_client_ip(request):
    if getattr(settings, 'USE_X_FORWARDED_FOR', False):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '0.0.0.0')


def is_locked_out(ip, username):
    max_attempts = getattr(settings, 'LOGIN_MAX_ATTEMPTS', 5)
    lockout_minutes = getattr(settings, 'LOGIN_LOCKOUT_MINUTES', 15)
    cutoff = timezone.now() - timedelta(minutes=lockout_minutes)

    # Check IP failures
    if LoginAttempt.objects.filter(ip_address=ip, success=False, timestamp__gte=cutoff).count() >= max_attempts:
        return True

    # Check username failures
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
            login(request, user)
            LoginAttempt.objects.create(ip_address=ip, username=username, success=True)
            ActivityLog.objects.create(user=user, action='login', details=f'Logged in from {ip}')

            # Remember me for 30 days
            if request.POST.get('remember_me'):
                request.session.set_expiry(30 * 86400)
            else:
                request.session.set_expiry(0)

            # Check if must change password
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
    profile = None
    try:
        profile = request.user.member_profile
    except MemberProfile.DoesNotExist:
        pass

    recent_logs = ActivityLog.objects.filter(user=request.user)[:10]

    context = {
        'profile': profile,
        'project_count': Project.objects.count(),
        'idea_count': Idea.objects.filter(is_active=True).count(),
        'event_count': Event.objects.count(),
        'application_count': Application.objects.filter(status='new').count(),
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
