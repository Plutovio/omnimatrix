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


class SiteFixesVerificationTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = Client()

    def test_privacy_and_terms_pages_and_links(self):
        privacy_resp = self.client.get(reverse('core:privacy'))
        self.assertEqual(privacy_resp.status_code, 200)
        self.assertContains(privacy_resp, 'Privacy')
        self.assertContains(privacy_resp, 'Join the Matrix Form')
        self.assertContains(privacy_resp, 'Submit an Idea Form')
        self.assertContains(privacy_resp, 'Data Retention')

        terms_resp = self.client.get(reverse('core:terms'))
        self.assertEqual(terms_resp.status_code, 200)
        self.assertContains(terms_resp, 'Terms of')
        self.assertContains(terms_resp, 'invite-only')

        home_resp = self.client.get('/')
        self.assertContains(home_resp, '/privacy/')
        self.assertContains(home_resp, '/terms/')

        apply_resp = self.client.get(reverse('applications:apply'))
        self.assertContains(apply_resp, '/privacy/')
        self.assertContains(apply_resp, '/terms/')

    def test_custom_404_and_500_templates(self):
        resp_404 = self.client.get('/this-page-definitely-does-not-exist-xyz/')
        self.assertEqual(resp_404.status_code, 404)
        self.assertTemplateUsed(resp_404, '404.html')
        self.assertContains(resp_404, 'Coordinate Not Found', status_code=404)

        from django.template.loader import render_to_string
        rendered_500 = render_to_string('500.html')
        self.assertIn('500', rendered_500)
        self.assertIn('System Malfunction', rendered_500)
        self.assertIn('#060b09', rendered_500)

    def test_password_reset_templates_have_no_dev_text(self):
        resp = self.client.get(reverse('accounts:password_reset'))
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, 'local development mode')
        self.assertNotContains(resp, 'console terminal')

        done_resp = self.client.get(reverse('accounts:password_reset_done'))
        self.assertEqual(done_resp.status_code, 200)
        self.assertNotContains(done_resp, 'development mode')
        self.assertNotContains(done_resp, 'console log')

    def test_form_choices_match_across_join_and_idea(self):
        self.assertEqual(Application.YEAR_CHOICES, IdeaSubmission.YEAR_CHOICES)
        self.assertEqual(Application.BRANCH_CHOICES, IdeaSubmission.BRANCH_CHOICES)

    def test_join_form_branch_other_and_duplicate_email_blocked(self):
        # Branch=other without branch_other -> inline error, input preserved
        resp = self.client.post(reverse('applications:apply'), {
            'name': 'Riya Sen',
            'email': 'riya@college.edu',
            'year': '2',
            'branch': 'other',
            'branch_other': '',
            'why_join': 'I want to build AI robots.',
            'consent': 'on',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Please specify your branch')
        self.assertContains(resp, 'Riya Sen')

        # Valid submission succeeds and blocks duplicate
        resp2 = self.client.post(reverse('applications:apply'), {
            'name': 'Riya Sen',
            'email': 'riya@college.edu',
            'year': 'other',
            'branch': 'other',
            'branch_other': 'Aerospace',
            'why_join': 'I want to build AI robots.',
            'consent': 'on',
        })
        self.assertEqual(resp2.status_code, 302)
        self.assertTrue(Application.objects.filter(email='riya@college.edu', branch_other='Aerospace').exists())

        # Duplicate email (different case) blocked
        resp3 = self.client.post(reverse('applications:apply'), {
            'name': 'Riya Duplicate',
            'email': 'RIYA@COLLEGE.EDU',
            'year': '2',
            'branch': 'cse',
            'why_join': 'Trying again.',
            'consent': 'on',
        })
        self.assertEqual(resp3.status_code, 200)
        self.assertContains(resp3, 'already been submitted')
        self.assertEqual(Application.objects.filter(email__iexact='riya@college.edu').count(), 1)

    def test_idea_form_placeholder_validation_branch_other_and_rate_limit(self):
        from django.core.cache import cache
        cache.clear()
        # Blank dropdowns & missing branch_other produce inline errors and preserve input
        resp = self.client.post(reverse('ideas:submit'), {
            'name': 'Kabir Mehta',
            'email': 'kabir@college.edu',
            'year': '',
            'branch': 'other',
            'branch_other': '',
            'track': '',
            'title': 'Smart Rover',
            'description': 'Autonomous rover for campus.',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Please select your academic year.')
        self.assertContains(resp, 'Please specify your branch')
        self.assertContains(resp, 'Please select a domain track.')
        self.assertContains(resp, 'Smart Rover')

        # Valid 5 submissions hit rate limit on 6th
        for i in range(4):
            r = self.client.post(reverse('ideas:submit'), {
                'name': 'Kabir Mehta',
                'email': f'kabir{i}@college.edu',
                'year': '3',
                'branch': 'other',
                'branch_other': 'Biotech',
                'track': 'robotics',
                'title': f'Rover {i}',
                'description': 'Concept description.',
            })
            self.assertEqual(r.status_code, 302)

        # 6th POST (1 failed + 4 valid = 5 prior counted) -> 429
        r_limited = self.client.post(reverse('ideas:submit'), {
            'name': 'Kabir Mehta',
            'email': 'kabir5@college.edu',
            'year': '3',
            'branch': 'cse',
            'track': 'aiml',
            'title': 'Rover 5',
            'description': 'Should be rate limited.',
        })
        self.assertEqual(r_limited.status_code, 429)
        self.assertContains(r_limited, 'Too many submissions', status_code=429)

    def test_admin_portal_invite_account_and_pitch_review_and_csv(self):
        from django.contrib.auth.models import User
        from accounts.models import MemberProfile

        admin_user = User.objects.create_superuser('super_tester', 'super@omni.club', 'StrongPass123!')
        MemberProfile.objects.create(user=admin_user, role='super_admin', must_change_password=False)
        self.client.force_login(admin_user)

        # Invite team account via password-setup link
        invite_resp = self.client.post(reverse('accounts:admin_portal'), {
            'action': 'invite_team_account',
            'active_tab': 'team',
            'name': 'Invited Member',
            'email': 'invited@omni.club',
            'portal_role': 'application_reviewer',
            'invite_mode': 'reset_link',
            'send_invite_email': 'on',
        }, follow=True)
        self.assertEqual(invite_resp.status_code, 200)
        self.assertTrue(User.objects.filter(email='invited@omni.club').exists())

        # Invite team account via temporary password
        temp_resp = self.client.post(reverse('accounts:admin_portal'), {
            'action': 'invite_team_account',
            'active_tab': 'team',
            'name': 'Temp Member',
            'email': 'temp@omni.club',
            'portal_role': 'division_member',
            'invite_mode': 'temp_password',
            'send_invite_email': 'on',
        }, follow=True)
        self.assertEqual(temp_resp.status_code, 200)
        self.assertContains(temp_resp, 'Temp Password:')
        self.assertTrue(User.objects.filter(email='temp@omni.club').exists())

        # Review pitch: update status & notes, search, filter, and CSV export
        pitch = IdeaSubmission.objects.create(
            name='Neha Rao',
            email='neha@college.edu',
            year='2',
            branch='other',
            branch_other='Mechatronics',
            track='robotics',
            title='Line Follower V2',
            description='PID-tuned bot',
        )
        upd_resp = self.client.post(reverse('accounts:admin_portal'), {
            'action': 'update_pitch_status',
            'active_tab': 'pitches',
            'submission_id': pitch.id,
            'status': 'under_review',
            'reviewer_notes': 'Strong robotics idea',
        }, follow=True)
        self.assertEqual(upd_resp.status_code, 200)
        pitch.refresh_from_db()
        self.assertEqual(pitch.status, 'under_review')
        self.assertEqual(pitch.reviewer_notes, 'Strong robotics idea')

        # Filter & search
        filter_resp = self.client.get(reverse('accounts:admin_portal'), {
            'tab': 'pitches',
            'pitch_status': 'under_review',
            'pitch_q': 'Line Follower',
        })
        self.assertEqual(filter_resp.status_code, 200)
        self.assertContains(filter_resp, 'Line Follower V2')
        self.assertContains(filter_resp, 'Mechatronics')

        # CSV export
        csv_resp = self.client.get(reverse('accounts:admin_portal'), {'export': 'pitches'})
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp['Content-Type'], 'text/csv')
        csv_text = csv_resp.content.decode('utf-8')
        self.assertIn('Reviewer Notes', csv_text)
        self.assertIn('Strong robotics idea', csv_text)
        self.assertIn('Mechatronics', csv_text)


class Phase2FeaturesTests(TestCase):
    def setUp(self):
        self.client = Client()
        from django.contrib.auth.models import User
        from community.models import Division, TeamMember
        from accounts.models import MemberProfile

        self.div_ai = Division.objects.create(name='AI Division', slug='ai-div', description='AI work')
        self.div_rob = Division.objects.create(name='Robotics Division', slug='rob-div', description='Robotics work')

        self.cat_ai = ProjectCategory.objects.create(name='AI Division', slug='ai-div')
        self.cat_rob = ProjectCategory.objects.create(name='Robotics Division', slug='rob-div')

        self.proj_ai = Project.objects.create(
            name='AI Project One', slug='ai-proj-1', category=self.cat_ai,
            division='AI Division', short_description='AI desc', full_description='Full'
        )
        self.proj_rob = Project.objects.create(
            name='Robotics Project One', slug='rob-proj-1', category=self.cat_rob,
            division='Robotics Division', short_description='Rob desc', full_description='Full'
        )

        self.admin_user = User.objects.create_superuser('p2_admin', 'p2_admin@omni.club', 'Pass12345!')
        MemberProfile.objects.create(user=self.admin_user, role='super_admin', must_change_password=False)

        self.lead_user = User.objects.create_user('p2_lead', 'p2_lead@omni.club', 'Pass12345!')
        MemberProfile.objects.create(user=self.lead_user, role='division_lead', division=self.div_ai, must_change_password=False)

        self.member_user = User.objects.create_user('p2_member', 'p2_member@omni.club', 'Pass12345!')
        MemberProfile.objects.create(user=self.member_user, role='division_member', division=self.div_ai, must_change_password=False)

        TeamMember.objects.create(name='AI Lead Person', slug='ai-lead-person', role='lead', division=self.div_ai, is_active=True)

    def test_role_based_access_control_direct_urls(self):
        # Plain Member can view own dashboard with division/projects/events/announcements
        self.client.force_login(self.member_user)
        dash = self.client.get(reverse('accounts:dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'AI Division')
        self.assertContains(dash, 'AI Project One')
        self.assertNotContains(dash, 'Robotics Project One')
        self.assertContains(dash, 'Read-Only Access')

        # Plain Member blocked from admin portal & admin-only URLs
        self.assertEqual(self.client.get(reverse('accounts:admin_portal')).status_code, 403)
        self.assertEqual(self.client.get(reverse('accounts:admin_portal_health')).status_code, 403)
        self.assertEqual(self.client.get(f"{reverse('accounts:admin_portal')}?tab=team").status_code, 403)
        self.assertEqual(self.client.get(f"{reverse('accounts:admin_portal')}?tab=config").status_code, 403)

        # Division Lead can access own division's portal view, NOT other divisions or admin-only tabs
        self.client.force_login(self.lead_user)
        ok_resp = self.client.get(f"{reverse('accounts:admin_portal')}?tab=projects")
        self.assertEqual(ok_resp.status_code, 200)
        self.assertContains(ok_resp, 'AI Project One')
        self.assertNotContains(ok_resp, 'Robotics Project One')

        # Direct URL to other division -> 403
        self.assertEqual(self.client.get(f"{reverse('accounts:admin_portal')}?tab=projects&division={self.div_rob.slug}").status_code, 403)
        self.assertEqual(self.client.get(f"{reverse('accounts:admin_portal')}?tab=projects&division_id={self.div_rob.id}").status_code, 403)

        # Direct POST editing another division's project -> 403
        edit_other = self.client.post(reverse('accounts:admin_portal'), {
            'action': 'edit_project',
            'active_tab': 'projects',
            'project_id': self.proj_rob.id,
            'name': 'Hacked Name',
        })
        self.assertEqual(edit_other.status_code, 403)
        self.proj_rob.refresh_from_db()
        self.assertEqual(self.proj_rob.name, 'Robotics Project One')

        # Admin-only tabs & health -> 403 for Division Lead
        for tab in ['team', 'config', 'decisions', 'outbox', 'analytics']:
            self.assertEqual(self.client.get(f"{reverse('accounts:admin_portal')}?tab={tab}").status_code, 403)
        self.assertEqual(self.client.get(reverse('accounts:admin_portal_health')).status_code, 403)

        # Admin sees everything
        self.client.force_login(self.admin_user)
        admin_resp = self.client.get(f"{reverse('accounts:admin_portal')}?tab=projects")
        self.assertEqual(admin_resp.status_code, 200)
        self.assertContains(admin_resp, 'AI Project One')
        self.assertContains(admin_resp, 'Robotics Project One')

    def test_seed_demo_pagination_dynamic_months_search_home_and_skills(self):
        from django.core.management import call_command
        call_command('seed_demo')
        # Idempotency check
        call_command('seed_demo')

        # Home page title not duplicated, carousel buttons exist, events pulled as upcoming competitions
        home = self.client.get('/')
        self.assertEqual(home.status_code, 200)
        import re
        title_match = re.search(r'<title>(.*?)</title>', home.content.decode('utf-8'), re.DOTALL)
        self.assertIsNotNone(title_match)
        self.assertEqual(title_match.group(1).count("Build What's Next."), 1)
        self.assertContains(home, 'pillar-prev-btn')
        self.assertContains(home, 'pillar-next-btn')
        self.assertContains(home, 'Demo Robotics Hackathon')

        # Pagination works on all 4 list pages
        self.assertContains(self.client.get('/projects/'), 'Next →')
        self.assertContains(self.client.get('/ideas/'), 'Next →')
        self.assertContains(self.client.get('/events/'), 'Next →')
        self.assertContains(self.client.get('/memories/'), 'Next →')

        # Dynamic event month filter reflects real Event dates
        ev_resp = self.client.get('/events/')
        self.assertTrue(len(ev_resp.context['month_choices']) >= 3)

        # Skill Tracks -> Levels -> Resources & Join-form link (?track=ml_ai)
        sk_resp = self.client.get('/community/skills/?track=ml_ai')
        self.assertEqual(sk_resp.status_code, 200)
        self.assertContains(sk_resp, 'PyTorch Tutorials')
        self.assertEqual(sk_resp.context['requested_track'], 'ml_ai')

        # Community page renders all divisions including empty ones & expanded mission
        comm = self.client.get('/community/')
        self.assertEqual(comm.status_code, 200)
        self.assertContains(comm, 'AI Division')
        self.assertContains(comm, 'Robotics Division')
        self.assertContains(comm, 'AI Lead Person')

        # Global search suggestions API includes Memories (Albums)
        api = self.client.get(reverse('core:search_suggestions'), {'q': 'Sprint'})
        self.assertEqual(api.status_code, 200)
        categories = {s['category'] for s in api.json()['suggestions']}
        self.assertIn('Memory', categories)
