from django.db import models
from django.utils.text import slugify
from core.utils import get_unique_slug


class Album(models.Model):
    CATEGORY_CHOICES = [
        ('hackathons', 'Hackathons'),
        ('competitions', 'Competitions'),
        ('workshops', 'Workshops'),
        ('college_events', 'College Events'),
        ('team_trips', 'Team Trips'),
        ('behind_scenes', 'Behind the Scenes'),
        ('team_photos', 'Team Photos'),
        ('project_dev', 'Project Development'),
        ('celebrations', 'Celebrations'),
        ('funny_moments', 'Funny Moments'),
        ('achievements', 'Major Achievements'),
    ]

    title = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    year = models.PositiveIntegerField()
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    description = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to='memories/covers/', blank=True, null=True)
    linked_event = models.ForeignKey('events.Event', on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name='albums')
    linked_project = models.ForeignKey('projects.Project', on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name='albums')
    order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-year', 'order']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.title)
        super().save(*args, **kwargs)


class AlbumSection(models.Model):
    album = models.ForeignKey(Album, on_delete=models.CASCADE, related_name='sections')
    title = models.CharField(max_length=200)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f'{self.album.title} - {self.title}'


class MediaItem(models.Model):
    MEDIA_TYPE_CHOICES = [
        ('photo', 'Photo'),
        ('video', 'Video'),
    ]

    album = models.ForeignKey(Album, on_delete=models.CASCADE, related_name='media_items')
    section = models.ForeignKey(AlbumSection, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='media_items')
    media_type = models.CharField(max_length=10, choices=MEDIA_TYPE_CHOICES, default='photo')
    image = models.ImageField(upload_to='memories/photos/', blank=True, null=True)
    video = models.FileField(upload_to='memories/videos/', blank=True, null=True)
    video_url = models.URLField(blank=True, help_text='External video URL (YouTube/Vimeo)')
    caption = models.CharField(max_length=300, blank=True)
    date = models.DateField(null=True, blank=True)
    order = models.PositiveIntegerField(default=0)
    featured = models.BooleanField(default=False)

    class Meta:
        ordering = ['section__order', 'order']

    def __str__(self):
        return f'{self.album.title} - {self.caption or self.pk}'
