from django.contrib import admin
from import_export.admin import ExportActionModelAdmin
from import_export import resources
from .models import Event, EventType, EventAnnouncement, EventPhoto, Competition, CompetitionTeamMember, EventRegistration


class EventAnnouncementInline(admin.TabularInline):
    model = EventAnnouncement
    extra = 2
    fields = ['date', 'title', 'text']


class EventPhotoInline(admin.TabularInline):
    model = EventPhoto
    extra = 5
    fields = ['image', 'caption', 'order']


@admin.register(EventType)
class EventTypeAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'order']
    list_editable = ['order']
    prepopulated_fields = {'slug': ('name',)}


def mark_upcoming(modeladmin, request, queryset):
    queryset.update(status='upcoming')
mark_upcoming.short_description = 'Mark selected as Upcoming'

def mark_ongoing(modeladmin, request, queryset):
    queryset.update(status='ongoing')
mark_ongoing.short_description = 'Mark selected as Ongoing'

def mark_completed(modeladmin, request, queryset):
    queryset.update(status='completed')
mark_completed.short_description = 'Mark selected as Completed'


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ['name', 'event_type', 'date', 'location', 'status', 'selection_status', 'featured', 'registration_open', 'max_capacity']
    list_editable = ['status', 'featured', 'registration_open']
    list_filter = ['status', 'selection_status', 'event_type', 'featured']
    search_fields = ['name', 'location', 'organizers']
    prepopulated_fields = {'slug': ('name',)}
    actions = [mark_upcoming, mark_ongoing, mark_completed]
    inlines = [EventAnnouncementInline, EventPhotoInline]
    fieldsets = [
        ('Basic', {'fields': ['name', 'slug', 'event_type', 'status', 'featured']}),
        ('Date & Location', {'fields': ['date', 'end_date', 'location']}),
        ('Details', {'fields': ['description', 'organizers', 'omnimatrix_teams', 'omnimatrix_participants', 'selection_status']}),
        ('Registration & Capacity', {'fields': ['registration_deadline', 'registration_link', 'registration_open', 'max_capacity', 'allow_waitlist']}),
        ('Media & Results', {'fields': ['cover_image', 'results_text']}),
    ]


class CompetitionTeamMemberInline(admin.TabularInline):
    model = CompetitionTeamMember
    extra = 2
    fields = ['member', 'role']


@admin.register(Competition)
class CompetitionAdmin(admin.ModelAdmin):
    list_display = ['title', 'theme', 'level', 'track', 'deadline', 'status', 'team_lead']
    list_editable = ['status']
    list_filter = ['level', 'track', 'status']
    search_fields = ['title', 'theme', 'short_description']
    prepopulated_fields = {'slug': ('title',)}
    inlines = [CompetitionTeamMemberInline]
    fieldsets = [
        ('Basic Info', {'fields': ['title', 'slug', 'theme', 'level', 'track', 'status']}),
        ('Schedule & Project', {'fields': ['month_window', 'deadline', 'linked_project']}),
        ('Team Lead', {'fields': ['team_lead']}),
        ('Overview', {'fields': ['short_description']}),
    ]

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser:
            return qs
        # Check division member restriction: Division members manage only competitions of their own track/division
        try:
            profile = request.user.member_profile
            if profile.role == 'division_member' and profile.division:
                return qs.filter(track=profile.division)
        except Exception:
            pass
        return qs


class EventRegistrationResource(resources.ModelResource):
    class Meta:
        model = EventRegistration
        fields = ('id', 'event__name', 'name', 'email', 'college', 'year', 'branch', 'phone', 'status', 'registered_at')


def mark_attended(modeladmin, request, queryset):
    queryset.update(status='attended')
mark_attended.short_description = 'Mark selected as Attended'

def mark_confirmed(modeladmin, request, queryset):
    queryset.update(status='confirmed')
mark_confirmed.short_description = 'Mark selected as Confirmed'

def mark_cancelled(modeladmin, request, queryset):
    queryset.update(status='cancelled')
mark_cancelled.short_description = 'Mark selected as Cancelled'


@admin.register(EventRegistration)
class EventRegistrationAdmin(ExportActionModelAdmin):
    resource_class = EventRegistrationResource
    list_display = ['name', 'email', 'event', 'status', 'year', 'college', 'registered_at']
    list_editable = ['status']
    list_filter = ['status', 'event', 'year']
    search_fields = ['name', 'email', 'college', 'branch']
    actions = [mark_confirmed, mark_attended, mark_cancelled]
    readonly_fields = ['event', 'name', 'email', 'college', 'year', 'branch', 'phone', 'registered_at', 'website']

