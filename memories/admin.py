from django.contrib import admin
from .models import Album, AlbumSection, MediaItem


class AlbumSectionInline(admin.TabularInline):
    model = AlbumSection
    extra = 3
    fields = ['title', 'order']


class MediaItemInline(admin.TabularInline):
    model = MediaItem
    extra = 5
    fields = ['section', 'media_type', 'image', 'video_url', 'caption', 'date', 'order', 'featured']


@admin.register(Album)
class AlbumAdmin(admin.ModelAdmin):
    list_display = ['title', 'year', 'category', 'order']
    list_editable = ['order']
    list_filter = ['year', 'category']
    search_fields = ['title', 'description']
    prepopulated_fields = {'slug': ('title',)}
    inlines = [AlbumSectionInline, MediaItemInline]


@admin.register(MediaItem)
class MediaItemAdmin(admin.ModelAdmin):
    list_display = ['album', 'section', 'media_type', 'caption', 'featured', 'order']
    list_editable = ['featured', 'order']
    list_filter = ['album', 'media_type', 'featured']
    search_fields = ['caption']
