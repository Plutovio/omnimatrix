from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone
from applications.models import Application


class Query(models.Model):
    CATEGORY_CHOICES = [
        ('joining', 'Joining'),
        ('projects', 'Projects'),
        ('events', 'Events'),
        ('collaboration', 'Collaboration'),
        ('technical_help', 'Technical Help'),
        ('other', 'Other'),
    ]

    STATUS_CHOICES = [
        ('new', 'New'),
        ('in_progress', 'In Progress'),
        ('answered', 'Answered'),
        ('closed', 'Closed'),
    ]

    MAX_MESSAGE_LENGTH = 2000

    reference_id = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    name = models.CharField(max_length=200)
    email = models.EmailField()
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    subject = models.CharField(max_length=200)
    message = models.TextField(max_length=MAX_MESSAGE_LENGTH)
    year = models.CharField(max_length=10, choices=Application.YEAR_CHOICES, blank=True, default='')
    branch = models.CharField(max_length=20, choices=Application.BRANCH_CHOICES, blank=True, default='')
    is_public_requested = models.BooleanField(
        default=False,
        help_text='Asker opted in to have this query and answer shown publicly.',
    )
    is_public_published = models.BooleanField(
        default=False,
        help_text='Team-approved to display in the public Answered Queries feed.',
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    assigned_to = models.ForeignKey(
        'community.TeamMember',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_queries',
    )
    internal_notes = models.TextField(blank=True, help_text='Private staff notes (never shown publicly or emailed).')
    public_question = models.CharField(
        max_length=300,
        blank=True,
        default='',
        help_text='Sanitised question shown publicly instead of the raw subject (required before publishing).',
    )
    public_answer = models.TextField(blank=True, help_text='Reply sent to asker and shown if published.')
    answered_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='answered_queries',
    )
    answered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    website = models.CharField(max_length=200, blank=True)  # Honeypot

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Queries'

    def __str__(self):
        return f'{self.reference_id or "QRY"} - {self.subject} ({self.get_status_display()})'

    @property
    def first_name(self):
        parts = (self.name or '').strip().split()
        return parts[0] if parts else 'Student'

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new and not self.reference_id:
            self.reference_id = f'QRY-{self.pk:04d}'
            Query.objects.filter(pk=self.pk).update(reference_id=self.reference_id)


class FAQ(models.Model):
    question = models.CharField(max_length=300)
    answer = models.TextField()
    category = models.CharField(max_length=30, choices=Query.CATEGORY_CHOICES, default='joining')
    order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'FAQ'
        verbose_name_plural = 'FAQs'

    def __str__(self):
        return self.question
