from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User

from .models import Idea, IdeaType, IdeaSubmission
from accounts.models import MemberProfile


class IdeaSubmissionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.itype = IdeaType.objects.create(name='Public Concepts', slug='public-concepts')
        self.reviewer_user = User.objects.create_user(username='reviewer_idea', password='TestPassword123')
        self.profile = MemberProfile.objects.create(user=self.reviewer_user, role='core_team_lead', must_change_password=False)

    def test_public_idea_pitch_submission(self):
        """Visitors can submit project/research ideas via the public form."""
        url = reverse('ideas:submit')
        response = self.client.post(url, {
            'name': 'Meera Joshi',
            'email': 'meera@student.edu',
            'year': '2',
            'branch': 'ECE',
            'title': 'Solar-Powered River Trash Interceptor',
            'description': 'Autonomous floating barrier with paddle wheel and solar panel that collects micro-plastics.',
            'track': 'robotics',
            'website': '',
        })
        self.assertEqual(response.status_code, 302)
        sub = IdeaSubmission.objects.filter(email='meera@student.edu').first()
        self.assertIsNotNone(sub)
        self.assertEqual(sub.status, 'new')
        self.assertEqual(sub.title, 'Solar-Powered River Trash Interceptor')

    def test_idea_pitch_honeypot_rejection(self):
        """Submissions with the bot website field filled must be ignored."""
        url = reverse('ideas:submit')
        response = self.client.post(url, {
            'name': 'Bot Pitcher',
            'email': 'bot@crypto-spam.com',
            'year': '1',
            'title': 'Crypto Scheme',
            'description': 'Spam message',
            'website': 'https://badsite.com',
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(IdeaSubmission.objects.filter(email='bot@crypto-spam.com').exists())

    def test_convert_submission_to_public_idea(self):
        """Reviewers can convert an accepted pitch submission into a live public Idea."""
        sub = IdeaSubmission.objects.create(
            name='Kunal Shah',
            email='kunal@student.edu',
            year='3',
            branch='CSE',
            title='Autonomous Delivery Quadcopter',
            description='Drone delivery for campus lab equipment.',
            track='robotics',
            status='under_review',
        )

        self.client.login(username='reviewer_idea', password='TestPassword123')
        url = reverse('ideas:manage_submissions')
        response = self.client.post(url, {
            'action': 'convert',
            'submission_id': sub.id,
        })
        self.assertEqual(response.status_code, 302)

        sub.refresh_from_db()
        self.assertEqual(sub.status, 'accepted')
        self.assertIsNotNone(sub.converted_idea)
        self.assertEqual(sub.converted_idea.title, sub.title)
        self.assertEqual(sub.converted_idea.stage, 'idea')
