from django.contrib import admin
from import_export.admin import ExportActionModelAdmin
from import_export import resources
from django.utils.text import slugify
from django.contrib import messages
from .models import Idea, IdeaType, IdeaUpdate, IdeaSubmission
from core.services import send_templated_email


class IdeaUpdateInline(admin.TabularInline):
    model = IdeaUpdate
    extra = 2
    fields = ['date', 'title', 'text']


@admin.register(IdeaType)
class IdeaTypeAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'order']
    list_editable = ['order']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Idea)
class IdeaAdmin(admin.ModelAdmin):
    list_display = ['title', 'idea_type', 'stage', 'division', 'created_date']
    list_editable = ['stage']
    list_filter = ['stage', 'idea_type', 'division']
    search_fields = ['title', 'short_description']
    prepopulated_fields = {'slug': ('title',)}
    inlines = [IdeaUpdateInline]
    fieldsets = [
        ('Basic', {'fields': ['title', 'slug', 'idea_type', 'stage', 'division', 'is_active']}),
        ('Content', {'fields': ['short_description', 'full_description', 'tags', 'cover_image']}),
        ('Links', {'fields': ['linked_project']}),
    ]


class IdeaSubmissionResource(resources.ModelResource):
    class Meta:
        model = IdeaSubmission
        fields = ('id', 'name', 'email', 'year', 'branch', 'branch_other', 'title', 'track', 'status', 'submitted_at', 'reviewer_notes')


def convert_to_idea_action(modeladmin, request, queryset):
    converted_count = 0
    default_type = IdeaType.objects.first()
    for submission in queryset:
        if not submission.converted_idea:
            base_slug = slugify(submission.title) or 'submission-idea'
            slug = base_slug
            counter = 1
            while Idea.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1

            new_idea = Idea.objects.create(
                title=submission.title,
                slug=slug,
                idea_type=default_type,
                short_description=submission.description[:280],
                full_description=submission.description,
                stage='idea',
                tags=submission.track,
                division=submission.get_track_display(),
            )
            submission.converted_idea = new_idea
            submission.status = 'accepted'
            submission.save()
            converted_count += 1

            # Send acceptance email
            if submission.email:
                send_templated_email(
                    recipient=submission.email,
                    subject=f"Idea Accepted: {submission.title} - Omnimatrix",
                    html_template="emails/idea_status_update.html",
                    context={'submission': submission},
                    email_type='idea_accepted',
                    dedup_key=f'idea_accepted_{submission.id}',
                )
    messages.success(request, f"Successfully converted {converted_count} submission(s) to public Roadmap Ideas.")
convert_to_idea_action.short_description = "Convert selected to public Idea (Stage: Idea)"


@admin.register(IdeaSubmission)
class IdeaSubmissionAdmin(ExportActionModelAdmin):
    resource_class = IdeaSubmissionResource
    list_display = ['title', 'name', 'email', 'track', 'status', 'submitted_at', 'converted_idea']
    list_editable = ['status']
    list_filter = ['status', 'track', 'year', 'branch']
    search_fields = ['title', 'name', 'email', 'description']
    actions = [convert_to_idea_action]
    readonly_fields = ['name', 'email', 'year', 'branch', 'branch_other', 'title', 'description', 'track', 'submitted_at', 'converted_idea', 'website']
    fieldsets = [
        ('Submission Info', {'fields': ['title', 'name', 'email', 'year', 'branch', 'branch_other', 'track', 'description', 'submitted_at']}),
        ('Reviewer Evaluation', {'fields': ['status', 'reviewer_notes', 'converted_idea']}),
        ('Bot Filter', {'classes': ['collapse'], 'fields': ['website']}),
    ]

