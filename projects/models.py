from django.db import models
from django.utils.text import slugify
from taggit.managers import TaggableManager
from core.utils import get_unique_slug


class ProjectCategory(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']
        verbose_name_plural = 'Project Categories'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.name)
        super().save(*args, **kwargs)


class Project(models.Model):
    STATUS_CHOICES = [
        ('planned', 'Planned'),
        ('in_progress', 'In Progress'),
        ('completed', 'Completed'),
        ('on_hold', 'On Hold'),
    ]

    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    category = models.ForeignKey(ProjectCategory, on_delete=models.SET_NULL, null=True, related_name='projects')
    short_description = models.CharField(max_length=300)
    full_description = models.TextField()
    problem_solved = models.TextField(blank=True)
    technologies = TaggableManager(blank=True)
    team_members = models.TextField(blank=True, help_text='Comma-separated member names')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='planned')
    cover_image = models.ImageField(upload_to='projects/covers/', blank=True, null=True)
    github_link = models.URLField(blank=True)
    demo_link = models.URLField(blank=True)
    paper_link = models.URLField(blank=True)
    demo_video_url = models.URLField(blank=True, help_text='YouTube/Vimeo embed URL')
    featured = models.BooleanField(default=False)
    division = models.CharField(max_length=100, blank=True, help_text='Division owner for access control')
    created_date = models.DateField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-featured', 'order', '-created_date']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.name)
        super().save(*args, **kwargs)


class ProjectImage(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='projects/gallery/')
    caption = models.CharField(max_length=200, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f'{self.project.name} - Image {self.order}'
