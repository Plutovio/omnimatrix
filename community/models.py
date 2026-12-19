from django.db import models
from django.utils.text import slugify
from core.utils import get_unique_slug


class AboutOmnimatrix(models.Model):
    """Singleton model for About section."""
    mission = models.TextField()
    vision = models.TextField()
    what_we_believe = models.TextField()
    what_makes_us_different = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'About Omnimatrix'
        verbose_name_plural = 'About Omnimatrix'

    def __str__(self):
        return 'About Omnimatrix'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={
            'mission': (
                'To empower students across every discipline to design, prototype, and ship '
                'real-world systems in AI, autonomous robotics, embedded hardware, and applied research — '
                'turning classroom curiosity into open, impactful engineering.'
            ),
            'vision': (
                'To become a leading student-driven innovation lab where beginners and experienced builders '
                'collaborate across divisions, compete on national and international stages, publish open '
                'work, and mentor the next cohort of technologists.'
            ),
            'what_we_believe': (
                'We believe in learning by building real things, keeping the barrier to entry welcoming for '
                'curious beginners, sharing knowledge openly, and valuing consistency and teamwork over hype.'
            ),
            'what_makes_us_different': (
                'We are builders first: structured skill tracks take members from foundations to production, '
                'cross-disciplinary squads own projects end-to-end, and every idea submitted to our lab is '
                'read and evaluated by peers who ship.'
            ),
        })
        return obj


class Division(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.name)
        super().save(*args, **kwargs)


class TeamMember(models.Model):
    ROLE_CHOICES = [
        ('founder', 'Founder'),
        ('lead', 'Team Lead'),
        ('core', 'Core Member'),
        ('member', 'Member'),
        ('alumni', 'Alumni'),
    ]

    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='member')
    role_title = models.CharField(max_length=200, blank=True, help_text='e.g. President, AI Lead')
    division = models.ForeignKey(Division, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='members')
    photo = models.ImageField(upload_to='community/members/', blank=True, null=True)
    bio = models.TextField(blank=True)
    linkedin_url = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    email = models.EmailField(blank=True)
    year_joined = models.PositiveIntegerField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.name)
        super().save(*args, **kwargs)


class CommunityUpdate(models.Model):
    UPDATE_TYPES = [
        ('announcement', 'Club Announcement'),
        ('new_project', 'New Project'),
        ('achievement', 'Achievement'),
        ('team_update', 'Team Update'),
        ('news', 'Important News'),
    ]

    title = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    update_type = models.CharField(max_length=20, choices=UPDATE_TYPES)
    content = models.TextField()
    date = models.DateField(auto_now_add=True)
    image = models.ImageField(upload_to='community/updates/', blank=True, null=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.title)
        super().save(*args, **kwargs)


class SkillTrack(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    skill_key = models.CharField(
        max_length=50,
        blank=True,
        help_text='Optional key matching Join form skills (e.g. python, ml_ai, robotics, web_dev, embedded, iot, cad, opencv, nlp, research)'
    )
    description = models.TextField(blank=True)
    icon = models.CharField(max_length=50, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.name)
        super().save(*args, **kwargs)


class SkillLevel(models.Model):
    LEVEL_CHOICES = [
        ('basic', 'Basic'),
        ('intermediate', 'Intermediate'),
        ('advanced', 'Advanced'),
    ]

    track = models.ForeignKey(SkillTrack, on_delete=models.CASCADE, related_name='levels')
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES)
    title = models.CharField(max_length=150, help_text='e.g. Core Foundations, Applied Systems, Mastery')
    description = models.TextField(help_text='What is covered in this tier')
    topics = models.TextField(help_text='Topics, languages, or tools (comma-separated or list)')
    resource_links = models.TextField(blank=True, help_text='Curated resource links (one per line: Name | URL)')
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['track', 'order']
        unique_together = ('track', 'level')

    def __str__(self):
        return f'{self.track.name} - {self.get_level_display()}: {self.title}'

    def get_topics_list(self):
        if not self.topics:
            return []
        return [t.strip() for t in self.topics.split(',') if t.strip()]

    def get_resource_links_list(self):
        links = []
        # Structured SkillResource entries first
        for res in self.resources.all():
            links.append({
                'name': res.title,
                'url': res.url,
                'resource_type': res.get_resource_type_display(),
                'description': res.description,
            })
        # Backwards-compatible legacy text field links
        if self.resource_links:
            for line in self.resource_links.splitlines():
                line = line.strip()
                if not line:
                    continue
                if '|' in line:
                    name, url = line.split('|', 1)
                    links.append({'name': name.strip(), 'url': url.strip(), 'resource_type': 'Link', 'description': ''})
                else:
                    links.append({'name': line, 'url': line, 'resource_type': 'Link', 'description': ''})
        return links


class SkillResource(models.Model):
    RESOURCE_TYPE_CHOICES = [
        ('docs', 'Documentation'),
        ('course', 'Course'),
        ('video', 'Video'),
        ('repo', 'GitHub Repo'),
        ('article', 'Article / Guide'),
        ('tool', 'Tool / Dataset'),
    ]

    level = models.ForeignKey(SkillLevel, on_delete=models.CASCADE, related_name='resources')
    title = models.CharField(max_length=200)
    url = models.URLField()
    resource_type = models.CharField(max_length=20, choices=RESOURCE_TYPE_CHOICES, default='article')
    description = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'title']

    def __str__(self):
        return f'{self.title} ({self.level.track.name} - {self.level.get_level_display()})'

