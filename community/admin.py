from django.contrib import admin
from .models import AboutOmnimatrix, Division, TeamMember, CommunityUpdate, SkillTrack, SkillLevel


class SkillLevelInline(admin.TabularInline):
    model = SkillLevel
    extra = 3
    fields = ['level', 'title', 'description', 'topics', 'resource_links', 'order']


@admin.register(SkillTrack)
class SkillTrackAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'order']
    list_editable = ['order']
    prepopulated_fields = {'slug': ('name',)}
    inlines = [SkillLevelInline]


@admin.register(SkillLevel)
class SkillLevelAdmin(admin.ModelAdmin):
    list_display = ['track', 'level', 'title', 'order']
    list_editable = ['order']
    list_filter = ['track', 'level']
    search_fields = ['title', 'description', 'topics']



@admin.register(AboutOmnimatrix)
class AboutOmnimatrixAdmin(admin.ModelAdmin):
    fieldsets = [
        ('About', {'fields': ['mission', 'vision', 'what_we_believe', 'what_makes_us_different']}),
    ]

    def has_add_permission(self, request):
        return not AboutOmnimatrix.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Division)
class DivisionAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'order']
    list_editable = ['order']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(TeamMember)
class TeamMemberAdmin(admin.ModelAdmin):
    list_display = ['name', 'role', 'role_title', 'division', 'is_active', 'order']
    list_editable = ['role', 'is_active', 'order']
    list_filter = ['role', 'division', 'is_active']
    search_fields = ['name', 'bio', 'role_title']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(CommunityUpdate)
class CommunityUpdateAdmin(admin.ModelAdmin):
    list_display = ['title', 'update_type', 'date', 'is_active']
    list_editable = ['is_active']
    list_filter = ['update_type', 'is_active']
    search_fields = ['title', 'content']
    prepopulated_fields = {'slug': ('title',)}
