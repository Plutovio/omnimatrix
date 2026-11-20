from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from datetime import date, timedelta
from unittest.mock import patch

from projects.models import Project, ProjectCategory
from ideas.models import Idea, IdeaType, IdeaSubmission
from events.models import Event, Competition, EventRegistration
from memories.models import Album
from applications.models import Application
from accounts.models import EmailLog
from core.services import send_templated_email


class SearchPrivacyAndEmailTests(TestCase):
    def setUp(self):
        self.client = Client()
        cat = ProjectCategory.objects.create(name='AI', slug='ai')
        self.public_project = Project.objects.create(
            name='Autonomous Quadruped Robot',
            slug='autonomous-quadruped-robot',
            category=cat,
            short_description='SecretKeyword sorting robotic platform',
            problem_solved='Solving sorting and navigation',
        )

        itype = IdeaType.objects.create(name='Concept', slug='concept')
        self.public_idea = Idea.objects.create(
            title='SecretKeyword Distributed Swarm Intelligence',
            slug='swarm-intel',
            idea_type=itype,
            short_description='A study in decentralized robot coordination',
            full_description='Detailed explanation of robot coordination.',
            stage='idea',
        )

        # Private models that should NEVER leak via search
        self.private_app = Application.objects.create(
            name='SecretKeyword Candidate Doe',
            email='candidate@secret.com',
            year='1',
            branch='cse',
            why_join='SecretKeyword motivation',
        )
        self.private_sub = IdeaSubmission.objects.create(
            name='Private Submitter',
            email='sub@secret.com',
            title='SecretKeyword Private Pitch',
            description='Confidential pitch description',
        )

    def test_search_strictly_excludes_private_records(self):
        """Global search must only expose public entities and never private applications or submissions."""
        url = reverse('core:search')
        response = self.client.get(url, {'q': 'SecretKeyword'})
        self.assertEqual(response.status_code, 200)

        # Public project & idea should appear
        self.assertContains(response, 'Autonomous Quadruped Robot')
        self.assertContains(response, 'SecretKeyword Distributed Swarm Intelligence')

        # Private application and private idea submission must NEVER appear
        self.assertNotContains(response, 'SecretKeyword Candidate Doe')
        self.assertNotContains(response, 'candidate@secret.com')
        self.assertNotContains(response, 'SecretKeyword Private Pitch')

    def test_search_suggestions_api(self):
        """Live autocomplete endpoint returns structured suggestions with title, url, and category."""
        url = reverse('core:search_suggestions')
        response = self.client.get(url, {'q': 'Quadruped'})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('suggestions', data)
        self.assertIsInstance(data['suggestions'], list)
        self.assertTrue(len(data['suggestions']) > 0)
        for item in data['suggestions']:
            self.assertIn('title', item)
            self.assertIn('url', item)
            self.assertIn('category', item)
        self.assertTrue(any('Quadruped' in item['title'] for item in data['suggestions']))

    def test_email_deduplication_and_logging(self):
        """send_templated_email creates EmailLog and suppresses duplicate keys."""
        dedup = 'test_unique_key_123'
        
        # First send
        send_templated_email(
            recipient='testuser@example.com',
            subject='Test Subject 1',
            html_template='emails/base_email.html',
            context={'heading': 'Hello', 'body_text': 'World'},
            email_type='application_received',
            dedup_key=dedup,
            async_send=False,
        )

        log = EmailLog.objects.filter(dedup_key=dedup).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.recipient, 'testuser@example.com')
        self.assertEqual(log.status, 'sent')

        # Second send with same dedup_key must be skipped
        send_templated_email(
            recipient='testuser@example.com',
            subject='Test Subject 2',
            html_template='emails/base_email.html',
            context={'heading': 'Hello Again'},
            email_type='application_received',
            dedup_key=dedup,
            async_send=False,
        )
        self.assertEqual(EmailLog.objects.filter(dedup_key=dedup).count(), 1)
