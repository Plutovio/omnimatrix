from django.db import models
from django.utils import timezone


class SiteConfig(models.Model):
    """Singleton model for site-wide configuration."""
    site_name = models.CharField(max_length=100, default='Omnimatrix')
    tagline = models.CharField(max_length=200, default='Build What\'s Next')
    hero_headline = models.CharField(max_length=300, default='Build What\'s Next')
    hero_subheadline = models.TextField(default='Where AI, Robotics, Research & Innovation converge.')
    about_short = models.TextField(default='We are a student club focused on building the future.')
    logo = models.ImageField(upload_to='site/', blank=True, null=True)
    og_image = models.ImageField(upload_to='site/', blank=True, null=True)
    founded_year = models.IntegerField(default=2024)
    instagram_url = models.URLField(blank=True)
    linkedin_url = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    youtube_url = models.URLField(blank=True)
    email = models.EmailField(blank=True)
    # Onboarding settings
    whatsapp_group_url = models.URLField(blank=True, default='', help_text='WhatsApp community link for accepted members')
    discord_invite_url = models.URLField(blank=True, default='', help_text='Discord server link for accepted members')
    orientation_date = models.CharField(max_length=150, blank=True, default='', help_text='Orientation date/time (e.g. Saturday, Oct 24 • 5:00 PM IST)')
    onboarding_contact_email = models.EmailField(blank=True, default='', help_text='Contact email address for onboarding questions')

    class Meta:
        verbose_name = 'Site Configuration'
        verbose_name_plural = 'Site Configuration'

    def __str__(self):
        return self.site_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class SiteStat(models.Model):
    label = models.CharField(max_length=100)
    value = models.CharField(max_length=50, help_text='Number or text to display')
    icon = models.CharField(max_length=50, blank=True, help_text='Icon class or emoji')
    order = models.PositiveIntegerField(default=0)
    is_computed = models.BooleanField(default=False, help_text='If True, value is computed from DB')
    computed_key = models.CharField(max_length=50, blank=True, help_text='Key for computed stats')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order']
        verbose_name = 'Site Statistic'
        verbose_name_plural = 'Site Statistics'

    def __str__(self):
        return self.label
