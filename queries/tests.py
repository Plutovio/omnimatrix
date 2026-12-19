from datetime import timedelta
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from accounts.models import MemberProfile
from community.models import Division, TeamMember
from .models import FAQ, Query


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    QUERIES_NOTIFICATION_EMAIL='team@omnimatrix.club',
)
class QueriesFeatureTests(TestCase):
    def setUp(self):
        cache.clear()
        mail.outbox.clear()
        self.client = Client()
        self.div = Division.objects.create(name='AI Division', slug='ai-div')
        self.admin_user = User.objects.create_superuser('q_admin', 'q_admin@omni.club', 'Pass12345!')
        MemberProfile.objects.create(user=self.admin_user, role='super_admin', must_change_password=False)

        self.lead_user = User.objects.create_user('q_lead', 'q_lead@omni.club', 'Pass12345!')
        MemberProfile.objects.create(user=self.lead_user, role='division_lead', division=self.div, must_change_password=False)

        self.tm_one = TeamMember.objects.create(name='Member One', slug='member-one', role='member', division=self.div)
        self.tm_two = TeamMember.objects.create(name='Member Two', slug='member-two', role='member', division=self.div)

        self.member_user = User.objects.create_user('q_member', 'q_member@omni.club', 'Pass12345!')
        MemberProfile.objects.create(
            user=self.member_user, role='division_member', division=self.div,
            team_member=self.tm_one, must_change_password=False,
        )

    def test_nav_links_and_sitemap(self):
        home = self.client.get('/')
        self.assertEqual(home.status_code, 200)
        self.assertContains(home, '/queries/')

        sm = self.client.get('/sitemap.xml')
        self.assertEqual(sm.status_code, 200)
        self.assertContains(sm, '/queries/')

    def test_query_validation_duplicate_honeypot_and_emails(self):
        # Missing required fields -> inline errors, input preserved
        bad = self.client.post(reverse('queries:index'), {
            'name': 'Arjun Sharma',
            'email': 'arjun@college.edu',
            'category': '',
            'subject': '',
            'message': '',
        })
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, 'Please choose a category.')
        self.assertContains(bad, 'Arjun Sharma')

        # Valid submission -> reference ID, ack email + team notification email
        ok = self.client.post(reverse('queries:index'), {
            'name': 'Arjun Sharma',
            'email': 'arjun@college.edu',
            'category': 'joining',
            'subject': 'Can beginners join?',
            'message': 'I am in 1st year with zero robotics experience.',
            'year': '1',
            'branch': 'cse',
            'is_public_requested': 'on',
        })
        self.assertEqual(ok.status_code, 302)
        q = Query.objects.get(email='arjun@college.edu')
        self.assertTrue(q.reference_id.startswith('QRY-'))
        self.assertEqual(len(mail.outbox), 2)
        recipients = {m.to[0] for m in mail.outbox}
        self.assertIn('arjun@college.edu', recipients)
        self.assertIn('team@omnimatrix.club', recipients)

        # Success page shows reference ID
        succ = self.client.get(reverse('queries:success'))
        self.assertContains(succ, q.reference_id)

        # Duplicate within 1 hour blocked
        dup = self.client.post(reverse('queries:index'), {
            'name': 'Arjun Sharma',
            'email': 'arjun@college.edu',
            'category': 'joining',
            'subject': 'Can beginners join?',
            'message': 'Duplicate attempt.',
        })
        self.assertEqual(dup.status_code, 200)
        self.assertContains(dup, 'already submitted')

        # Honeypot silently discards
        bot = self.client.post(reverse('queries:index'), {
            'name': 'Bot',
            'email': 'bot@spam.test',
            'category': 'other',
            'subject': 'Spam',
            'message': 'Buy now',
            'website': 'https://spam.example',
        })
        self.assertEqual(bot.status_code, 302)
        self.assertFalse(Query.objects.filter(email='bot@spam.test').exists())

    def test_rate_limit(self):
        cache.clear()
        for i in range(5):
            r = self.client.post(reverse('queries:index'), {
                'name': 'Tester',
                'email': f't{i}@college.edu',
                'category': 'other',
                'subject': f'Question {i}',
                'message': 'Valid message.',
            })
            self.assertEqual(r.status_code, 302)

        r6 = self.client.post(reverse('queries:index'), {
            'name': 'Tester',
            'email': 't5@college.edu',
            'category': 'other',
            'subject': 'Question 5',
            'message': 'Should be limited.',
        })
        self.assertEqual(r6.status_code, 429)

    def test_public_feed_hides_email_and_faq_filter(self):
        FAQ.objects.create(question='How do I join?', answer='Fill the Join form.', category='joining', is_published=True)
        FAQ.objects.create(question='Hidden FAQ', answer='Secret', category='other', is_published=False)
        Query.objects.create(
            name='Priya Kapoor',
            email='private_priya@secret.edu',
            category='projects',
            subject='Raw Subject Hidden',
            public_question='Where are the open source repos?',
            message='SECRET_RAW_MESSAGE_SHOULD_NEVER_SHOW',
            public_answer='Check the Projects page!',
            status='answered',
            is_public_requested=True,
            is_public_published=True,
        )
        # Private query forced published=True must NOT appear
        Query.objects.create(
            name='Private Student',
            email='never@secret.edu',
            category='other',
            subject='DO_NOT_SHOW_PRIVATE_QUERY',
            public_question='DO_NOT_SHOW_PRIVATE_QUERY',
            message='PRIVATE_MESSAGE_BODY',
            public_answer='Private answer',
            status='answered',
            is_public_requested=False,
            is_public_published=True,
        )
        resp = self.client.get(reverse('queries:index'), {'faq_q': 'join'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'How do I join?')
        self.assertNotContains(resp, 'Hidden FAQ')
        self.assertContains(resp, 'Asked by Priya')
        self.assertContains(resp, 'Where are the open source repos?')
        self.assertNotContains(resp, 'Raw Subject Hidden')
        self.assertNotContains(resp, 'SECRET_RAW_MESSAGE_SHOULD_NEVER_SHOW')
        self.assertNotContains(resp, 'DO_NOT_SHOW_PRIVATE_QUERY')
        self.assertNotContains(resp, 'PRIVATE_MESSAGE_BODY')
        self.assertNotContains(resp, 'Kapoor')
        self.assertNotContains(resp, 'private_priya@secret.edu')

    def test_permissions_reply_promote_csv_and_digest(self):
        div_other = Division.objects.create(name='Hardware Division', slug='hw-div')
        tm_other_div = TeamMember.objects.create(name='HW Member', slug='hw-member', role='member', division=div_other)

        q_assigned = Query.objects.create(
            name='Asker One', email='asker1@test.edu', category='events',
            subject='Assigned Query', message='Details 1', assigned_to=self.tm_one,
            is_public_requested=True,
        )
        q_unassigned_new = Query.objects.create(
            name='Asker New', email='askernew@test.edu', category='joining',
            subject='Unassigned New Query', message='Details new', status='new',
        )
        q_other_div = Query.objects.create(
            name='Asker Other Div', email='askerother@test.edu', category='projects',
            subject='Other Division Query', message='Details 2', assigned_to=tm_other_div,
            status='in_progress',
            created_at=timezone.now() - timedelta(hours=60),
        )

        # Non-authorized roles get 403 on tab, POST actions, and export
        for role_name in ('division_member', 'content_contributor', 'application_reviewer'):
            if role_name == 'division_member':
                u = self.member_user
            else:
                u = User.objects.create_user(f'u_{role_name}', f'{role_name}@omni.club', 'Pass12345!')
                MemberProfile.objects.create(
                    user=u, role=role_name, division=self.div, must_change_password=False,
                )
            self.client.force_login(u)
            if role_name == 'division_member':
                dash = self.client.get(reverse('accounts:dashboard'))
                self.assertContains(dash, 'Assigned Query')
                self.assertNotContains(dash, 'Other Division Query')
            else:
                # Tab link hidden on portal overview
                ov = self.client.get(f"{reverse('accounts:admin_portal')}?tab=overview")
                self.assertNotContains(ov, '?tab=queries')
            self.assertEqual(self.client.get(f"{reverse('accounts:admin_portal')}?tab=queries").status_code, 403)
            self.assertEqual(self.client.get(f"{reverse('accounts:admin_portal')}?export=queries").status_code, 403)
            self.assertEqual(self.client.post(reverse('accounts:admin_portal'), {
                'action': 'reply_query', 'active_tab': 'queries', 'query_id': q_assigned.id, 'public_answer': 'Nope'
            }).status_code, 403)

        # Division Lead sees own division + unassigned new, gets 403 on other division
        self.client.force_login(self.lead_user)
        tab_resp = self.client.get(f"{reverse('accounts:admin_portal')}?tab=queries")
        self.assertEqual(tab_resp.status_code, 200)
        self.assertContains(tab_resp, 'Assigned Query')
        self.assertContains(tab_resp, 'Unassigned New Query')
        self.assertNotContains(tab_resp, 'Other Division Query')

        # Division Lead cannot edit/reply/promote other division query
        self.assertEqual(self.client.post(reverse('accounts:admin_portal'), {
            'action': 'update_query', 'active_tab': 'queries', 'query_id': q_other_div.id, 'status': 'closed'
        }).status_code, 403)
        self.assertEqual(self.client.post(reverse('accounts:admin_portal'), {
            'action': 'reply_query', 'active_tab': 'queries', 'query_id': q_other_div.id, 'public_answer': 'Hi'
        }).status_code, 403)
        self.assertEqual(self.client.post(reverse('accounts:admin_portal'), {
            'action': 'promote_query_to_faq', 'active_tab': 'queries', 'query_id': q_other_div.id, 'faq_question': 'Gen?'
        }).status_code, 403)

        # Division Lead replies with sanitised public_question & publishes
        mail.outbox.clear()
        reply_resp = self.client.post(reverse('accounts:admin_portal'), {
            'action': 'reply_query',
            'active_tab': 'queries',
            'query_id': q_assigned.id,
            'public_question': 'When does the event start?',
            'public_answer': 'Event starts at 10 AM in Main Auditorium.',
            'is_public_published': 'on',
        }, follow=True)
        self.assertEqual(reply_resp.status_code, 200)
        q_assigned.refresh_from_db()
        self.assertEqual(q_assigned.status, 'answered')
        self.assertTrue(q_assigned.is_public_published)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['asker1@test.edu'])

        # Promote to FAQ
        self.client.post(reverse('accounts:admin_portal'), {
            'action': 'promote_query_to_faq',
            'active_tab': 'queries',
            'query_id': q_assigned.id,
        })
        self.assertTrue(FAQ.objects.filter(question='When does the event start?', is_published=True).exists())

        # Admin cannot promote private query without explicit generic faq_question
        self.client.force_login(self.admin_user)
        q_priv = Query.objects.create(
            name='Priv', email='priv@test.edu', category='other',
            subject='Private Subject XYZ', message='Private body',
            public_answer='Answer text', status='answered', is_public_requested=False,
        )
        self.client.post(reverse('accounts:admin_portal'), {
            'action': 'promote_query_to_faq', 'active_tab': 'queries', 'query_id': q_priv.id,
        })
        self.assertFalse(FAQ.objects.filter(question='Private Subject XYZ').exists())

        # Django admin form blocks publishing when is_public_requested=False
        from .admin import QueryAdminForm
        bad_form = QueryAdminForm(data={
            'name': 'Priv', 'email': 'priv@test.edu', 'category': 'other',
            'subject': 'Sub', 'message': 'Msg', 'status': 'answered',
            'is_public_requested': False, 'is_public_published': True,
            'public_question': 'Sanitised?', 'public_answer': 'Yes',
            'created_at': timezone.now(),
        })
        self.assertFalse(bad_form.is_valid())
        self.assertIn('is_public_published', bad_form.errors)

        # CSV Export for Division Lead excludes other division's query
        self.client.force_login(self.lead_user)
        csv_resp = self.client.get(f"{reverse('accounts:admin_portal')}?export=queries")
        self.assertEqual(csv_resp.status_code, 200)
        csv_text = csv_resp.content.decode('utf-8')
        self.assertIn(q_assigned.reference_id, csv_text)
        self.assertNotIn(q_other_div.reference_id, csv_text)

        # Daily digest emails overdue (>48h) unanswered query
        mail.outbox.clear()
        call_command('send_query_digest')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(q_other_div.reference_id, mail.outbox[0].body)

        # seed_demo creates >= 6 placeholder FAQs
        FAQ.objects.all().delete()
        call_command('seed_demo')
        self.assertGreaterEqual(FAQ.objects.count(), 6)

    def test_spoofed_xff_does_not_bypass_rate_limit_or_share_lockout(self):
        from django.test import RequestFactory
        from core.utils import get_client_ip
        from accounts.models import LoginAttempt
        from accounts.views import is_locked_out

        rf = RequestFactory()
        with override_settings(TRUSTED_PROXY_COUNT=1):
            req = rf.get('/', HTTP_X_FORWARDED_FOR='1.2.3.4, 198.51.100.10')
            self.assertEqual(get_client_ip(req), '198.51.100.10')

            # Spoofing leftmost XFF does NOT bypass query rate limit
            cache.clear()
            for i in range(5):
                r = self.client.post(reverse('queries:index'), {
                    'name': 'Tester', 'email': f'xff{i}@college.edu',
                    'category': 'other', 'subject': f'S{i}', 'message': 'Msg',
                }, HTTP_X_FORWARDED_FOR=f'10.0.0.{i}, 203.0.113.99')
                self.assertEqual(r.status_code, 302)
            r6 = self.client.post(reverse('queries:index'), {
                'name': 'Tester', 'email': 'xff5@college.edu',
                'category': 'other', 'subject': 'S5', 'message': 'Msg',
            }, HTTP_X_FORWARDED_FOR='10.0.0.99, 203.0.113.99')
            self.assertEqual(r6.status_code, 429)

            # Different real IPs do NOT share login lockout bucket
            for _ in range(5):
                LoginAttempt.objects.create(ip_address='203.0.113.1', username='victim', success=False)
            self.assertTrue(is_locked_out('203.0.113.1', 'other_user'))
            self.assertFalse(is_locked_out('203.0.113.2', 'other_user'))

    def test_email_rate_limit_ignores_invalid_submissions(self):
        cache.clear()
        for _ in range(6):
            r = self.client.post(reverse('queries:index'), {
                'name': 'Tester', 'email': 'invalid_count@college.edu',
                'category': '', 'subject': '', 'message': '',
            }, HTTP_X_FORWARDED_FOR=f'203.0.113.{_ + 10}')
            self.assertEqual(r.status_code, 200)
        # Valid submission from same email still succeeds because invalid ones weren't counted
        ok = self.client.post(reverse('queries:index'), {
            'name': 'Tester', 'email': 'invalid_count@college.edu',
            'category': 'other', 'subject': 'Valid now', 'message': 'Working message',
        }, HTTP_X_FORWARDED_FOR='203.0.113.99')
        self.assertEqual(ok.status_code, 302)

    @override_settings(BREVO_WEBHOOK_SECRET='')
    def test_webhook_fails_closed_when_secret_empty(self):
        resp = self.client.post(
            reverse('accounts:brevo_webhook'),
            data='{}',
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 403)
