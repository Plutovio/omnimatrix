from django.db import models
from django.utils.text import slugify
from projects.models import Project
from core.utils import get_unique_slug


class IdeaType(models.Model):
    CHOICES = [
        ('current_idea', 'Current Idea'),
        ('future_project', 'Future Project'),
        ('under_development', 'Under Development'),
        ('problem_to_solve', 'Problem to Solve'),
        ('experimental', 'Experimental Concept'),
        ('research_direction', 'Research Direction'),
        ('tech_exploration', 'Technology Exploration'),
    ]
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.name)
        super().save(*args, **kwargs)


class Idea(models.Model):
    STAGE_CHOICES = [
        ('idea', 'Idea'),
        ('research', 'Research'),
        ('prototype', 'Prototype'),
        ('development', 'Development'),
        ('completed', 'Completed'),
    ]
    STAGE_ORDER = ['idea', 'research', 'prototype', 'development', 'completed']

    title = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    idea_type = models.ForeignKey(IdeaType, on_delete=models.SET_NULL, null=True, related_name='ideas')
    short_description = models.CharField(max_length=300)
    full_description = models.TextField()
    stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default='idea')
    cover_image = models.ImageField(upload_to='ideas/covers/', blank=True, null=True)
    tags = models.CharField(max_length=300, blank=True, help_text='Comma-separated tags')
    linked_project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name='linked_ideas',
                                        help_text='Link to completed project if idea is realized')
    division = models.CharField(max_length=100, blank=True)
    created_date = models.DateField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-created_date']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.title, reserved_slugs=['submit', 'manage'])
        super().save(*args, **kwargs)

    def get_stage_index(self):
        return self.STAGE_ORDER.index(self.stage) if self.stage in self.STAGE_ORDER else 0


class IdeaUpdate(models.Model):
    idea = models.ForeignKey(Idea, on_delete=models.CASCADE, related_name='updates')
    date = models.DateField()
    title = models.CharField(max_length=200)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f'{self.idea.title} - {self.title}'


class IdeaSubmission(models.Model):
    TRACK_CHOICES = [
        ('robotics', 'Robotics'),
        ('aiml', 'AI-ML'),
        ('software', 'Software'),
        ('hardware', 'Hardware'),
        ('other', 'Other'),
    ]

    STATUS_CHOICES = [
        ('new', 'New'),
        ('under_review', 'Under Review'),
        ('accepted', 'Accepted'),
        ('rejected', 'Declined'),
    ]

    YEAR_CHOICES = [
        ('1', '1st Year'),
        ('2', '2nd Year'),
        ('3', '3rd Year'),
        ('4', '4th Year'),
        ('other', 'Other'),
    ]

    BRANCH_CHOICES = [
        ('cse', 'CSE'),
        ('chemical', 'Chemical'),
        ('mechanical', 'Mechanical'),
        ('ece', 'ECE'),
        ('civil', 'Civil'),
        ('eee', 'EEE'),
        ('it', 'IT'),
        ('aids', 'AI/DS'),
        ('other', 'Other'),
    ]

    name = models.CharField(max_length=200)
    email = models.EmailField()
    year = models.CharField(max_length=10, choices=YEAR_CHOICES)
    branch = models.CharField(max_length=20, choices=BRANCH_CHOICES)
    branch_other = models.CharField(max_length=100, blank=True)
    title = models.CharField(max_length=200)
    description = models.TextField()
    track = models.CharField(max_length=20, choices=TRACK_CHOICES, default='other')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    reviewer_notes = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    converted_idea = models.OneToOneField(Idea, on_delete=models.SET_NULL, null=True, blank=True,
                                          related_name='submission_source',
                                          help_text='Public Idea created from this submission')
    website = models.CharField(max_length=100, blank=True)  # Honeypot

    class Meta:
        ordering = ['-submitted_at']

    def __str__(self):
        return f'[{self.get_status_display()}] {self.title} by {self.name}'

