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
from django.db.models import Q, Count
from core.utils import get_unique_slug

from projects.models import Project, ProjectCategory
from ideas.models import Idea, IdeaType, IdeaUpdate, IdeaSubmission
from events.models import Event, EventType, Competition, CompetitionTeamMember, EventRegistration
from community.models import Division, TeamMember, SkillTrack, SkillLevel
from applications.models import Application, InterviewSlot
from core.models import SiteConfig, SiteStat
from accounts.models import MemberProfile, ActivityLog, EmailLog
from core.services import send_templated_email
from applications.emails import (
    send_application_status_email,
    send_interview_invite,
    send_interview_cancellation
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
        'division_member',
        'content_contributor',
        'application_reviewer'
    ]:
        return True
    return False





@login_required
def portal_view(request):
    """
    Comprehensive in-website Admin Control Center.
    Enables full model management without needing Django's default /admin/ interface.
    """
    if not is_authorized_staff(request.user):
        messages.error(request, "Access restricted. You do not have club management clearances.")
        return redirect('accounts:dashboard')

    profile = getattr(request.user, 'member_profile', None)
    is_super = request.user.is_superuser or (profile and profile.role in ['super_admin', 'core_team_lead'])

    # Handle CSV Exports
    export_type = request.GET.get('export')
    if export_type:
        return handle_csv_export(request, export_type)

    active_tab = request.POST.get('active_tab') or request.GET.get('tab') or 'overview'

    ROLE_PERMISSIONS = {
        'super_admin': 'ALL',
        'core_team_lead': 'ALL',
        'application_reviewer': {
            'update_application_status', 'update_application_notes',
            'add_interview_slot', 'unbook_interview_slot', 'delete_interview_slot',
            'convert_pitch', 'update_pitch_status',
            'resend_interview_invite', 'bulk_accept_applications', 'bulk_reject_applications',
            'retry_failed_email'
        },
        'division_member': {
            'add_project', 'edit_project', 'delete_project', 'toggle_project_featured',
            'add_idea', 'update_idea_stage', 'add_idea_update', 'delete_idea',
            'add_competition', 'edit_competition', 'add_competition_member', 'remove_competition_member', 'delete_competition'
        },
        'content_contributor': {
            'add_project', 'edit_project',
            'add_idea', 'update_idea_stage', 'add_idea_update',
            'add_skill_track', 'edit_skill_level'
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

            # Division member scoping checks on project actions
            if user_role == 'division_member' and profile and profile.division:
                if action in ['edit_project', 'delete_project', 'toggle_project_featured']:
                    proj_id = request.POST.get('project_id')
                    if proj_id:
                        p = Project.objects.filter(id=proj_id).first()
                        if p:
                            div_name = profile.division.name.lower()
                            cat_name = p.category.name.lower() if p.category else ''
                            p_div = p.division.lower() if p.division else ''
                            if cat_name != div_name and p_div != div_name:
                                messages.error(request, "Permission denied: You can only modify projects belonging to your division.")
                                return redirect(f"{reverse('accounts:admin_portal')}?tab=projects")

                if action in ['edit_competition', 'delete_competition', 'add_competition_member', 'remove_competition_member']:
                    comp_id = request.POST.get('competition_id')
                    if comp_id:
                        c_obj = Competition.objects.filter(id=comp_id).first()
                        if c_obj and c_obj.track != profile.division:
                            messages.error(request, "Permission denied: You can only modify competitions belonging to your division.")
                            return redirect(f"{reverse('accounts:admin_portal')}?tab=competitions")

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

            app = get_object_or_404(Application, id=app_id)
            old_status = app.status

            if new_status in dict(Application.STATUS_CHOICES):
                app.status = new_status
                if assigned_division_id:
                    app.assigned_division_id = assigned_division_id if assigned_division_id != 'none' else None
                app.save()

                result = send_application_status_email(app, old_status=old_status, send_email=send_email)
                if result == 'sent':
                    messages.success(request, f'Application for {app.name} updated to {app.get_status_display()} and email sent to {app.email}.')
                elif result == 'skipped_no_email':
                    messages.warning(request, f'Application for {app.name} updated to {app.get_status_display()} (Warning: No email on file, no email sent).')
                elif result == 'suppressed':
                    messages.info(request, f'Application for {app.name} updated to {app.get_status_display()} (email suppressed by reviewer).')
                elif result == 'skipped_duplicate':
                    messages.info(request, f'Application for {app.name} updated to {app.get_status_display()} (duplicate email skipped).')
                else:
                    messages.success(request, f'Application for {app.name} updated to {app.get_status_display()}.')
            redirect_tab = 'applications'

        elif action == 'resend_interview_invite':
            app_id = request.POST.get('application_id')
            app = get_object_or_404(Application, id=app_id)
            if app.status != 'shortlisted':
                messages.error(request, f'Cannot resend invite: {app.name} is not shortlisted.')
            else:
                res = send_interview_invite(app, resend=True)
                if res == 'sent':
                    messages.success(request, f'Interview booking link successfully resent to {app.name} ({app.email}).')
                elif res == 'skipped_no_email':
                    messages.warning(request, f'Cannot send invite: No email on file for {app.name}.')
                else:
                    messages.info(request, f'Interview link recently dispatched for {app.name}.')
            redirect_tab = 'applications'

        elif action == 'bulk_accept_applications':
            app_ids = request.POST.getlist('selected_applications')
            send_email = request.POST.get('send_email', 'true').strip().lower() in ('true', '1', 'on', 'yes')
            sent, skipped, total = 0, 0, 0
            for aid in app_ids:
                app_obj = Application.objects.filter(id=aid).first()
                if app_obj:
                    total += 1
                    old_st = app_obj.status
                    app_obj.status = 'accepted'
                    app_obj.save()
                    res = send_application_status_email(app_obj, old_status=old_st, send_email=send_email)
                    if res == 'sent':
                        sent += 1
                    elif res == 'skipped_no_email':
                        skipped += 1
            messages.success(request, f'Bulk accepted {total} applications. Emails sent: {sent}, Skipped (no email): {skipped}.')
            redirect_tab = 'applications'

        elif action == 'bulk_reject_applications':
            app_ids = request.POST.getlist('selected_applications')
            send_email = request.POST.get('send_email', 'true').strip().lower() in ('true', '1', 'on', 'yes')
            sent, skipped, total = 0, 0, 0
            for aid in app_ids:
                app_obj = Application.objects.filter(id=aid).first()
                if app_obj:
                    total += 1
                    old_st = app_obj.status
                    app_obj.status = 'rejected'
                    app_obj.save()
                    res = send_application_status_email(app_obj, old_status=old_st, send_email=send_email)
                    if res == 'sent':
                        sent += 1
                    elif res == 'skipped_no_email':
                        skipped += 1
            messages.success(request, f'Bulk rejected {total} applications. Emails sent: {sent}, Skipped (no email): {skipped}.')
            redirect_tab = 'applications'

        elif action == 'update_application_notes':
            app_id = request.POST.get('application_id')
            notes = request.POST.get('notes', '')
            app = get_object_or_404(Application, id=app_id)
            app.notes = notes
            app.save()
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
                    slot = InterviewSlot.objects.create(
                        reviewer=rev,
                        start_time=start_time,
                        end_time=end_time,
                        location_or_link=location,
                        is_booked=False
                    )
                    messages.success(request, f'Interview slot added for {slot.start_time.strftime("%b %d, %H:%M")}.')
                except ValueError:
                    messages.error(request, 'Invalid date/time format for interview slot.')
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

        elif action == 'retry_failed_email':
            log_id = request.POST.get('log_id')
            log = get_object_or_404(EmailLog, id=log_id)
            if log.application:
                res = send_application_status_email(log.application, send_email=True)
                if res == 'sent':
                    log.status = 'sent'
                    log.error_message = ''
                    log.save()
                    messages.success(request, f'Successfully retried and sent email to {log.recipient}.')
                else:
                    messages.error(request, f'Retry attempt failed for {log.recipient}. Check SMTP configuration.')
            else:
                from django.core.mail import send_mail
                try:
                    send_mail(
                        log.subject,
                        "Notification retry from Omnimatrix.",
                        getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@omnimatrix.club'),
                        [log.recipient],
                        fail_silently=False
                    )
                    log.status = 'sent'
                    log.error_message = ''
                    log.save()
                    messages.success(request, f'Successfully retried and sent email to {log.recipient}.')
                except Exception as e:
                    log.error_message = str(e)
                    log.save()
                    messages.error(request, f'Retry failed: {e}')
            redirect_tab = request.POST.get('active_tab') or 'overview'
            messages.info(request, 'Interview slot deleted.')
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
            sub = get_object_or_404(IdeaSubmission, id=sub_id)
            if new_status in dict(IdeaSubmission.STATUS_CHOICES):
                sub.status = new_status
                sub.save()
                messages.success(request, f'Pitch status changed to {sub.get_status_display()}.')
            redirect_tab = 'pitches'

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
            from django.conf import settings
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
    if profile and profile.division and profile.role == 'division_member':
        projects_qs = projects_qs.filter(Q(division__iexact=profile.division.name) | Q(category__name__iexact=profile.division.name))

    # Ideas
    ideas_qs = Idea.objects.select_related('idea_type', 'linked_project')

    # Competitions
    comp_qs = Competition.objects.select_related('track', 'team_lead', 'linked_project').prefetch_related('team_roster__member')
    if profile and profile.division and profile.role == 'division_member':
        comp_qs = comp_qs.filter(track=profile.division)

    # Events & Registrations
    events_qs = Event.objects.select_related('event_type').prefetch_related('registrations')
    selected_event_id = request.GET.get('event_filter')
    registrations_qs = EventRegistration.objects.select_related('event')
    if selected_event_id:
        registrations_qs = registrations_qs.filter(event_id=selected_event_id)

    # Applications
    app_status_filter = request.GET.get('app_status')
    apps_qs = Application.objects.select_related('assigned_division').prefetch_related('email_logs')
    if app_status_filter:
        apps_qs = apps_qs.filter(status=app_status_filter)

    # Attach signed interview links & email metrics for each applicant
    applicant_list = []
    for a in apps_qs[:50]:
        token = signer.sign(str(a.id))
        interview_url = request.build_absolute_uri(reverse('applications:book_interview', kwargs={'token': token}))
        logs = a.email_logs.all()
        last_log = logs[0] if logs else None
        applicant_list.append({
            'obj': a,
            'interview_token': token,
            'interview_url': interview_url,
            'email_count': len(logs),
            'last_email': last_log,
        })

    # Interview Slots
    slots_qs = InterviewSlot.objects.select_related('reviewer', 'application').order_by('start_time')

    # Pitches
    pitches_qs = IdeaSubmission.objects.all().order_by('-submitted_at')

    # Skill Tracks
    tracks_qs = SkillTrack.objects.prefetch_related('levels').all()

    # Team Members with associated user account profiles
    team_members_qs = TeamMember.objects.select_related('division', 'memberprofile__user').all()

    # Site Config & Stats
    site_cfg = SiteConfig.get_solo()
    site_stats = SiteStat.objects.all()

    # Audit & Email Logs
    activity_logs = ActivityLog.objects.select_related('user').order_by('-timestamp')[:30]
    email_logs = EmailLog.objects.order_by('-created_at')[:30]

    # Quick Count Summaries
    counts = {
        'projects': Project.objects.count(),
        'ideas': Idea.objects.count(),
        'competitions': Competition.objects.count(),
        'events': Event.objects.count(),
        'registrations': EventRegistration.objects.count(),
        'applications_new': Application.objects.filter(status='new').count(),
        'applications_total': Application.objects.count(),
        'interviews_open': InterviewSlot.objects.filter(is_booked=False).count(),
        'pitches_new': IdeaSubmission.objects.filter(status='new').count(),
        'team_members': TeamMember.objects.count(),
    }

    context = {
        'active_tab': active_tab,
        'counts': counts,
        'profile': profile,
        'is_super': is_super,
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
        'interview_slots': slots_qs,
        'reviewers': MemberProfile.objects.select_related('user').filter(is_active=True),
        'pitches': pitches_qs,
        'skill_tracks': tracks_qs,
        'team_members': team_members_qs,
        'divisions': Division.objects.all(),
        'site_config': site_cfg,
        'site_stats': site_stats,
        'activity_logs': activity_logs,
        'email_logs': email_logs,
    }

    return render(request, 'accounts/admin_portal.html', context)


def handle_csv_export(request, export_type):
    """Generates standard CSV exports for applications, registrations, and pitches."""
    profile = getattr(request.user, 'member_profile', None)
    is_super = request.user.is_superuser or (profile and profile.role in ['super_admin', 'core_team_lead'])

    if export_type == 'applications':
        if not (is_super or (profile and profile.role in ['super_admin', 'core_team_lead', 'application_reviewer'])):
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
        writer.writerow(['ID', 'Name', 'Email', 'Year', 'Branch', 'Status', 'Submitted At', 'Skills', 'Skill Levels', 'Why Join'])
        for a in Application.objects.all():
            row = [
                a.id, a.name, a.email, a.get_year_display(), a.get_branch_display(),
                a.get_status_display(), a.submitted_at.strftime('%Y-%m-%d %H:%M'),
                a.skills, str(a.skill_levels), a.why_join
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
        writer.writerow(['ID', 'Name', 'Email', 'Year', 'Branch', 'Title', 'Track', 'Status', 'Submitted At', 'Description'])
        for s in IdeaSubmission.objects.all():
            row = [
                s.id, s.name, s.email, s.get_year_display(), s.get_branch_display(),
                s.title, s.get_track_display(), s.get_status_display(),
                s.submitted_at.strftime('%Y-%m-%d %H:%M'), s.description
            ]
            writer.writerow([sanitize_csv_cell(col) for col in row])
        return response

    raise Http404("Unknown export type")
