from django.contrib import admin
from .models import SiteConfig, SiteStat


@admin.register(SiteConfig)
class SiteConfigAdmin(admin.ModelAdmin):
    fieldsets = [
        ('Branding', {'fields': ['site_name', 'tagline', 'logo', 'og_image']}),
        ('Hero', {'fields': ['hero_headline', 'hero_subheadline']}),
        ('About', {'fields': ['about_short', 'founded_year']}),
        ('Social Links', {'fields': ['instagram_url', 'linkedin_url', 'github_url', 'youtube_url', 'email']}),
    ]

    def has_add_permission(self, request):
        return not SiteConfig.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SiteStat)
class SiteStatAdmin(admin.ModelAdmin):
    list_display = ['label', 'value', 'icon', 'order', 'is_active']
    list_editable = ['value', 'order', 'is_active']
    list_filter = ['is_active']
    search_fields = ['label']
