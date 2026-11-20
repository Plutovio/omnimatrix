from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.utils.text import slugify
from .models import Idea, IdeaType, IdeaSubmission
from .forms import IdeaSubmissionForm
from core.services import send_templated_email
from accounts.models import ActivityLog


def idea_list(request):
    ideas = Idea.objects.filter(is_active=True).select_related('idea_type', 'linked_project')
    types = IdeaType.objects.all()
    idea_type = request.GET.get('type', '')
    stage = request.GET.get('stage', '')

    if idea_type:
        ideas = ideas.filter(idea_type__slug=idea_type)
    if stage:
        ideas = ideas.filter(stage=stage)

    context = {
        'ideas': ideas,
        'types': types,
        'selected_type': idea_type,
        'selected_stage': stage,
        'stage_choices': Idea.STAGE_CHOICES,
    }
    return render(request, 'ideas/list.html', context)


def idea_detail(request, slug):
    idea = get_object_or_404(Idea, slug=slug, is_active=True)
    updates = idea.updates.all()
    return render(request, 'ideas/detail.html', {'idea': idea, 'updates': updates})


def submit_idea(request):
    """Public idea submission portal with honeypot and confirmation email."""
    if request.method == 'POST':
        # Honeypot check
        if request.POST.get('website'):
            return redirect('ideas:submission_success')

        form = IdeaSubmissionForm(request.POST)
        if form.is_valid():
            submission = form.save()

            # Send confirmation email
            send_templated_email(
                recipient=submission.email,
                subject=f"Idea Received: {submission.title} - Omnimatrix",
                html_template="emails/idea_submission_confirmation.html",
                context={'submission': submission},
                email_type='idea_submitted',
                dedup_key=f'idea_submitted_{submission.id}',
            )

            return redirect('ideas:submission_success')
        else:
            messages.error(request, 'Please complete all required fields with valid options.')
            return render(request, 'ideas/submit_idea.html', {
                'form': form,
                'track_choices': IdeaSubmission.TRACK_CHOICES,
                'year_choices': IdeaSubmission.YEAR_CHOICES,
                'branch_choices': IdeaSubmission.BRANCH_CHOICES,
                'form_data': request.POST,
            })

    context = {
        'track_choices': IdeaSubmission.TRACK_CHOICES,
        'year_choices': IdeaSubmission.YEAR_CHOICES,
        'branch_choices': IdeaSubmission.BRANCH_CHOICES,
    }
    return render(request, 'ideas/submit_idea.html', context)


def submission_success(request):
    return render(request, 'ideas/submission_success.html')


@login_required
def manage_submissions(request):
    """Reviewer manage dashboard for idea submissions with one-click Convert to Idea."""
    profile = getattr(request.user, 'member_profile', None)
    is_authorized = (
        request.user.is_superuser or
        (profile and profile.role in ['super_admin', 'core_team_lead', 'application_reviewer'])
    )
    if not is_authorized:
        messages.error(request, 'Access restricted to reviewers and core leads.')
        return redirect('accounts:dashboard')

    if request.method == 'POST':
        sub_id = request.POST.get('submission_id')
        action = request.POST.get('action')
        submission = get_object_or_404(IdeaSubmission, id=sub_id)

        if action == 'convert':
            if not submission.converted_idea:
                base_slug = slugify(submission.title) or 'idea'
                slug = base_slug
                c = 1
                while Idea.objects.filter(slug=slug).exists():
                    slug = f"{base_slug}-{c}"
                    c += 1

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

        elif action == 'reject':
            submission.status = 'rejected'
            submission.save()
            messages.info(request, f'Marked submission #{submission.id} as Rejected.')

        return redirect('ideas:manage_submissions')

    submissions = IdeaSubmission.objects.all().order_by('-submitted_at')
    return render(request, 'ideas/manage_submissions.html', {'submissions': submissions})

