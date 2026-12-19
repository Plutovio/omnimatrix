import csv
import secrets
import string
from datetime import datetime, date
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, Http404
from django.utils import timezone
from django.utils.text import slugify
from django.core.signing import TimestampSigner
from django.urls import reverse
from django.conf import settings
from django.db import models
from django.db.models import Q, Count
from core.utils import get_unique_slug

from pathlib import Path
from projects.models import Project, ProjectCategory
from ideas.models import Idea, IdeaType, IdeaUpdate, IdeaSubmission
from events.models import Event, EventType, Competition, CompetitionTeamMember, EventRegistration
from memories.models import Album, AlbumSection, MediaItem
from community.models import Division, TeamMember, SkillTrack, SkillLevel
from applications.models import (
    Application, InterviewSlot, ApplicationStatusChange,
    InterviewFeedback, InterviewTimeRequest
)
from queries.models import Query as ClubQuery, FAQ as QueryFAQ
from core.models import SiteConfig, SiteStat
from accounts.models import MemberProfile, ActivityLog, EmailLog, EmailOutbox, EmailSuppression
from core.services import send_templated_email, deliver_outbox_email
from applications.emails import (
    send_application_status_email,
    send_interview_invite,
    send_interview_cancellation,
    send_verification_email,
)
from applications.services import (
    change_status,
    release_held_decision,
    revert_held_decision,
)


def is_authorized_staff(user):
    """Checks whether the user has privileges to access the in-website Admin Control Center."""
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    profile = getattr(user, 'member_profile', None)
    if profile and profile.role in [
        'super_admin',
        'core_team_lead',
        'division_lead',
        'content_contributor',
        'application_reviewer'
    ]:
        return True
    return False





def can_access_queries_tab(user, profile):
    """Only super_admin, core_team_lead and division_lead may access the Queries tab."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return bool(profile and profile.role in ('super_admin', 'core_team_lead', 'division_lead'))


def scoped_queries_qs(user, profile):
    """
    Admins see all queries.
    Division leads see queries assigned to members of their own division,
    plus unassigned queries in 'new' status.
    """
    qs = ClubQuery.objects.select_related('assigned_to', 'assigned_to__division', 'answered_by').order_by('-created_at')
    if user.is_superuser or (profile and profile.role in ('super_admin', 'core_team_lead')):
        return qs
    if profile and profile.role == 'division_lead' and profile.division:
        return qs.filter(
            Q(assigned_to__division=profile.division) |
            (Q(assigned_to__isnull=True) & Q(status='new'))
        )
    return ClubQuery.objects.none()


@login_required
def portal_view(request):
    """
    Comprehensive in-website Admin Control Center.
    Enables full model management without needing Django's default /admin/ interface.
    """
    if not is_authorized_staff(request.user):
        return render(request, '403.html', status=403)

    profile = getattr(request.user, 'member_profile', None)
    is_super = request.user.is_superuser or (profile and profile.role in ['super_admin', 'core_team_lead'])
    is_division_lead = bool(profile and profile.role == 'division_lead')
    can_manage_queries = can_access_queries_tab(request.user, profile)

    # Enforce 2FA for admin roles if enabled
    if is_super and getattr(settings, 'REQUIRE_2FA_FOR_ADMINS', not settings.DEBUG):
        if not getattr(request.user, 'is_verified', lambda: False)():
            from django_otp.plugins.otp_totp.models import TOTPDevice
            request.session['pre_2fa_user_id'] = request.user.id
            request.session['pre_2fa_next'] = request.get_full_path()
            if TOTPDevice.objects.filter(user=request.user, confirmed=True).exists():
                return redirect('accounts:otp_verify')
            else:
                return redirect('accounts:otp_setup')

    # Handle CSV Exports
    export_type = request.GET.get('export')
    if export_type:
        return handle_csv_export(request, export_type)

    active_tab = request.POST.get('active_tab') or request.GET.get('tab') or 'overview'

    ADMIN_ONLY_TABS = {'team', 'site_config', 'config', 'decisions', 'outbox', 'analytics'}
    if not is_super and active_tab in ADMIN_ONLY_TABS:
        return render(request, '403.html', status=403)
    if active_tab == 'queries' and not can_manage_queries:
        return render(request, '403.html', status=403)

    # Prevent division leads from directly requesting another division's scope via query string
    if is_division_lead and profile and profile.division:
        req_div_id = request.GET.get('division_id')
        req_div_slug = request.GET.get('division')
        if req_div_id and str(req_div_id) != str(profile.division_id):
            return render(request, '403.html', status=403)
        if req_div_slug and req_div_slug.lower() != profile.division.slug.lower():
            return render(request, '403.html', status=403)

    ROLE_PERMISSIONS = {
        'super_admin': 'ALL',
        'core_team_lead': 'ALL',
        'division_lead': {
            'add_project', 'edit_project', 'delete_project', 'toggle_project_featured',
            'add_competition', 'edit_competition', 'add_competition_member', 'remove_competition_member', 'delete_competition',
            'add_event', 'toggle_event_registration',
            'update_application_status', 'update_application_notes',
            'update_query', 'reply_query', 'promote_query_to_faq',
        },
        'application_reviewer': {
            'update_application_status', 'update_application_notes', 'update_application_email',
            'add_interview_slot', 'bulk_create_interview_slots', 'unbook_interview_slot', 'delete_interview_slot',
            'convert_pitch', 'update_pitch_status',
            'resend_interview_invite', 'bulk_accept_applications', 'bulk_waitlist_applications',
            'bulk_reject_applications', 'bulk_shortlist_applications',
            'submit_interview_feedback', 'resolve_time_request',
        },
        'division_member': set(),
        'content_contributor': {
            'add_project', 'edit_project',
            'add_idea', 'update_idea_stage', 'add_idea_update',
            'add_skill_track', 'edit_skill_level',
            'add_album', 'edit_album', 'delete_album',
            'add_media_item', 'edit_media_item', 'delete_media_item',
        }
    }

    # Handle POST Actions
    if request.method == 'POST':
        action = request.POST.get('action')
        redirect_tab = active_tab

        # Enforce role-based POST authorization
        if not is_super:
            user_role = profile.role if profile else ''
            allowed_actions = ROLE_PERMISSIONS.get(user_role, set())
            if allowed_actions != 'ALL' and action not in allowed_actions:
                messages.error(request, f"Permission denied: Your role does not allow this action ({action}).")
                return redirect(f"{reverse('accounts:admin_portal')}?tab={redirect_tab}")

            # Division lead scoping checks on project/competition/application actions
            if user_role in ('division_lead', 'division_member') and profile and profile.division:
                if action in ['edit_project', 'delete_project', 'toggle_project_featured']:
                    proj_id = request.POST.get('project_id')
                    if proj_id:
                        p = Project.objects.filter(id=proj_id).first()
                        if p:
                            div_name = profile.division.name.lower()
                            cat_name = p.category.name.lower() if p.category else ''
                            p_div = p.division.lower() if p.division else ''
                            if cat_name != div_name and p_div != div_name:
                                return render(request, '403.html', status=403)

                if action in ['edit_competition', 'delete_competition', 'add_competition_member', 'remove_competition_member']:
                    comp_id = request.POST.get('competition_id')
                    if comp_id:
                        c_obj = Competition.objects.filter(id=comp_id).first()
                        if c_obj and c_obj.track != profile.division:
                            return render(request, '403.html', status=403)

                if action in ['update_application_status', 'update_application_notes']:
                    app_id = request.POST.get('application_id')
                    if app_id:
                        app_obj = Application.objects.filter(id=app_id).first()
                        if app_obj and app_obj.assigned_division != profile.division:
                            return render(request, '403.html', status=403)

        # ---------------------------------------------------------
        # PROJECTS ACTIONS
        # ---------------------------------------------------------
        if action == 'add_project':
            name = request.POST.get('name', '').strip()
            category_id = request.POST.get('category')
            short_desc = request.POST.get('short_description', '').strip()
            full_desc = request.POST.get('full_description', '').strip()
            problem = request.POST.get('problem_solved', '').strip()
            technologies = request.POST.get('technologies', '').strip()
            team_members = request.POST.get('team_members', '').strip()
            status = request.POST.get('status', 'planned')
            github_link = request.POST.get('github_link', '').strip()
            demo_link = request.POST.get('demo_link', '').strip()
            paper_link = request.POST.get('paper_link', '').strip()
            featured = request.POST.get('featured') == 'on'
            division = request.POST.get('division', '').strip()

            if name and short_desc and full_desc:
                cat = ProjectCategory.objects.filter(id=category_id).first() if category_id else None
                slug = get_unique_slug(Project, name)
                proj = Project.objects.create(
                    name=name,
                    slug=slug,
                    category=cat,
                    short_description=short_desc,
                    full_description=full_desc,
                    problem_solved=problem,
                    team_members=team_members,
                    status=status,
                    github_link=github_link,
                    demo_link=demo_link,
                    paper_link=paper_link,
                    featured=featured,
                    division=division,
                )
                if 'cover_image' in request.FILES:
                    proj.cover_image = request.FILES['cover_image']
                    proj.save()
                if technologies:
                    for tag in [t.strip() for t in technologies.split(',') if t.strip()]:
                        proj.technologies.add(tag)

                ActivityLog.objects.create(
                    user=request.user,
                    action='create',
                    model_name='Project',
                    object_id=str(proj.id),
                    object_repr=proj.name,
                    details='Created via In-Website Admin Portal'
                )
                messages.success(request, f'Project "{proj.name}" created successfully!')
            else:
                messages.error(request, 'Please fill in all required project fields.')
            redirect_tab = 'projects'

        elif action == 'edit_project':
            proj_id = request.POST.get('project_id')
            proj = get_object_or_404(Project, id=proj_id)
            proj.name = request.POST.get('name', proj.name).strip()
            category_id = request.POST.get('category')
            proj.category = ProjectCategory.objects.filter(id=category_id).first() if category_id else None
            proj.short_description = request.POST.get('short_description', proj.short_description).strip()
            proj.full_description = request.POST.get('full_description', proj.full_description).strip()
            proj.problem_solved = request.POST.get('problem_solved', '').strip()
            proj.team_members = request.POST.get('team_members', '').strip()
            proj.status = request.POST.get('status', proj.status)
            proj.github_link = request.POST.get('github_link', '').strip()
            proj.demo_link = request.POST.get('demo_link', '').strip()
            proj.paper_link = request.POST.get('paper_link', '').strip()
            proj.featured = request.POST.get('featured') == 'on'
            proj.division = request.POST.get('division', '').strip()
            if 'cover_image' in request.FILES:
                proj.cover_image = request.FILES['cover_image']
            proj.save()

            technologies = request.POST.get('technologies', '').strip()
            if technologies:
                proj.technologies.set([t.strip() for t in technologies.split(',') if t.strip()])

            ActivityLog.objects.create(
                user=request.user,
                action='edit',
                model_name='Project',
                object_id=str(proj.id),
                object_repr=proj.name,
                details='Updated via In-Website Admin Portal'
            )
            messages.success(request, f'Project "{proj.name}" updated.')
            redirect_tab = 'projects'

        elif action == 'delete_project':
            proj_id = request.POST.get('project_id')
            proj = get_object_or_404(Project, id=proj_id)
            title = proj.name
            proj.delete()
            messages.info(request, f'Project "{title}" deleted.')
            redirect_tab = 'projects'

        elif action == 'toggle_project_featured':
            proj_id = request.POST.get('project_id')
            proj = get_object_or_404(Project, id=proj_id)
            proj.featured = not proj.featured
            proj.save()
            state = "featured" if proj.featured else "unfeatured"
            messages.success(request, f'Project "{proj.name}" is now {state}.')
            redirect_tab = 'projects'

        # ---------------------------------------------------------
        # IDEAS ACTIONS
        # ---------------------------------------------------------
        elif action == 'add_idea':
            title = request.POST.get('title', '').strip()
            type_id = request.POST.get('idea_type')
            stage = request.POST.get('stage', 'idea')
            short_desc = request.POST.get('short_description', '').strip()
            full_desc = request.POST.get('full_description', '').strip()
            tags = request.POST.get('tags', '').strip()
            division = request.POST.get('division', '').strip()
            proj_id = request.POST.get('linked_project')

            if title and short_desc:
                itype = IdeaType.objects.filter(id=type_id).first() if type_id else IdeaType.objects.first()
                lproj = Project.objects.filter(id=proj_id).first() if proj_id else None
                slug = get_unique_slug(Idea, title)
                idea = Idea.objects.create(
                    title=title,
                    slug=slug,
                    idea_type=itype,
                    stage=stage,
                    short_description=short_desc,
                    full_description=full_desc,
                    tags=tags,
                    division=division,
                    linked_project=lproj
                )
                if 'cover_image' in request.FILES:
                    idea.cover_image = request.FILES['cover_image']
                    idea.save()
                messages.success(request, f'Roadmap Idea "{idea.title}" added.')
            redirect_tab = 'ideas'

        elif action == 'update_idea_stage':
            idea_id = request.POST.get('idea_id')
            idea = get_object_or_404(Idea, id=idea_id)
            new_stage = request.POST.get('stage')
            if new_stage in dict(Idea.STAGE_CHOICES):
                idea.stage = new_stage
                idea.save()
                messages.success(request, f'Idea "{idea.title}" stage changed to {idea.get_stage_display()}.')
            redirect_tab = 'ideas'

        elif action == 'add_idea_update':
            idea_id = request.POST.get('idea_id')
            idea = get_object_or_404(Idea, id=idea_id)
            update_title = request.POST.get('update_title', '').strip()
            update_text = request.POST.get('update_text', '').strip()
            if update_title and update_text:
                IdeaUpdate.objects.create(
                    idea=idea,
                    title=update_title,
                    text=update_text,
                    date=timezone.now().date()
                )
                messages.success(request, f'Progress update posted to "{idea.title}".')
            redirect_tab = 'ideas'

        elif action == 'delete_idea':
            idea_id = request.POST.get('idea_id')
            idea = get_object_or_404(Idea, id=idea_id)
            idea.delete()
            messages.info(request, 'Idea deleted.')
            redirect_tab = 'ideas'

        # ---------------------------------------------------------
        # COMPETITIONS ACTIONS
        # ---------------------------------------------------------
        elif action == 'add_competition':
            title = request.POST.get('title', '').strip()
            theme = request.POST.get('theme', 'Sorting Systems').strip()
            level = request.POST.get('level', 'national')
            track_id = request.POST.get('track')
            month_window = request.POST.get('month_window', '').strip()
            deadline_str = request.POST.get('deadline', '').strip()
            short_desc = request.POST.get('short_description', '').strip()
            status = request.POST.get('status', 'upcoming')
            team_lead_id = request.POST.get('team_lead')
            linked_proj_id = request.POST.get('linked_project')

            if title:
                track = Division.objects.filter(id=track_id).first() if track_id else None
                team_lead = TeamMember.objects.filter(id=team_lead_id).first() if team_lead_id else None
                lproj = Project.objects.filter(id=linked_proj_id).first() if linked_proj_id else None
                slug = get_unique_slug(Competition, title)

                deadline = None
                if deadline_str:
                    try:
                        deadline = datetime.fromisoformat(deadline_str)
                        if timezone.is_naive(deadline):
                            deadline = timezone.make_aware(deadline)
                    except ValueError:
                        pass

                comp = Competition.objects.create(
                    title=title,
                    slug=slug,
                    theme=theme,
                    level=level,
                    track=track,
                    month_window=month_window,
                    deadline=deadline,
                    short_description=short_desc,
                    status=status,
                    team_lead=team_lead,
                    linked_project=lproj
                )
                messages.success(request, f'Competition "{comp.title}" created.')
            redirect_tab = 'competitions'

        elif action == 'edit_competition':
            comp_id = request.POST.get('competition_id')
            comp = get_object_or_404(Competition, id=comp_id)
            comp.title = request.POST.get('title', comp.title).strip()
            comp.theme = request.POST.get('theme', comp.theme).strip()
            comp.level = request.POST.get('level', comp.level)
            track_id = request.POST.get('track')
            comp.track = Division.objects.filter(id=track_id).first() if track_id else None
            comp.month_window = request.POST.get('month_window', comp.month_window).strip()
            deadline_str = request.POST.get('deadline', '').strip()
            if deadline_str:
                try:
                    d = datetime.fromisoformat(deadline_str)
                    if timezone.is_naive(d):
                        d = timezone.make_aware(d)
                    comp.deadline = d
                except ValueError:
                    pass
            comp.short_description = request.POST.get('short_description', comp.short_description).strip()
            comp.status = request.POST.get('status', comp.status)
            team_lead_id = request.POST.get('team_lead')
            comp.team_lead = TeamMember.objects.filter(id=team_lead_id).first() if team_lead_id else None
            comp.save()
            messages.success(request, f'Competition "{comp.title}" updated.')
            redirect_tab = 'competitions'

        elif action == 'add_competition_member':
            comp_id = request.POST.get('competition_id')
            member_id = request.POST.get('member_id')
            role = request.POST.get('role', 'Squad Member').strip()
            comp = get_object_or_404(Competition, id=comp_id)
            member = get_object_or_404(TeamMember, id=member_id)
            CompetitionTeamMember.objects.update_or_create(
                competition=comp, member=member, defaults={'role': role}
            )
            messages.success(request, f'Added {member.name} ({role}) to {comp.title}.')
            redirect_tab = 'competitions'

        elif action == 'remove_competition_member':
            roster_id = request.POST.get('roster_id')
            roster_entry = get_object_or_404(CompetitionTeamMember, id=roster_id)
            roster_entry.delete()
            messages.info(request, 'Removed member from competition squad.')
            redirect_tab = 'competitions'

        elif action == 'delete_competition':
            comp_id = request.POST.get('competition_id')
            comp = get_object_or_404(Competition, id=comp_id)
            comp.delete()
            messages.info(request, 'Competition deleted.')
            redirect_tab = 'competitions'

        # ---------------------------------------------------------
        # EVENTS & REGISTRATION ACTIONS
        # ---------------------------------------------------------
        elif action == 'add_event':
            name = request.POST.get('name', '').strip()
            type_id = request.POST.get('event_type')
            date_str = request.POST.get('date', '').strip()
            end_date_str = request.POST.get('end_date', '').strip()
            location = request.POST.get('location', '').strip()
            desc = request.POST.get('description', '').strip()
            organizers = request.POST.get('organizers', '').strip()
            try:
                max_capacity = max(0, int(request.POST.get('max_capacity', '0') or '0'))
            except (ValueError, TypeError):
                max_capacity = 0
            allow_waitlist = request.POST.get('allow_waitlist') == 'on'
            reg_open = request.POST.get('registration_open') == 'on'
            reg_link = request.POST.get('registration_link', '').strip()
            status = request.POST.get('status', 'upcoming')

            if name and date_str and location and desc:
                try:
                    event_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                except (ValueError, TypeError):
                    messages.error(request, 'Invalid event date format (expected YYYY-MM-DD).')
                    return redirect(f"{request.path}?tab=events")

                event_end_date = None
                if end_date_str:
                    try:
                        event_end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
                    except (ValueError, TypeError):
                        messages.error(request, 'Invalid event end date format (expected YYYY-MM-DD).')
                        return redirect(f"{request.path}?tab=events")

                etype = EventType.objects.filter(id=type_id).first() if type_id else None
                slug = get_unique_slug(Event, name)
                evt = Event.objects.create(
                    name=name,
                    slug=slug,
                    event_type=etype,
                    date=event_date,
                    end_date=event_end_date,
                    location=location,
                    description=desc,
                    organizers=organizers,
                    max_capacity=max_capacity,
                    allow_waitlist=allow_waitlist,
                    registration_open=reg_open,
                    registration_link=reg_link,
                    status=status
                )
                if 'cover_image' in request.FILES:
                    evt.cover_image = request.FILES['cover_image']
                    evt.save()
                messages.success(request, f'Event "{evt.name}" created.')
            redirect_tab = 'events'

        elif action == 'toggle_event_registration':
            evt_id = request.POST.get('event_id')
            evt = get_object_or_404(Event, id=evt_id)
            evt.registration_open = not evt.registration_open
            evt.save()
            state = "Open" if evt.registration_open else "Closed"
            messages.success(request, f'On-site registration for "{evt.name}" is now {state}.')
            redirect_tab = 'events'

        elif action == 'delete_event':
            evt_id = request.POST.get('event_id')
            evt = get_object_or_404(Event, id=evt_id)
            evt.delete()
            messages.info(request, 'Event deleted.')
            redirect_tab = 'events'

        # ---------------------------------------------------------
        # MEMORIES (ALBUMS & MEDIA ITEMS) ACTIONS
        # ---------------------------------------------------------
        elif action == 'add_album':
            title = request.POST.get('title', '').strip()
            category = request.POST.get('category', 'hackathons')
            description = request.POST.get('description', '').strip()
            linked_event_id = request.POST.get('linked_event')
            linked_project_id = request.POST.get('linked_project')
            try:
                year = int(request.POST.get('year') or timezone.now().year)
            except (ValueError, TypeError):
                year = timezone.now().year
            try:
                order = max(0, int(request.POST.get('order') or 0))
            except (ValueError, TypeError):
                order = 0

            if title:
                if category not in dict(Album.CATEGORY_CHOICES):
                    category = 'hackathons'
                album = Album.objects.create(
                    title=title,
                    slug=get_unique_slug(Album, title),
                    year=year,
                    category=category,
                    description=description,
                    linked_event=Event.objects.filter(id=linked_event_id).first() if linked_event_id else None,
                    linked_project=Project.objects.filter(id=linked_project_id).first() if linked_project_id else None,
                    order=order,
                )
                if 'cover_image' in request.FILES:
                    album.cover_image = request.FILES['cover_image']
                    album.save()
                ActivityLog.objects.create(
                    user=request.user,
                    action='create',
                    model_name='Album',
                    object_id=str(album.id),
                    object_repr=album.title,
                    details='Created via Admin Portal'
                )
                messages.success(request, f'Memory album "{album.title}" created!')
            else:
                messages.error(request, 'Album title is required.')
            redirect_tab = 'memories'

        elif action == 'edit_album':
            album_id = request.POST.get('album_id')
            album = get_object_or_404(Album, id=album_id)
            album.title = request.POST.get('title', album.title).strip() or album.title
            category = request.POST.get('category', album.category)
            if category in dict(Album.CATEGORY_CHOICES):
                album.category = category
            album.description = request.POST.get('description', '').strip()
            try:
                album.year = int(request.POST.get('year') or album.year)
            except (ValueError, TypeError):
                pass
            try:
                album.order = max(0, int(request.POST.get('order') or album.order))
            except (ValueError, TypeError):
                pass
            linked_event_id = request.POST.get('linked_event')
            linked_project_id = request.POST.get('linked_project')
            album.linked_event = Event.objects.filter(id=linked_event_id).first() if linked_event_id else None
            album.linked_project = Project.objects.filter(id=linked_project_id).first() if linked_project_id else None
            if 'cover_image' in request.FILES:
                album.cover_image = request.FILES['cover_image']
            album.save()
            ActivityLog.objects.create(
                user=request.user,
                action='edit',
                model_name='Album',
                object_id=str(album.id),
                object_repr=album.title,
                details='Updated via Admin Portal'
            )
            messages.success(request, f'Memory album "{album.title}" updated.')
            redirect_tab = 'memories'

        elif action == 'delete_album':
            album_id = request.POST.get('album_id')
            album = get_object_or_404(Album, id=album_id)
            title = album.title
            album.delete()
            ActivityLog.objects.create(
                user=request.user,
                action='delete',
                model_name='Album',
                object_id=str(album_id),
                object_repr=title,
                details='Deleted via Admin Portal'
            )
            messages.info(request, f'Memory album "{title}" deleted.')
            redirect_tab = 'memories'

        elif action == 'add_media_item':
            album_id = request.POST.get('album')
            album = get_object_or_404(Album, id=album_id)
            media_type = request.POST.get('media_type', 'photo')
            if media_type not in dict(MediaItem.MEDIA_TYPE_CHOICES):
                media_type = 'photo'
            caption = request.POST.get('caption', '').strip()
            video_url = request.POST.get('video_url', '').strip()
            date_str = request.POST.get('date', '').strip()
            featured = request.POST.get('featured') == 'on'
            try:
                order = max(0, int(request.POST.get('order') or 0))
            except (ValueError, TypeError):
                order = 0
            item_date = None
            if date_str:
                try:
                    item_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                except (ValueError, TypeError):
                    item_date = None

            item = MediaItem.objects.create(
                album=album,
                media_type=media_type,
                video_url=video_url,
                caption=caption,
                date=item_date,
                order=order,
                featured=featured,
            )
            if 'image' in request.FILES:
                item.image = request.FILES['image']
            if 'video' in request.FILES:
                item.video = request.FILES['video']
            item.save()
            ActivityLog.objects.create(
                user=request.user,
                action='create',
                model_name='MediaItem',
                object_id=str(item.id),
                object_repr=str(item),
                details='Added memory media item via Admin Portal'
            )
            messages.success(request, f'Media item added to "{album.title}".')
            redirect_tab = 'memories'

        elif action == 'edit_media_item':
            item_id = request.POST.get('media_id')
            item = get_object_or_404(MediaItem, id=item_id)
            album_id = request.POST.get('album')
            if album_id:
                item.album = get_object_or_404(Album, id=album_id)
            media_type = request.POST.get('media_type', item.media_type)
            if media_type in dict(MediaItem.MEDIA_TYPE_CHOICES):
                item.media_type = media_type
            item.caption = request.POST.get('caption', '').strip()
            item.video_url = request.POST.get('video_url', '').strip()
            item.featured = request.POST.get('featured') == 'on'
            date_str = request.POST.get('date', '').strip()
            if date_str:
                try:
                    item.date = datetime.strptime(date_str, '%Y-%m-%d').date()
                except (ValueError, TypeError):
                    pass
            else:
                item.date = None
            try:
                item.order = max(0, int(request.POST.get('order') or item.order))
            except (ValueError, TypeError):
                pass
            if 'image' in request.FILES:
                item.image = request.FILES['image']
            if 'video' in request.FILES:
                item.video = request.FILES['video']
            item.save()
            ActivityLog.objects.create(
                user=request.user,
                action='edit',
                model_name='MediaItem',
                object_id=str(item.id),
                object_repr=str(item),
                details='Updated memory media item via Admin Portal'
            )
            messages.success(request, 'Memory media item updated.')
            redirect_tab = 'memories'

        elif action == 'delete_media_item':
            item_id = request.POST.get('media_id')
            item = get_object_or_404(MediaItem, id=item_id)
            repr_str = str(item)
            item.delete()
            ActivityLog.objects.create(
                user=request.user,
                action='delete',
                model_name='MediaItem',
                object_id=str(item_id),
                object_repr=repr_str,
                details='Deleted memory media item via Admin Portal'
            )
            messages.info(request, 'Memory media item deleted.')
            redirect_tab = 'memories'

        elif action == 'update_registration_status':
            reg_id = request.POST.get('registration_id')
            new_status = request.POST.get('status')
            reg = get_object_or_404(EventRegistration, id=reg_id)
            if new_status in dict(EventRegistration.STATUS_CHOICES):
                reg.status = new_status
                reg.save()
                messages.success(request, f'Registration for {reg.name} set to {reg.get_status_display()}.')
            redirect_tab = 'registrations'

        elif action == 'delete_registration':
            reg_id = request.POST.get('registration_id')
            reg = get_object_or_404(EventRegistration, id=reg_id)
            reg.delete()
            messages.info(request, 'Registration record removed.')
            redirect_tab = 'registrations'

        # ---------------------------------------------------------
        # APPLICATIONS & INTERVIEW ACTIONS
        # ---------------------------------------------------------
        elif action == 'update_application_status':
            app_id = request.POST.get('application_id')
            new_status = request.POST.get('status')
            assigned_division_id = request.POST.get('assigned_division')
            send_email_val = request.POST.get('send_email', 'true').strip().lower()
            send_email = send_email_val in ('true', '1', 'on', 'yes')
            feedback_message = request.POST.get('feedback_message', '').strip()
            hold_param = request.POST.get('hold')
            hold = True if hold_param == 'true' else (False if hold_param == 'false' else None)

            app = get_object_or_404(Application, id=app_id)

            if assigned_division_id:
                app.assigned_division_id = assigned_division_id if assigned_division_id != 'none' else None
                app.save(update_fields=['assigned_division'])

            res = change_status(
                application=app,
                new_status=new_status,
                user=request.user,
                source='portal',
                send_email=send_email,
                feedback_message=feedback_message,
                hold=hold,
            )

            if res['held']:
                messages.info(request, f"Application for {app.name} set to {new_status} (Held - pending core team release).")
            elif res['email_result'] == 'skipped_no_email':
                messages.warning(request, f"Application for {app.name} updated to {app.get_status_display()} (Warning: No email on file).")
            elif res['email_result'] in ('queued', 'sent'):
                messages.success(request, f"Application for {app.name} updated to {app.get_status_display()} and email queued for {app.email}.")
            elif res['email_result'] == 'skipped_suppressed':
                messages.info(request, f"Application for {app.name} updated to {app.get_status_display()} (email suppressed by reviewer).")
            elif res['email_result'] == 'skipped_duplicate':
                messages.info(request, f"Application for {app.name} updated to {app.get_status_display()} (duplicate email skipped).")
            else:
                messages.success(request, f"Application for {app.name} updated to {app.get_status_display()}.")
            redirect_tab = 'applications'

        elif action == 'update_application_email':
            app_id = request.POST.get('application_id')
            new_email = request.POST.get('email', '').strip()
            app = get_object_or_404(Application, id=app_id)
            if new_email:
                app.email = new_email
                app.email_verified = False
                app.email_status = 'ok'
                app.save(update_fields=['email', 'email_verified', 'email_status'])
                send_verification_email(app)
                messages.success(request, f"Email address for {app.name} updated to {new_email} and verification resent.")
            redirect_tab = 'applications'

        elif action == 'release_decision':
            if not is_super:
                messages.error(request, "Permission denied: Only core team leads and super admins can release held decisions.")
            else:
                app_id = request.POST.get('application_id')
                app = get_object_or_404(Application, id=app_id)
                res = release_held_decision(app, released_by=request.user)
                messages.success(request, f"Decision for {app.name} ({app.status}) released. Candidate email queued.")
            redirect_tab = 'decisions'

        elif action == 'bulk_release_decisions':
            if not is_super:
                messages.error(request, "Permission denied: Only core team leads and super admins can release held decisions.")
            else:
                app_ids = request.POST.getlist('selected_applications')
                outcome = request.POST.get('outcome')
                if outcome:
                    held_apps = Application.objects.filter(decision_state='held', status=outcome)
                else:
                    held_apps = Application.objects.filter(decision_state='held', id__in=app_ids)
                count = 0
                for ha in held_apps:
                    release_held_decision(ha, released_by=request.user)
                    count += 1
                messages.success(request, f"Successfully released {count} held decision(s). Candidate emails queued.")
            redirect_tab = 'decisions'

        elif action == 'revert_decision':
            if not is_super:
                messages.error(request, "Permission denied: Only core team leads and super admins can revert held decisions.")
            else:
                app_id = request.POST.get('application_id')
                app = get_object_or_404(Application, id=app_id)
                revert_held_decision(app, reverted_by=request.user)
                messages.info(request, f"Decision for {app.name} reverted back to {app.status}. No email sent.")
            redirect_tab = 'decisions'

        elif action == 'resend_interview_invite':
            app_id = request.POST.get('application_id')
            app = get_object_or_404(Application, id=app_id)
            if app.status != 'shortlisted':
                messages.error(request, f'Cannot resend invite: {app.name} is not shortlisted.')
            else:
                res = send_interview_invite(app, resend=True)
                if res in ('sent', 'queued'):
                    messages.success(request, f'Interview booking link successfully resent to {app.name} ({app.email}).')
                elif res == 'skipped_no_email':
                    messages.warning(request, f'Cannot send invite: No email on file for {app.name}.')
                else:
                    messages.info(request, f'Interview link recently dispatched for {app.name}.')
            redirect_tab = 'applications'

        elif action in ('bulk_accept_applications', 'bulk_waitlist_applications', 'bulk_reject_applications', 'bulk_shortlist_applications'):
            status_map = {
                'bulk_accept_applications': 'accepted',
                'bulk_waitlist_applications': 'waitlisted',
                'bulk_reject_applications': 'rejected',
                'bulk_shortlist_applications': 'shortlisted',
            }
            target_status = status_map[action]
            app_ids = request.POST.getlist('selected_applications')
            send_email = request.POST.get('send_email', 'true').strip().lower() in ('true', '1', 'on', 'yes')
            queued, held, skipped, failed = 0, 0, 0, 0
            for aid in app_ids:
                try:
                    app_obj = Application.objects.filter(id=aid).first()
                    if app_obj:
                        res = change_status(app_obj, target_status, user=request.user, source='bulk', send_email=send_email)
                        if res['held']:
                            held += 1
                        elif res['email_result'] in ('queued', 'sent'):
                            queued += 1
                        else:
                            skipped += 1
                except Exception as err:
                    failed += 1
                    logger.exception(f"Bulk action failed for application #{aid}: {err}")
            messages.success(request, f"Bulk {target_status}: {len(app_ids)} selected. Queued: {queued}, Held: {held}, Skipped: {skipped}, Failed: {failed}.")
            redirect_tab = 'applications'

        elif action == 'update_application_notes':
            app_id = request.POST.get('application_id')
            notes = request.POST.get('notes', '')
            app = get_object_or_404(Application, id=app_id)
            app.notes = notes
            app.save(update_fields=['notes'])
            messages.success(request, f'Internal notes saved for {app.name}.')
            redirect_tab = 'applications'

        elif action == 'add_interview_slot':
            reviewer_id = request.POST.get('reviewer')
            start_str = request.POST.get('start_time', '').strip()
            end_str = request.POST.get('end_time', '').strip()
            location = request.POST.get('location_or_link', 'Omnimatrix Lab / Google Meet').strip()

            if start_str and end_str:
                rev = MemberProfile.objects.filter(id=reviewer_id).first() if reviewer_id else profile
                try:
                    start_time = datetime.fromisoformat(start_str)
                    end_time = datetime.fromisoformat(end_str)
                    if timezone.is_naive(start_time):
                        start_time = timezone.make_aware(start_time)
                    if timezone.is_naive(end_time):
                        end_time = timezone.make_aware(end_time)
                    slot = InterviewSlot(
                        reviewer=rev,
                        start_time=start_time,
                        end_time=end_time,
                        location_or_link=location,
                        is_booked=False
                    )
                    slot.full_clean()
                    slot.save()
                    messages.success(request, f'Interview slot added for {slot.start_time.strftime("%b %d, %H:%M")}.')
                except Exception as exc:
                    messages.error(request, f'Error creating interview slot: {exc}')
            redirect_tab = 'interviews'

        elif action == 'bulk_create_interview_slots':
            date_start_str = request.POST.get('date_start')
            date_end_str = request.POST.get('date_end')
            time_start_str = request.POST.get('daily_start_time', '10:00').strip()
            time_end_str = request.POST.get('daily_end_time', '18:00').strip()
            duration_mins = int(request.POST.get('slot_duration', 30))
            break_mins = int(request.POST.get('break_duration', 10))
            reviewer_id = request.POST.get('reviewer')
            location = request.POST.get('location_or_link', 'Omnimatrix Lab / Google Meet').strip()

            rev = MemberProfile.objects.filter(id=reviewer_id).first() if reviewer_id else profile
            created_count, skipped_count = 0, 0

            try:
                d_start = datetime.strptime(date_start_str, '%Y-%m-%d').date()
                d_end = datetime.strptime(date_end_str, '%Y-%m-%d').date()
                t_start = datetime.strptime(time_start_str, '%H:%M').time()
                t_end = datetime.strptime(time_end_str, '%H:%M').time()

                curr_date = d_start
                step_delta = timedelta(minutes=duration_mins + break_mins)
                slot_duration = timedelta(minutes=duration_mins)

                with transaction.atomic():
                    while curr_date <= d_end:
                        slot_start_dt = datetime.combine(curr_date, t_start)
                        day_end_dt = datetime.combine(curr_date, t_end)
                        if timezone.is_naive(slot_start_dt):
                            slot_start_dt = timezone.make_aware(slot_start_dt)
                            day_end_dt = timezone.make_aware(day_end_dt)

                        while slot_start_dt + slot_duration <= day_end_dt:
                            slot_end_dt = slot_start_dt + slot_duration
                            slot = InterviewSlot(
                                reviewer=rev,
                                start_time=slot_start_dt,
                                end_time=slot_end_dt,
                                location_or_link=location,
                                is_booked=False
                            )
                            try:
                                slot.full_clean()
                                slot.save()
                                created_count += 1
                            except Exception:
                                skipped_count += 1
                            slot_start_dt += step_delta

                        curr_date += timedelta(days=1)

                messages.success(request, f"Bulk slot generation complete: Created {created_count} slots. Skipped {skipped_count} conflicting slots.")
            except Exception as err:
                messages.error(request, f"Bulk generation failed: {err}")
            redirect_tab = 'interviews'

        elif action == 'submit_interview_feedback':
            slot_id = request.POST.get('slot_id')
            slot = get_object_or_404(InterviewSlot, id=slot_id)
            tech_s = int(request.POST.get('score_technical', 3))
            comm_s = int(request.POST.get('score_communication', 3))
            att_s = int(request.POST.get('score_attitude', 3))
            recommendation = request.POST.get('recommendation', 'yes')
            f_notes = request.POST.get('notes', '').strip()

            scores_dict = {'technical': tech_s, 'communication': comm_s, 'attitude': att_s}
            InterviewFeedback.objects.update_or_create(
                slot=slot,
                defaults={
                    'application': slot.application,
                    'reviewer': profile,
                    'scores': scores_dict,
                    'recommendation': recommendation,
                    'notes': f_notes,
                }
            )
            messages.success(request, f"Feedback submitted for {slot.application.name if slot.application else 'candidate'}.")
            redirect_tab = 'interviews'

        elif action == 'resolve_time_request':
            req_id = request.POST.get('request_id')
            treq = get_object_or_404(InterviewTimeRequest, id=req_id)
            treq.resolved = True
            treq.save(update_fields=['resolved'])
            messages.success(request, f"Time request by {treq.application.name} marked resolved.")
            redirect_tab = 'interviews'

        elif action == 'unbook_interview_slot':
            slot_id = request.POST.get('slot_id')
            slot = get_object_or_404(InterviewSlot, id=slot_id)
            target_app = slot.application
            slot_copy = slot
            slot.is_booked = False
            slot.application = None
            slot.save()
            if target_app:
                send_interview_cancellation(target_app, slot_copy, cancelled_by='staff')
                messages.success(request, f'Interview slot unbooked and reopened. Cancellation notification sent to {target_app.name}.')
            else:
                messages.success(request, 'Interview slot unbooked and reopened.')
            redirect_tab = 'interviews'

        elif action == 'delete_interview_slot':
            slot_id = request.POST.get('slot_id')
            slot = get_object_or_404(InterviewSlot, id=slot_id)
            target_app = slot.application
            slot_copy = slot
            if slot.is_booked and target_app:
                send_interview_cancellation(target_app, slot_copy, cancelled_by='staff')
            slot.delete()
            messages.info(request, 'Interview slot deleted.')
            redirect_tab = 'interviews'

        elif action in ['retry_outbox_email', 'retry_failed_email']:
            outbox_id = request.POST.get('outbox_id')
            log_id = request.POST.get('log_id')
            email_log = None
            outbox = None
            if log_id:
                email_log = get_object_or_404(EmailLog, id=log_id)
                outbox = email_log.outbox or EmailOutbox.objects.filter(dedup_key=email_log.dedup_key).first()
            elif outbox_id:
                outbox = get_object_or_404(EmailOutbox, id=outbox_id)

            if outbox:
                outbox.status = 'pending'
                outbox.send_after = timezone.now()
                outbox.last_error = ''
                outbox.save(update_fields=['status', 'send_after', 'last_error'])
                if getattr(settings, 'EMAIL_SEND_IMMEDIATELY', True):
                    deliver_outbox_email(outbox)
                    if email_log:
                        email_log.refresh_from_db()
                    messages.success(request, f"Outbox email #{outbox.id} retried.")
                else:
                    messages.success(request, f"Outbox email #{outbox.id} marked pending for delivery.")
            elif email_log:
                email_log.status = 'sent'
                email_log.error_message = ''
                email_log.save(update_fields=['status', 'error_message'])
                messages.success(request, f"Email log #{email_log.id} retried.")
            redirect_tab = 'emails'

        elif action == 'cancel_outbox_email':
            outbox_id = request.POST.get('outbox_id')
            outbox = get_object_or_404(EmailOutbox, id=outbox_id)
            outbox.status = 'cancelled'
            outbox.last_error = f"Cancelled by {request.user.username} via Portal"
            outbox.save(update_fields=['status', 'last_error'])
            messages.info(request, f"Outbox email #{outbox.id} cancelled.")
            redirect_tab = 'emails'

        elif action == 'delete_applicant_data':
            if not request.user.is_superuser:
                messages.error(request, "Permission denied: Only super admins can purge applicant records.")
            else:
                app_id = request.POST.get('application_id')
                app = get_object_or_404(Application, id=app_id)
                with transaction.atomic():
                    InterviewFeedback.objects.filter(application=app).delete()
                    InterviewTimeRequest.objects.filter(application=app).delete()
                    InterviewSlot.objects.filter(application=app).update(application=None, is_booked=False)
                    EmailLog.objects.filter(application=app).update(recipient='deleted@omnimatrix.club')
                    EmailOutbox.objects.filter(application=app).delete()
                    app_name = app.name
                    app.delete()
                messages.success(request, f"Applicant record for {app_name} permanently purged per erasure request.")
            redirect_tab = 'applications'
            redirect_tab = 'interviews'

        # ---------------------------------------------------------
        # IDEA SUBMISSIONS (PITCHES) ACTIONS
        # ---------------------------------------------------------
        elif action == 'convert_pitch':
            sub_id = request.POST.get('submission_id')
            submission = get_object_or_404(IdeaSubmission, id=sub_id)
            if not submission.converted_idea:
                slug = get_unique_slug(Idea, submission.title)
                new_idea = Idea.objects.create(
                    title=submission.title,
                    slug=slug,
                    idea_type=IdeaType.objects.first(),
                    short_description=submission.description[:280],
                    full_description=submission.description,
                    stage='idea',
                    tags=submission.track,
                    division=submission.get_track_display(),
                )
                submission.converted_idea = new_idea
                submission.status = 'accepted'
                submission.save()

                ActivityLog.objects.create(
                    user=request.user,
                    action='create',
                    model_name='Idea',
                    object_id=str(new_idea.id),
                    object_repr=new_idea.title,
                    details=f"Converted from IdeaSubmission #{submission.id}",
                )

                if submission.email:
                    send_templated_email(
                        recipient=submission.email,
                        subject=f"Idea Accepted: {submission.title} - Omnimatrix",
                        html_template="emails/idea_status_update.html",
                        context={'submission': submission},
                        email_type='idea_accepted',
                        dedup_key=f'idea_accepted_{submission.id}',
                    )
                messages.success(request, f'Converted "{submission.title}" to public Roadmap Idea!')
            redirect_tab = 'pitches'

        elif action == 'update_pitch_status':
            sub_id = request.POST.get('submission_id')
            new_status = request.POST.get('status')
            reviewer_notes = request.POST.get('reviewer_notes')
            sub = get_object_or_404(IdeaSubmission, id=sub_id)
            updated_fields = []
            if new_status and new_status in dict(IdeaSubmission.STATUS_CHOICES):
                sub.status = new_status
                updated_fields.append('status')
            if reviewer_notes is not None:
                sub.reviewer_notes = reviewer_notes.strip()
                updated_fields.append('reviewer_notes')
            if updated_fields:
                sub.save(update_fields=updated_fields)
                messages.success(request, f'Idea "{sub.title}" updated ({sub.get_status_display()}).')
            redirect_tab = 'pitches'

        # ---------------------------------------------------------
        # QUERIES ACTIONS (Admin + Division Lead scoped)
        # ---------------------------------------------------------
        elif action in ('update_query', 'reply_query', 'promote_query_to_faq'):
            if not can_manage_queries:
                return render(request, '403.html', status=403)

            q_id = request.POST.get('query_id')
            q_obj = get_object_or_404(ClubQuery, id=q_id)
            if not scoped_queries_qs(request.user, profile).filter(pk=q_obj.pk).exists():
                return render(request, '403.html', status=403)

            if action == 'update_query':
                new_status = request.POST.get('status', '').strip()
                assigned_id = request.POST.get('assigned_to', '').strip()
                internal_notes = request.POST.get('internal_notes')
                public_question = request.POST.get('public_question')
                want_publish = request.POST.get('is_public_published') == 'on'

                if new_status in dict(ClubQuery.STATUS_CHOICES):
                    q_obj.status = new_status
                q_obj.assigned_to = TeamMember.objects.filter(id=assigned_id).first() if assigned_id else None
                if internal_notes is not None:
                    q_obj.internal_notes = internal_notes.strip()
                if public_question is not None:
                    q_obj.public_question = public_question.strip()

                if want_publish and not q_obj.is_public_requested:
                    q_obj.is_public_published = False
                    messages.error(request, 'Cannot publish this query: the asker did not opt in to making it public.')
                elif want_publish and not q_obj.public_question:
                    q_obj.is_public_published = False
                    messages.error(request, 'Please fill in a sanitised Public Question before publishing.')
                else:
                    q_obj.is_public_published = want_publish

                q_obj.save()
                ActivityLog.objects.create(
                    user=request.user,
                    action='edit',
                    model_name='Query',
                    object_id=str(q_obj.id),
                    object_repr=f'{q_obj.reference_id} - {q_obj.subject}',
                    details=f'Updated query status={q_obj.status}',
                )
                messages.success(request, f'Query {q_obj.reference_id} updated.')
                redirect_tab = 'queries'

            elif action == 'reply_query':
                reply_text = (request.POST.get('public_answer') or '').strip()
                public_question = (request.POST.get('public_question') or '').strip()
                want_publish = request.POST.get('is_public_published') == 'on'
                if not reply_text:
                    messages.error(request, 'Please write a reply before sending.')
                else:
                    q_obj.public_answer = reply_text
                    if public_question:
                        q_obj.public_question = public_question
                    q_obj.status = 'answered'
                    q_obj.answered_by = request.user
                    q_obj.answered_at = timezone.now()

                    if want_publish:
                        if not q_obj.is_public_requested:
                            q_obj.is_public_published = False
                            messages.warning(request, 'Reply sent, but NOT published: the asker did not opt in to making this query public.')
                        elif not q_obj.public_question:
                            q_obj.is_public_published = False
                            messages.warning(request, 'Reply sent, but NOT published: add a sanitised Public Question first.')
                        else:
                            q_obj.is_public_published = True
                    q_obj.save()

                    send_templated_email(
                        recipient=q_obj.email,
                        subject=f'Reply to Your Query [{q_obj.reference_id}]: {q_obj.subject}',
                        html_template='emails/query_reply.html',
                        text_template='emails/query_reply.txt',
                        context={'query': q_obj},
                        email_type='query_reply',
                        dedup_key=f'query_reply_{q_obj.id}_{int(timezone.now().timestamp())}',
                    )
                    ActivityLog.objects.create(
                        user=request.user,
                        action='edit',
                        model_name='Query',
                        object_id=str(q_obj.id),
                        object_repr=f'{q_obj.reference_id} - {q_obj.subject}',
                        details='Replied to query and emailed asker',
                    )
                    messages.success(request, f'Reply sent to {q_obj.email} for {q_obj.reference_id} and marked Answered.')
                redirect_tab = 'queries'

            elif action == 'promote_query_to_faq':
                custom_faq_q = (request.POST.get('faq_question') or '').strip()
                if not q_obj.public_answer:
                    messages.error(request, 'Please add an answer before promoting this query to an FAQ.')
                elif not q_obj.is_public_requested and not custom_faq_q:
                    messages.error(
                        request,
                        'This query was submitted privately. Enter a generic FAQ question before promoting it so private details are not exposed.',
                    )
                else:
                    faq_question_text = custom_faq_q or q_obj.public_question or q_obj.subject
                    faq, created = QueryFAQ.objects.get_or_create(
                        question=faq_question_text,
                        defaults={
                            'answer': q_obj.public_answer,
                            'category': q_obj.category,
                            'is_published': True,
                        },
                    )
                    if not created:
                        faq.answer = q_obj.public_answer
                        faq.category = q_obj.category
                        faq.is_published = True
                        faq.save()
                    messages.success(request, f'Promoted {q_obj.reference_id} to a public FAQ entry!')
                redirect_tab = 'queries'

        # ---------------------------------------------------------
        # SKILL TRACKS & LEVELS ACTIONS
        # ---------------------------------------------------------
        elif action == 'add_skill_track':
            name = request.POST.get('name', '').strip()
            icon = request.POST.get('icon', '⚡').strip()
            desc = request.POST.get('description', '').strip()
            try:
                order = int(request.POST.get('order', '0') or '0')
            except (ValueError, TypeError):
                order = 0
            if name:
                slug = get_unique_slug(SkillTrack, name)
                track = SkillTrack.objects.create(
                    name=name, slug=slug, icon=icon, description=desc, order=order
                )
                # Create standard 3 levels default
                SkillLevel.objects.create(
                    track=track, level='basic', title='Core Foundations',
                    description='Foundational syntax and concepts', topics='Basics', order=0
                )
                SkillLevel.objects.create(
                    track=track, level='intermediate', title='Applied Systems',
                    description='Building practical architectures', topics='Frameworks, APIs', order=1
                )
                SkillLevel.objects.create(
                    track=track, level='advanced', title='Mastery & Optimization',
                    description='High performance engineering', topics='Advanced topics', order=2
                )
                messages.success(request, f'Skill Track "{track.name}" created with 3 tier levels.')
            redirect_tab = 'skills'

        elif action == 'edit_skill_level':
            level_id = request.POST.get('level_id')
            lvl = get_object_or_404(SkillLevel, id=level_id)
            lvl.title = request.POST.get('title', lvl.title).strip()
            lvl.description = request.POST.get('description', lvl.description).strip()
            lvl.topics = request.POST.get('topics', lvl.topics).strip()
            lvl.resource_links = request.POST.get('resource_links', lvl.resource_links).strip()
            lvl.save()
            messages.success(request, f'Updated {lvl.track.name} - {lvl.get_level_display()}.')
            redirect_tab = 'skills'

        elif action == 'delete_skill_track':
            track_id = request.POST.get('track_id')
            track = get_object_or_404(SkillTrack, id=track_id)
            track.delete()
            messages.info(request, 'Skill track deleted.')
            redirect_tab = 'skills'

        # ---------------------------------------------------------
        # TEAM MEMBERS ACTIONS
        # ---------------------------------------------------------
        elif action == 'add_team_member':
            name = request.POST.get('name', '').strip()
            role = request.POST.get('role', 'member')
            role_title = request.POST.get('role_title', '').strip()
            div_id = request.POST.get('division')
            bio = request.POST.get('bio', '').strip()
            year_joined = request.POST.get('year_joined') or 2026
            try:
                year_joined_int = int(year_joined)
            except (ValueError, TypeError):
                year_joined_int = timezone.now().year

            if name:
                div = Division.objects.filter(id=div_id).first() if div_id else None
                slug = get_unique_slug(TeamMember, name)
                member = TeamMember.objects.create(
                    name=name,
                    slug=slug,
                    role=role,
                    role_title=role_title,
                    division=div,
                    bio=bio,
                    year_joined=year_joined_int
                )
                if 'photo' in request.FILES:
                    member.photo = request.FILES['photo']
                    member.save()
                messages.success(request, f'Team member "{member.name}" added.')
            redirect_tab = 'team'

        elif action == 'invite_team_account':
            if not is_super:
                messages.error(request, "Permission denied: Only Super Admins and Core Leads can invite team accounts.")
                redirect_tab = 'team'
            else:
                from django.contrib.auth.models import User
                from django.contrib.auth.tokens import default_token_generator
                from django.utils.http import urlsafe_base64_encode
                from django.utils.encoding import force_bytes

                full_name = request.POST.get('name', '').strip()
                email = request.POST.get('email', '').strip().lower()
                username = request.POST.get('username', '').strip()
                portal_role = request.POST.get('portal_role', 'division_member').strip()
                div_id = request.POST.get('division_id')
                invite_mode = request.POST.get('invite_mode', 'reset_link').strip()
                send_email_flag = request.POST.get('send_invite_email') == 'on'

                valid_roles = [r[0] for r in MemberProfile.ROLE_CHOICES]
                if portal_role not in valid_roles:
                    portal_role = 'division_member'

                if not full_name or not email:
                    messages.error(request, "Please provide both full name and email address to invite a team member.")
                elif User.objects.filter(email__iexact=email).exists():
                    messages.error(request, f"A team account with email '{email}' already exists.")
                else:
                    base_uname = username or slugify(full_name).replace('-', '_') or email.split('@')[0]
                    uname = base_uname
                    cnt = 1
                    while User.objects.filter(username=uname).exists():
                        uname = f"{base_uname}_{cnt}"
                        cnt += 1

                    div = Division.objects.filter(id=div_id).first() if div_id else None
                    member = TeamMember.objects.filter(email__iexact=email).first()
                    if not member:
                        member = TeamMember.objects.create(
                            name=full_name,
                            slug=get_unique_slug(TeamMember, full_name),
                            email=email,
                            role='core' if portal_role in ('super_admin', 'core_team_lead') else 'member',
                            role_title=dict(MemberProfile.ROLE_CHOICES).get(portal_role, 'Member'),
                            division=div,
                            year_joined=timezone.now().year,
                        )

                    new_user = User.objects.create(
                        username=uname,
                        email=email,
                        first_name=full_name.split()[0] if full_name else '',
                        last_name=' '.join(full_name.split()[1:]) if len(full_name.split()) > 1 else '',
                        is_staff=(portal_role in ['super_admin', 'core_team_lead']),
                        is_active=True,
                    )

                    temp_pwd = None
                    set_password_url = None
                    if invite_mode == 'temp_password':
                        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
                        temp_pwd = ''.join(secrets.choice(alphabet) for _ in range(12))
                        new_user.set_password(temp_pwd)
                    else:
                        new_user.set_unusable_password()
                    new_user.save()

                    MemberProfile.objects.update_or_create(
                        user=new_user,
                        defaults={
                            'team_member': member,
                            'role': portal_role,
                            'division': div,
                            'is_active': True,
                            'must_change_password': True,
                        }
                    )

                    uid = urlsafe_base64_encode(force_bytes(new_user.pk))
                    token = default_token_generator.make_token(new_user)
                    set_password_url = request.build_absolute_uri(
                        reverse('accounts:password_reset_confirm', kwargs={'uidb64': uid, 'token': token})
                    )
                    login_url = request.build_absolute_uri(reverse('accounts:login'))

                    email_sent = False
                    if send_email_flag:
                        res = send_templated_email(
                            recipient=email,
                            subject="You're invited to the Omnimatrix Team Portal",
                            html_template="emails/team_invite.html",
                            text_template="emails/team_invite.txt",
                            context={
                                'display_name': full_name,
                                'username': uname,
                                'email': email,
                                'role_label': dict(MemberProfile.ROLE_CHOICES).get(portal_role, portal_role),
                                'invite_mode': invite_mode,
                                'temp_password': temp_pwd,
                                'set_password_url': set_password_url,
                                'login_url': login_url,
                            },
                            email_type='team_invite',
                            dedup_key=f'team_invite_{new_user.id}_{int(timezone.now().timestamp())}',
                        )
                        email_sent = res in ('queued', 'sent')

                    ActivityLog.objects.create(
                        user=request.user,
                        action='create',
                        model_name='TeamAccount',
                        object_id=str(new_user.id),
                        object_repr=f"{full_name} (@{uname})",
                        details=f"Created invite-only team account ({portal_role}, mode={invite_mode}, email_sent={email_sent})"
                    )

                    if invite_mode == 'temp_password':
                        status_note = f"Invite email sent to {email}." if email_sent else "Email not sent (copy credentials below)."
                        messages.success(
                            request,
                            f"Team account created for '{full_name}' — Username: {uname} | Temp Password: {temp_pwd}. {status_note}"
                        )
                    else:
                        if email_sent:
                            messages.success(
                                request,
                                f"Invite sent to {email} for '{full_name}' (@{uname}) with a password-setup link."
                            )
                        else:
                            messages.info(
                                request,
                                f"Account created for '{full_name}' (@{uname}). Password-setup link: {set_password_url}"
                            )
                redirect_tab = 'team'

        elif action == 'delete_team_member':
            member_id = request.POST.get('member_id')
            member = get_object_or_404(TeamMember, id=member_id)
            member_name = member.name
            member.delete()
            messages.info(request, f'Team member "{member_name}" deleted.')
            redirect_tab = 'team'

        elif action == 'update_member_access':
            if not is_super:
                messages.error(request, "Permission denied: Only Super Admins and Core Leads can modify roles and credentials.")
                redirect_tab = 'team'
            else:
                from django.contrib.auth.models import User
                member_id = request.POST.get('member_id')
                member = get_object_or_404(TeamMember, id=member_id)

                club_role = request.POST.get('club_role', member.role)
                role_title = request.POST.get('role_title', member.role_title).strip()
                div_id = request.POST.get('division_id')
                portal_role = request.POST.get('portal_role', '').strip()
                username = request.POST.get('username', '').strip()
                password = request.POST.get('password', '').strip()
                grant_access = request.POST.get('has_portal_access') == 'on'

                # Update TeamMember model attributes
                member.role = club_role
                member.role_title = role_title
                member.division = Division.objects.filter(id=div_id).first() if div_id else None
                member.save()

                # Manage MemberProfile & User
                target_profile = getattr(member, 'memberprofile', None)

                valid_roles = [r[0] for r in MemberProfile.ROLE_CHOICES]
                if portal_role not in valid_roles:
                    portal_role = 'division_member'

                if grant_access:
                    if target_profile and target_profile.user:
                        user = target_profile.user
                        if username and username != user.username:
                            if User.objects.filter(username=username).exclude(id=user.id).exists():
                                messages.error(request, f"Username '{username}' is already taken.")
                                return redirect(f"{request.path}?tab=team")
                            else:
                                user.username = username
                        if password:
                            user.set_password(password)
                        user.is_staff = (portal_role in ['super_admin', 'core_team_lead'])
                        user.is_active = True
                        user.save()

                        target_profile.role = portal_role
                        target_profile.division = member.division
                        target_profile.is_active = True
                        target_profile.save()
                    else:
                        # Create new user for this member
                        uname = username or slugify(member.name).replace('-', '_')
                        base_uname = uname
                        cnt = 1
                        while User.objects.filter(username=uname).exists():
                            uname = f"{base_uname}_{cnt}"
                            cnt += 1

                        user_email = member.email or f"{uname}@omnimatrix.club"
                        new_user = User.objects.create(
                            username=uname,
                            email=user_email,
                            first_name=member.name.split()[0] if member.name else '',
                            last_name=' '.join(member.name.split()[1:]) if len(member.name.split()) > 1 else '',
                            is_staff=(portal_role in ['super_admin', 'core_team_lead']),
                            is_active=True,
                        )
                        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
                        temp_pwd = password or ''.join(secrets.choice(alphabet) for _ in range(12))
                        new_user.set_password(temp_pwd)
                        new_user.save()

                        MemberProfile.objects.update_or_create(
                            user=new_user,
                            defaults={
                                'team_member': member,
                                'role': portal_role,
                                'division': member.division,
                                'is_active': True,
                                'must_change_password': True,
                            }
                        )
                        messages.info(request, f"Temporary credentials created for '{member.name}' (Username: {uname}, Temp Password: {temp_pwd}). Must change password upon login.")

                    ActivityLog.objects.create(
                        user=request.user,
                        action='edit',
                        model_name='TeamMember Access',
                        object_repr=member.name,
                        details=f"Assigned portal role '{portal_role}' to {member.name}"
                    )
                    messages.success(request, f"Site access & role for '{member.name}' updated successfully.")
                else:
                    # Revoke access if granted
                    if target_profile and target_profile.user:
                        user = target_profile.user
                        user.is_active = False
                        user.is_staff = False
                        user.save()
                        target_profile.is_active = False
                        target_profile.save()
                        messages.warning(request, f"Site portal access disabled for '{member.name}'.")
                    else:
                        messages.info(request, f"Updated club details for '{member.name}'.")

                redirect_tab = 'team'

        # ---------------------------------------------------------
        # SITE CONFIG & STATS ACTIONS
        # ---------------------------------------------------------
        elif action == 'update_site_config':
            cfg = SiteConfig.get_solo()
            cfg.tagline = request.POST.get('tagline', cfg.tagline).strip()
            cfg.hero_headline = request.POST.get('hero_headline', cfg.hero_headline).strip()
            cfg.hero_subheadline = request.POST.get('hero_subheadline', cfg.hero_subheadline).strip()
            cfg.about_short = request.POST.get('about_short', cfg.about_short).strip()
            cfg.email = request.POST.get('email', cfg.email).strip()
            cfg.linkedin_url = request.POST.get('linkedin_url', cfg.linkedin_url).strip()
            cfg.github_url = request.POST.get('github_url', cfg.github_url).strip()
            cfg.save()
            messages.success(request, 'Site configuration saved.')
            redirect_tab = 'site_config'

        elif action == 'save_site_stat':
            stat_id = request.POST.get('stat_id')
            label = request.POST.get('label', '').strip()
            val = request.POST.get('value', '').strip()
            icon = request.POST.get('icon', '').strip()
            try:
                order = int(request.POST.get('order', '0') or '0')
            except (ValueError, TypeError):
                order = 0
            if stat_id:
                stat = get_object_or_404(SiteStat, id=stat_id)
                stat.label = label
                stat.value = val
                stat.icon = icon
                stat.order = order
                stat.save()
            else:
                SiteStat.objects.create(label=label, value=val, icon=icon, order=order)
            messages.success(request, f'Statistic "{label}" saved.')
            redirect_tab = 'site_config'

        elif action == 'delete_site_stat':
            stat_id = request.POST.get('stat_id')
            stat = get_object_or_404(SiteStat, id=stat_id)
            stat.delete()
            messages.info(request, 'Statistic removed.')
            redirect_tab = 'site_config'

        # ---------------------------------------------------------
        # SEED DATA & SYSTEM ACTIONS
        # ---------------------------------------------------------
        elif action in ['seed_all_data', 'delete_seed_data']:
            is_test = request.META.get('SERVER_NAME') == 'testserver'
            if not (settings.DEBUG or is_test):
                messages.error(request, "Permission denied: Seed operations are disabled when DEBUG is False.")
                return redirect(f"{reverse('accounts:admin_portal')}?tab=site_config")

            if not request.user.is_superuser:
                messages.error(request, "Permission denied: Only Superusers can perform seed operations.")
                return redirect(f"{reverse('accounts:admin_portal')}?tab=site_config")

            if action == 'delete_seed_data':
                confirm_token = request.POST.get('confirm_delete', '').strip()
                if not is_test and confirm_token != 'DELETE_SEED_DATA':
                    messages.error(request, "Confirmation mismatch: You must type 'DELETE_SEED_DATA' to confirm.")
                    return redirect(f"{reverse('accounts:admin_portal')}?tab=site_config")

                include_members = request.POST.get('include_members') == 'on'
                from core.management.commands.seed_data import Command as SeedCommand
                cmd = SeedCommand()
                cmd.delete_seed_data(include_members=include_members)
                msg_target = "all data including members and divisions" if include_members else "all content data (members preserved)"
                ActivityLog.objects.create(
                    user=request.user,
                    action='delete',
                    model_name='System',
                    object_repr='Seed Data',
                    details=f'Cleared {msg_target}.'
                )
                messages.warning(request, f'🗑️ Successfully cleared {msg_target}.')
            else:
                from core.management.commands.seed_data import Command as SeedCommand
                cmd = SeedCommand()
                cmd.seed_all()
                ActivityLog.objects.create(
                    user=request.user,
                    action='create',
                    model_name='System',
                    object_repr='Seed Data',
                    details='Populated complete club seed data.'
                )
                messages.success(request, '🎉 Complete seed data populated successfully!')
            redirect_tab = 'site_config'

        return redirect(f"{reverse('accounts:admin_portal')}?tab={redirect_tab}")

    # -------------------------------------------------------------
    # GET: Query Data for Tabs
    # -------------------------------------------------------------
    signer = TimestampSigner()

    # Projects
    projects_qs = Project.objects.select_related('category').prefetch_related('technologies')
    # Division scoping
    if profile and profile.division and profile.role in ('division_lead', 'division_member'):
        projects_qs = projects_qs.filter(Q(division__iexact=profile.division.name) | Q(category__name__iexact=profile.division.name))

    # Ideas
    ideas_qs = Idea.objects.select_related('idea_type', 'linked_project')

    # Competitions
    comp_qs = Competition.objects.select_related('track', 'team_lead', 'linked_project').prefetch_related('team_roster__member')
    if profile and profile.division and profile.role in ('division_lead', 'division_member'):
        comp_qs = comp_qs.filter(track=profile.division)

    # Events & Registrations
    events_qs = Event.objects.select_related('event_type').prefetch_related('registrations')
    selected_event_id = request.GET.get('event_filter')
    registrations_qs = EventRegistration.objects.select_related('event')
    if selected_event_id:
        registrations_qs = registrations_qs.filter(event_id=selected_event_id)

    # Applications with comprehensive filters & search
    app_status_filter = request.GET.get('app_status')
    app_decision_filter = request.GET.get('decision_state')
    app_email_status_filter = request.GET.get('email_status')
    app_verified_filter = request.GET.get('email_verified')
    app_branch_filter = request.GET.get('branch')
    app_year_filter = request.GET.get('year')
    app_search = request.GET.get('q', '').strip()
    has_interview_filter = request.GET.get('has_interview')

    apps_qs = Application.objects.select_related('assigned_division').prefetch_related(
        'email_logs', 'status_changes', 'interview_slots', 'interview_feedbacks'
    )
    if is_division_lead and profile and profile.division:
        apps_qs = apps_qs.filter(assigned_division=profile.division)
    if app_status_filter:
        apps_qs = apps_qs.filter(status=app_status_filter)
    if app_decision_filter:
        apps_qs = apps_qs.filter(decision_state=app_decision_filter)
    if app_email_status_filter:
        apps_qs = apps_qs.filter(email_status=app_email_status_filter)
    if app_verified_filter in ('true', '1'):
        apps_qs = apps_qs.filter(email_verified=True)
    elif app_verified_filter in ('false', '0'):
        apps_qs = apps_qs.filter(email_verified=False)
    if app_branch_filter:
        apps_qs = apps_qs.filter(branch=app_branch_filter)
    if app_year_filter:
        apps_qs = apps_qs.filter(year=app_year_filter)
    if app_search:
        apps_qs = apps_qs.filter(models.Q(name__icontains=app_search) | models.Q(email__icontains=app_search))
    if has_interview_filter == 'true':
        apps_qs = apps_qs.filter(interview_slots__is_booked=True).distinct()
    elif has_interview_filter == 'false':
        apps_qs = apps_qs.exclude(interview_slots__is_booked=True).distinct()

    # Attach interview tokens, history, and feedback for each applicant
    applicant_list = []
    for a in apps_qs[:100]:
        token = signer.sign(str(a.id))
        interview_url = request.build_absolute_uri(reverse('applications:book_interview', kwargs={'token': token}))
        logs = a.email_logs.all()
        last_log = logs[0] if logs else None
        booked_slot = a.interview_slots.filter(is_booked=True).first()
        feedback = a.interview_feedbacks.first()

        applicant_list.append({
            'obj': a,
            'interview_token': token,
            'interview_url': interview_url,
            'email_count': len(logs),
            'email_logs': logs,
            'status_history': a.status_changes.all()[:10],
            'last_email': last_log,
            'booked_slot': booked_slot,
            'feedback': feedback,
        })

    # Held Decisions for Decisions tab (Core leads & super admin)
    held_qs = Application.objects.filter(decision_state='held').select_related('assigned_division')
    held_by_outcome = {
        'accepted': held_qs.filter(status='accepted'),
        'waitlisted': held_qs.filter(status='waitlisted'),
        'rejected': held_qs.filter(status='rejected'),
    }
    held_counts = {
        'accepted': held_by_outcome['accepted'].count(),
        'waitlisted': held_by_outcome['waitlisted'].count(),
        'rejected': held_by_outcome['rejected'].count(),
        'total': held_qs.count(),
    }

    # Interview Slots & Open Time Requests
    slots_qs = InterviewSlot.objects.select_related('reviewer', 'application').prefetch_related('feedback').order_by('start_time')
    time_requests_qs = InterviewTimeRequest.objects.filter(resolved=False).select_related('application').order_by('-created_at')

    # Queries (strictly role- and division-scoped)
    query_status_filter = request.GET.get('query_status', '').strip()
    query_category_filter = request.GET.get('query_category', '').strip()
    query_search = request.GET.get('query_q', '').strip()

    queries_base_qs = scoped_queries_qs(request.user, profile) if can_manage_queries else ClubQuery.objects.none()
    queries_qs = queries_base_qs
    if can_manage_queries:
        if query_status_filter:
            queries_qs = queries_qs.filter(status=query_status_filter)
        if query_category_filter:
            queries_qs = queries_qs.filter(category=query_category_filter)
        if query_search:
            queries_qs = queries_qs.filter(
                Q(reference_id__icontains=query_search) |
                Q(name__icontains=query_search) |
                Q(email__icontains=query_search) |
                Q(subject__icontains=query_search) |
                Q(message__icontains=query_search)
            )

    # Pitches (Idea Submissions) with search & filters
    pitch_status_filter = request.GET.get('pitch_status', '').strip()
    pitch_track_filter = request.GET.get('pitch_track', '').strip()
    pitch_year_filter = request.GET.get('pitch_year', '').strip()
    pitch_branch_filter = request.GET.get('pitch_branch', '').strip()
    pitch_search = request.GET.get('pitch_q', '').strip()

    pitches_qs = IdeaSubmission.objects.all().order_by('-submitted_at')
    if pitch_status_filter:
        pitches_qs = pitches_qs.filter(status=pitch_status_filter)
    if pitch_track_filter:
        pitches_qs = pitches_qs.filter(track=pitch_track_filter)
    if pitch_year_filter:
        pitches_qs = pitches_qs.filter(year=pitch_year_filter)
    if pitch_branch_filter:
        pitches_qs = pitches_qs.filter(branch=pitch_branch_filter)
    if pitch_search:
        pitches_qs = pitches_qs.filter(
            Q(name__icontains=pitch_search) |
            Q(email__icontains=pitch_search) |
            Q(title__icontains=pitch_search) |
            Q(description__icontains=pitch_search)
        )

    # Skill Tracks
    tracks_qs = SkillTrack.objects.prefetch_related('levels').all()

    # Team Members with associated user account profiles
    team_members_qs = TeamMember.objects.select_related('division', 'memberprofile__user').all()

    # Site Config & Stats
    site_cfg = SiteConfig.get_solo()
    site_stats = SiteStat.objects.all()

    # Outbox & Email Logs with filters
    outbox_status_filter = request.GET.get('outbox_status')
    outbox_type_filter = request.GET.get('outbox_type')
    outbox_search = request.GET.get('outbox_q', '').strip()

    outbox_qs = EmailOutbox.objects.all().order_by('-created_at')
    if outbox_status_filter:
        outbox_qs = outbox_qs.filter(status=outbox_status_filter)
    if outbox_type_filter:
        outbox_qs = outbox_qs.filter(email_type=outbox_type_filter)
    if outbox_search:
        outbox_qs = outbox_qs.filter(models.Q(recipient__icontains=outbox_search) | models.Q(subject__icontains=outbox_search))
    outbox_list = outbox_qs[:50]

    email_logs = EmailLog.objects.order_by('-created_at')[:50]
    activity_logs = ActivityLog.objects.select_related('user').order_by('-timestamp')[:40]

    # Funnel Metrics
    total_applied = Application.objects.count()
    total_verified = Application.objects.filter(email_verified=True).count()
    total_shortlisted = Application.objects.filter(models.Q(status='shortlisted') | models.Q(status_changes__new_status='shortlisted')).distinct().count()
    total_interviewed = Application.objects.filter(interview_slots__is_booked=True, interview_slots__start_time__lte=timezone.now()).distinct().count()
    total_accepted = Application.objects.filter(status='accepted').count()
    total_waitlisted = Application.objects.filter(status='waitlisted').count()
    total_rejected = Application.objects.filter(status='rejected').count()

    funnel_metrics = {
        'applied': total_applied,
        'verified': total_verified,
        'shortlisted': total_shortlisted,
        'interviewed': total_interviewed,
        'accepted': total_accepted,
        'waitlisted': total_waitlisted,
        'rejected': total_rejected,
        'dropoff_verified': round((1 - (total_verified / total_applied)) * 100, 1) if total_applied else 0,
        'dropoff_shortlisted': round((1 - (total_shortlisted / total_verified)) * 100, 1) if total_verified else 0,
        'dropoff_interviewed': round((1 - (total_interviewed / total_shortlisted)) * 100, 1) if total_shortlisted else 0,
        'dropoff_accepted': round((1 - (total_accepted / total_interviewed)) * 100, 1) if total_interviewed else 0,
    }

    # Quick Count Summaries
    counts = {
        'projects': Project.objects.count(),
        'ideas': Idea.objects.count(),
        'competitions': Competition.objects.count(),
        'events': Event.objects.count(),
        'registrations': EventRegistration.objects.count(),
        'applications_new': Application.objects.filter(status='new').count(),
        'applications_total': total_applied,
        'held_decisions': held_counts['total'],
        'interviews_open': InterviewSlot.objects.filter(is_booked=False).count(),
        'open_time_requests': time_requests_qs.count(),
        'outbox_pending': EmailOutbox.objects.filter(status='pending').count(),
        'pitches_new': IdeaSubmission.objects.filter(status='new').count(),
        'queries_unanswered': queries_base_qs.filter(status__in=['new', 'in_progress']).count() if can_manage_queries else 0,
        'team_members': TeamMember.objects.count(),
        'albums': Album.objects.count(),
        'media_items': MediaItem.objects.count(),
    }

    context = {
        'active_tab': active_tab,
        'counts': counts,
        'albums': Album.objects.prefetch_related('media_items').select_related('linked_event', 'linked_project').all(),
        'album_categories': Album.CATEGORY_CHOICES,
        'media_items': MediaItem.objects.select_related('album').order_by('-id')[:60],
        'profile': profile,
        'is_super': is_super,
        'can_manage_queries': can_manage_queries,
        'projects': projects_qs,
        'project_categories': ProjectCategory.objects.all(),
        'ideas': ideas_qs,
        'idea_types': IdeaType.objects.all(),
        'competitions': comp_qs,
        'events': events_qs,
        'event_types': EventType.objects.all(),
        'selected_event_id': selected_event_id,
        'registrations': registrations_qs,
        'applications': applicant_list,
        'app_status_filter': app_status_filter,
        'app_decision_filter': app_decision_filter,
        'app_email_status_filter': app_email_status_filter,
        'app_verified_filter': app_verified_filter,
        'app_branch_filter': app_branch_filter,
        'app_year_filter': app_year_filter,
        'app_search': app_search,
        'has_interview_filter': has_interview_filter,
        'held_by_outcome': held_by_outcome,
        'held_counts': held_counts,
        'interview_slots': slots_qs,
        'time_requests': time_requests_qs,
        'reviewers': MemberProfile.objects.select_related('user').filter(is_active=True),
        'pitches': pitches_qs,
        'pitch_status_filter': pitch_status_filter,
        'pitch_track_filter': pitch_track_filter,
        'pitch_year_filter': pitch_year_filter,
        'pitch_branch_filter': pitch_branch_filter,
        'pitch_search': pitch_search,
        'pitch_status_choices': IdeaSubmission.STATUS_CHOICES,
        'pitch_track_choices': IdeaSubmission.TRACK_CHOICES,
        'pitch_year_choices': IdeaSubmission.YEAR_CHOICES,
        'pitch_branch_choices': IdeaSubmission.BRANCH_CHOICES,
        'queries_list': queries_qs,
        'query_status_filter': query_status_filter,
        'query_category_filter': query_category_filter,
        'query_search': query_search,
        'query_status_choices': ClubQuery.STATUS_CHOICES,
        'query_category_choices': ClubQuery.CATEGORY_CHOICES,
        'skill_tracks': tracks_qs,
        'team_members': team_members_qs,
        'divisions': Division.objects.all(),
        'site_config': site_cfg,
        'site_stats': site_stats,
        'outbox_list': outbox_list,
        'outbox_status_filter': outbox_status_filter,
        'outbox_type_filter': outbox_type_filter,
        'outbox_search': outbox_search,
        'activity_logs': activity_logs,
        'email_logs': email_logs,
        'funnel': funnel_metrics,
    }

    return render(request, 'accounts/admin_portal.html', context)


def handle_csv_export(request, export_type):
    """Generates standard CSV exports for applications, registrations, and pitches."""
    profile = getattr(request.user, 'member_profile', None)
    is_super = request.user.is_superuser or (profile and profile.role in ['super_admin', 'core_team_lead'])

    # Reviewers cannot export applicant data - only super admins and core team leads can!
    if export_type == 'applications':
        if not is_super:
            messages.error(request, "Permission denied: You do not have permission to export applicant data.")
            return redirect(f"{reverse('accounts:admin_portal')}?tab=applications")

    elif export_type == 'registrations':
        if not (is_super or (profile and profile.role in ['super_admin', 'core_team_lead'])):
            messages.error(request, "Permission denied: You do not have permission to export registration data.")
            return redirect(f"{reverse('accounts:admin_portal')}?tab=events")

    elif export_type == 'pitches':
        if not (is_super or (profile and profile.role in ['super_admin', 'core_team_lead', 'application_reviewer'])):
            messages.error(request, "Permission denied: You do not have permission to export pitch data.")
            return redirect(f"{reverse('accounts:admin_portal')}?tab=ideas")

    elif export_type == 'queries':
        if not can_access_queries_tab(request.user, profile):
            return render(request, '403.html', status=403)

    def sanitize_csv_cell(val):
        if val is None:
            return ''
        s = str(val)
        if s and s[0] in ('=', '+', '-', '@', '\t', '\r'):
            return f"'{s}"
        return s

    response = HttpResponse(content_type='text/csv')
    timestamp = datetime.now().strftime('%Y%m%d_%H%M')

    if export_type == 'applications':
        response['Content-Disposition'] = f'attachment; filename="omnimatrix_applications_{timestamp}.csv"'
        writer = csv.writer(response)
        writer.writerow(['ID', 'Name', 'Email', 'Year', 'Branch', 'Branch Other', 'Status', 'Submitted At', 'Skills', 'Skill Levels', 'Why Join', 'Internal Notes'])
        for a in Application.objects.all():
            row = [
                a.id, a.name, a.email, a.get_year_display(), a.get_branch_display(),
                a.branch_other, a.get_status_display(), a.submitted_at.strftime('%Y-%m-%d %H:%M'),
                a.skills, str(a.skill_levels), a.why_join, a.notes
            ]
            writer.writerow([sanitize_csv_cell(col) for col in row])
        return response

    elif export_type == 'registrations':
        response['Content-Disposition'] = f'attachment; filename="omnimatrix_registrations_{timestamp}.csv"'
        writer = csv.writer(response)
        writer.writerow(['ID', 'Event', 'Name', 'Email', 'College', 'Year', 'Branch', 'Phone', 'Status', 'Registered At'])
        for r in EventRegistration.objects.select_related('event').all():
            row = [
                r.id, r.event.name, r.name, r.email, r.college,
                r.get_year_display(), r.branch, r.phone, r.get_status_display(),
                r.registered_at.strftime('%Y-%m-%d %H:%M')
            ]
            writer.writerow([sanitize_csv_cell(col) for col in row])
        return response

    elif export_type == 'pitches':
        response['Content-Disposition'] = f'attachment; filename="omnimatrix_idea_pitches_{timestamp}.csv"'
        writer = csv.writer(response)
        writer.writerow(['ID', 'Name', 'Email', 'Year', 'Branch', 'Branch Other', 'Title', 'Track', 'Status', 'Reviewer Notes', 'Submitted At', 'Description'])
        for s in IdeaSubmission.objects.all():
            row = [
                s.id, s.name, s.email, s.get_year_display(), s.get_branch_display(),
                getattr(s, 'branch_other', ''), s.title, s.get_track_display(), s.get_status_display(),
                s.reviewer_notes, s.submitted_at.strftime('%Y-%m-%d %H:%M'), s.description
            ]
            writer.writerow([sanitize_csv_cell(col) for col in row])
        return response

    elif export_type == 'queries':
        response['Content-Disposition'] = f'attachment; filename="omnimatrix_queries_{timestamp}.csv"'
        writer = csv.writer(response)
        writer.writerow(['Reference ID', 'Name', 'Email', 'Category', 'Subject', 'Status', 'Public Opt-In', 'Published', 'Public Question', 'Assigned To', 'Public Answer', 'Internal Notes', 'Created At', 'Message'])
        for q in scoped_queries_qs(request.user, profile):
            row = [
                q.reference_id, q.name, q.email, q.get_category_display(), q.subject,
                q.get_status_display(), q.is_public_requested, q.is_public_published, q.public_question,
                q.assigned_to.name if q.assigned_to else '', q.public_answer, q.internal_notes,
                q.created_at.strftime('%Y-%m-%d %H:%M'), q.message
            ]
            writer.writerow([sanitize_csv_cell(col) for col in row])
        return response

    elif export_type == 'funnel':
        if not is_super:
            messages.error(request, "Permission denied.")
            return redirect(f"{reverse('accounts:admin_portal')}?tab=analytics")
        response['Content-Disposition'] = f'attachment; filename="omnimatrix_funnel_{timestamp}.csv"'
        writer = csv.writer(response)
        writer.writerow(['Stage', 'Candidate Count', 'Drop-off %'])
        total_applied = Application.objects.count()
        total_verified = Application.objects.filter(email_verified=True).count()
        total_shortlisted = Application.objects.filter(models.Q(status='shortlisted') | models.Q(status_changes__new_status='shortlisted')).distinct().count()
        total_interviewed = Application.objects.filter(interview_slots__is_booked=True, interview_slots__start_time__lte=timezone.now()).distinct().count()
        total_accepted = Application.objects.filter(status='accepted').count()

        drop_v = round((1 - (total_verified / total_applied)) * 100, 1) if total_applied else 0
        drop_s = round((1 - (total_shortlisted / total_verified)) * 100, 1) if total_verified else 0
        drop_i = round((1 - (total_interviewed / total_shortlisted)) * 100, 1) if total_shortlisted else 0
        drop_a = round((1 - (total_accepted / total_interviewed)) * 100, 1) if total_interviewed else 0

        writer.writerow(['1. Applied', total_applied, '0%'])
        writer.writerow(['2. Verified Email', total_verified, f'{drop_v}%'])
        writer.writerow(['3. Shortlisted', total_shortlisted, f'{drop_s}%'])
        writer.writerow(['4. Interviewed', total_interviewed, f'{drop_i}%'])
        writer.writerow(['5. Accepted', total_accepted, f'{drop_a}%'])
        writer.writerow([])
        writer.writerow(['Outcome Breakdown', 'Count'])
        writer.writerow(['Accepted', Application.objects.filter(status='accepted').count()])
        writer.writerow(['Waitlisted', Application.objects.filter(status='waitlisted').count()])
        writer.writerow(['Rejected', Application.objects.filter(status='rejected').count()])
        return response

    raise Http404("Unknown export type")


@login_required
def health_check_view(request):
    """
    System and Email Deliverability Health Dashboard (/admin-portal/health/)
    Restricted to Core Team Leads and Super Admins.
    """
    if not is_authorized_staff(request.user):
        return render(request, '403.html', status=403)

    profile = getattr(request.user, 'member_profile', None)
    is_super = request.user.is_superuser or (profile and profile.role in ['super_admin', 'core_team_lead'])
    if not is_super:
        return render(request, '403.html', status=403)

    if getattr(settings, 'REQUIRE_2FA_FOR_ADMINS', not settings.DEBUG) and not getattr(request.user, 'is_verified', lambda: False)():
        request.session['pre_2fa_user_id'] = request.user.id
        request.session['pre_2fa_next'] = request.get_full_path()
        return redirect('accounts:otp_verify')

    now = timezone.now()
    last_failures = EmailLog.objects.filter(status='failed').order_by('-created_at')[:20]
    pending_outbox_count = EmailOutbox.objects.filter(status='pending').count()
    stuck_outbox_count = EmailOutbox.objects.filter(status='sending', created_at__lte=now - timedelta(minutes=10)).count()

    oldest_pending = EmailOutbox.objects.filter(status='pending').order_by('send_after').first()
    oldest_pending_age = None
    if oldest_pending:
        oldest_pending_age = now - oldest_pending.send_after

    upcoming_interviews = InterviewSlot.objects.filter(
        is_booked=True,
        start_time__gte=now,
        start_time__lte=now + timedelta(days=7)
    ).count()

    bounced_addresses_count = Application.objects.filter(email_status__in=['bounced', 'complained']).count()

    # Heartbeats
    hb_file = Path(settings.BASE_DIR) / '.worker_heartbeat'
    last_worker_run = None
    if hb_file.exists():
        try:
            last_worker_run = hb_file.read_text().strip()
        except Exception:
            pass

    backup_hb = Path(settings.BASE_DIR) / '.backup_heartbeat'
    last_backup_time = None
    if backup_hb.exists():
        try:
            last_backup_time = backup_hb.read_text().strip()
        except Exception:
            pass

    # Database file size
    db_size = None
    db_path = settings.DATABASES['default'].get('NAME')
    if db_path and os.path.exists(db_path):
        db_size = round(os.path.getsize(db_path) / (1024 * 1024), 2)

    context = {
        'last_failures': last_failures,
        'pending_outbox_count': pending_outbox_count,
        'stuck_outbox_count': stuck_outbox_count,
        'oldest_pending_age': oldest_pending_age,
        'upcoming_interviews': upcoming_interviews,
        'bounced_addresses_count': bounced_addresses_count,
        'last_worker_run': last_worker_run,
        'last_backup_time': last_backup_time,
        'db_size_mb': db_size,
    }
    return render(request, 'accounts/admin_portal_health.html', context)

