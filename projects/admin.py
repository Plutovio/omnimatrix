from django.contrib import admin
from .models import Project, ProjectCategory, ProjectImage


class ProjectImageInline(admin.TabularInline):
    model = ProjectImage
    extra = 3
    fields = ['image', 'caption', 'order']


@admin.register(ProjectCategory)
class ProjectCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'order']
    list_editable = ['order']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'status', 'featured', 'division', 'created_date']
    list_editable = ['status', 'featured']
    list_filter = ['status', 'featured', 'category', 'division']
    search_fields = ['name', 'short_description', 'team_members']
    prepopulated_fields = {'slug': ('name',)}
    inlines = [ProjectImageInline]
    fieldsets = [
        ('Basic Info', {'fields': ['name', 'slug', 'category', 'division', 'status', 'featured', 'order']}),
        ('Description', {'fields': ['short_description', 'full_description', 'problem_solved']}),
        ('Team & Tech', {'fields': ['team_members', 'technologies']}),
        ('Media', {'fields': ['cover_image', 'demo_video_url']}),
        ('Links', {'fields': ['github_link', 'demo_link', 'paper_link']}),
    ]
