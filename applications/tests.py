from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from django.core.signing import TimestampSigner, SignatureExpired
from django.core import mail
from django.core.management import call_command
from datetime import timedelta
from unittest.mock import patch
import smtplib

from .models import Application, InterviewSlot
from accounts.models import MemberProfile, EmailLog
from community.models import Division
from django.contrib.auth.models import User
from .admin import ApplicationAdmin
from django.contrib.admin.sites import AdminSite


class ApplicationAndInterviewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='reviewer_test', password='TestPassword123')
        self.profile = MemberProfile.objects.create(user=self.user, role='core_team_lead', must_change_password=False)

        self.app = Application.objects.create(
            name='Rohit Sharma',
            email='rohit@test.com',
            year='2',
            branch='cse',
            why_join='I love robotics and computer vision.',
            skills='python, ros',
            skill_levels={'python': 'Advanced', 'ros': 'Beginner'},
            status='shortlisted',
        )

        now = timezone.now()
        self.slot1 = InterviewSlot.objects.create(
            reviewer=self.profile,
            start_time=now + timedelta(days=2, hours=10),
            end_time=now + timedelta(days=2, hours=10, minutes=30),
            location_or_link='https://meet.google.com/test-slot-1',
            is_booked=False,
        )
        self.slot2 = InterviewSlot.objects.create(
            reviewer=self.profile,
            start_time=now + timedelta(days=2, hours=11),
            end_time=now + timedelta(days=2, hours=11, minutes=30),
            location_or_link='https://meet.google.com/test-slot-2',
            is_booked=False,
        )

    def test_apply_submission_with_skill_levels(self):
        """Test public application submission with comfort levels per skill."""
        response = self.client.post(reverse('applications:apply'), {
            'name': 'Aarav Patel',
            'email': 'aarav@test.com',
            'year': '1',
            'branch': 'ece',
            'why_join': 'Passionate about autonomous drones.',
            'skills': ['python', 'robotics'],
            'level_python': 'Advanced',
            'level_robotics': 'Intermediate',
            'website': '',  # Honeypot empty
            'consent': True,
        })
        self.assertEqual(response.status_code, 302)
        created_app = Application.objects.filter(email='aarav@test.com').first()
        self.assertIsNotNone(created_app)
        self.assertEqual(created_app.skill_levels.get('python'), 'Advanced')
        self.assertEqual(created_app.skill_levels.get('robotics'), 'Intermediate')

    def test_apply_honeypot_spam_trap(self):
        """Bots filling the hidden website honeypot must be silently rejected."""
        response = self.client.post(reverse('applications:apply'), {
            'name': 'Bot Spammer',
            'email': 'bot@spam.com',
            'year': '1',
            'branch': 'cse',
            'why_join': 'Spam spam spam',
            'website': 'https://spam-link.ru',  # Honeypot filled!
        })
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Application.objects.filter(email='bot@spam.com').exists())

    def test_signed_token_booking_page_renders_first_name_only(self):
        """Signed expiring token allows access and privacy protects applicant surname."""
        signer = TimestampSigner()
        token = signer.sign(str(self.app.id))

        url = reverse('applications:book_interview', kwargs={'token': token})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        # Should render candidate first name
        self.assertContains(response, 'Rohit')
        # Available slots must be visible
        self.assertContains(response, 'test-slot-1')

    def test_expired_token_handling(self):
        """Expired signed token renders graceful interview_expired page."""
        signer = TimestampSigner()
        token = signer.sign(str(self.app.id))

        url = reverse('applications:book_interview', kwargs={'token': token})
        with patch.object(TimestampSigner, 'unsign', side_effect=SignatureExpired('Token expired')):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, 'applications/interview_expired.html')

    def test_interview_slot_booking_and_conflict_prevention(self):
        """Booking a slot marks it booked and associates it with applicant."""
        signer = TimestampSigner()
        token = signer.sign(str(self.app.id))

        url = reverse('applications:book_interview', kwargs={'token': token})
        response = self.client.post(url, {
            'action': 'book',
            'slot_id': self.slot1.id,
        })
        self.assertEqual(response.status_code, 302)

        self.slot1.refresh_from_db()
        self.assertTrue(self.slot1.is_booked)
        self.assertEqual(self.slot1.application, self.app)

        # Another applicant attempting to book the SAME slot must fail
        other_app = Application.objects.create(
            name='Kavita Krishnan',
            email='kavita@test.com',
            year='3',
            branch='it',
            why_join='AI testing.',
            status='shortlisted',
        )
        other_token = signer.sign(str(other_app.id))
        other_url = reverse('applications:book_interview', kwargs={'token': other_token})
        conflict_response = self.client.post(other_url, {
            'action': 'book',
            'slot_id': self.slot1.id,
        })
        self.assertEqual(conflict_response.status_code, 302)
        # slot1 remains booked by Rohit
        self.slot1.refresh_from_db()
        self.assertEqual(self.slot1.application, self.app)

    def test_interview_slot_reschedule_and_cancel(self):
        """Candidate can cancel or reschedule an existing booking."""
        signer = TimestampSigner()
        token = signer.sign(str(self.app.id))
        url = reverse('applications:book_interview', kwargs={'token': token})

        # Book slot1
        self.client.post(url, {'action': 'book', 'slot_id': self.slot1.id})
        self.slot1.refresh_from_db()
        self.assertTrue(self.slot1.is_booked)

        # Cancel slot1
        self.client.post(url, {'action': 'cancel', 'slot_id': self.slot1.id})
        self.slot1.refresh_from_db()
        self.assertFalse(self.slot1.is_booked)
        self.assertIsNone(self.slot1.application)

        # Re-book slot2
        self.client.post(url, {'action': 'book', 'slot_id': self.slot2.id})
        self.slot2.refresh_from_db()
        self.assertTrue(self.slot2.is_booked)
        self.assertEqual(self.slot2.application, self.app)

    def test_download_ics_calendar_invite(self):
        """Candidate can download RFC-compliant iCalendar file for booked slot."""
        self.slot1.is_booked = True
        self.slot1.application = self.app
        self.slot1.save()

        signer = TimestampSigner()
        token = signer.sign(str(self.app.id))
        url = reverse('applications:download_ics', kwargs={'token': token})

        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/calendar; charset=utf-8')
        content = response.content.decode('utf-8')
        self.assertIn('BEGIN:VCALENDAR', content)
        self.assertIn(f'SUMMARY:Omnimatrix Candidate Interview ({self.app.name})', content)
        self.assertIn('END:VCALENDAR', content)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class ApplicantEmailSystemTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.reviewer_user = User.objects.create_superuser(
            username='reviewer_lead',
            email='lead_reviewer@omnimatrix.club',
            password='AdminPassword123'
        )
        self.reviewer_profile = MemberProfile.objects.create(
            user=self.reviewer_user,
            role='super_admin',
            must_change_password=False
        )
        self.division = Division.objects.create(name='Autonomous Robotics', slug='robotics')

        self.candidate = Application.objects.create(
            name='Devika Sen',
            email='devika@example.com',
            year='2',
            branch='cse',
            why_join='Interested in autonomous path planning and perception.',
            notes='INTERNAL_NOTE: Candidate has high potential in ROS2.',
            status='new',
        )

        now = timezone.now()
        self.slot1 = InterviewSlot.objects.create(
            reviewer=self.reviewer_profile,
            start_time=now + timedelta(days=2, hours=10),
            end_time=now + timedelta(days=2, hours=10, minutes=30),
            location_or_link='https://meet.google.com/test-room-1',
            is_booked=False,
        )
        self.slot2 = InterviewSlot.objects.create(
            reviewer=self.reviewer_profile,
            start_time=now + timedelta(days=2, hours=11),
            end_time=now + timedelta(days=2, hours=11, minutes=30),
            location_or_link='https://meet.google.com/test-room-2',
            is_booked=False,
        )
        mail.outbox.clear()

    def test_portal_rejection_email_sent_and_suppressed_when_unchecked(self):
        """Portal sends rejection email when status changes to rejected, and skips when send_email=False."""
        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')

        # 1. Update to rejected with send_email=true
        response = self.client.post(portal_url, {
            'action': 'update_application_status',
            'application_id': self.candidate.id,
            'status': 'rejected',
            'send_email': 'true',
            'active_tab': 'applications',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Your Omnimatrix application: update")
        self.assertIn("Devika", mail.outbox[0].body)
        self.assertNotIn("INTERNAL_NOTE", mail.outbox[0].body)

        # 2. Update another candidate to rejected with send_email=false (suppressed)
        cand2 = Application.objects.create(
            name='Karan Gupta',
            email='karan@example.com',
            year='1',
            branch='ece',
            status='new',
        )
        response2 = self.client.post(portal_url, {
            'action': 'update_application_status',
            'application_id': cand2.id,
            'status': 'rejected',
            'send_email': 'false',
            'active_tab': 'applications',
        }, follow=True)
        self.assertEqual(response2.status_code, 200)
        # Outbox should still only have 1 email from previous send
        self.assertEqual(len(mail.outbox), 1)

    def test_portal_shortlist_includes_usable_booking_link(self):
        """Shortlisting from portal sends invite with a link accepted by book_interview."""
        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')

        response = self.client.post(portal_url, {
            'action': 'update_application_status',
            'application_id': self.candidate.id,
            'status': 'shortlisted',
            'send_email': 'true',
            'active_tab': 'applications',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "You're shortlisted for Omnimatrix: pick your interview slot")

        email_body = mail.outbox[0].body
        self.assertIn("/apply/interview/book/", email_body)

        # Extract token from the booking URL in email body
        import re
        match = re.search(r'/apply/interview/book/([^/\s]+)/', email_body)
        self.assertIsNotNone(match)
        token = match.group(1)

        # Visit the booking link
        booking_url = reverse('applications:book_interview', kwargs={'token': token})
        resp = self.client.get(booking_url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Devika')

    def test_no_double_send_across_portal_and_django_admin(self):
        """Updating status to same value from portal and Django Admin does not double send."""
        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')

        # Send from portal
        self.client.post(portal_url, {
            'action': 'update_application_status',
            'application_id': self.candidate.id,
            'status': 'shortlisted',
            'send_email': 'true',
            'active_tab': 'applications',
        })
        self.assertEqual(len(mail.outbox), 1)

        # Save again via Django Admin save_model
        admin_site = AdminSite()
        app_admin = ApplicationAdmin(Application, admin_site)
        self.candidate.refresh_from_db()
        app_admin.save_model(None, self.candidate, None, change=True)

        self.assertEqual(len(mail.outbox), 1)

    def test_status_flip_a_b_a_sends_all_three_emails(self):
        """A status that flips accepted -> rejected -> accepted sends three emails."""
        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')

        # 1. Accepted
        self.client.post(portal_url, {
            'action': 'update_application_status',
            'application_id': self.candidate.id,
            'status': 'accepted',
            'send_email': 'true',
            'active_tab': 'applications',
        })
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "Welcome to Omnimatrix 🎉")

        # 2. Rejected
        self.candidate.refresh_from_db()
        self.client.post(portal_url, {
            'action': 'update_application_status',
            'application_id': self.candidate.id,
            'status': 'rejected',
            'send_email': 'true',
            'active_tab': 'applications',
        })
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[1].subject, "Your Omnimatrix application: update")

        # 3. Accepted again
        self.candidate.refresh_from_db()
        self.client.post(portal_url, {
            'action': 'update_application_status',
            'application_id': self.candidate.id,
            'status': 'accepted',
            'send_email': 'true',
            'active_tab': 'applications',
        })
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual(mail.outbox[2].subject, "Welcome to Omnimatrix 🎉")

    def test_slot_booking_reschedule_cancel_workflow(self):
        """Booking, rescheduling and cancelling send candidate confirmation (with ICS) and reviewer alerts."""
        self.candidate.status = 'shortlisted'
        self.candidate.save()
        signer = TimestampSigner()
        token = signer.sign(str(self.candidate.id))
        booking_url = reverse('applications:book_interview', kwargs={'token': token})

        # 1. Candidate books slot1
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(booking_url, {'action': 'book', 'slot_id': self.slot1.id})
        # Expect 2 emails: 1 to candidate, 1 to reviewer
        self.assertEqual(len(mail.outbox), 2)
        candidate_msg = next(m for m in mail.outbox if 'devika@example.com' in m.to)
        reviewer_msg = next(m for m in mail.outbox if 'lead_reviewer@omnimatrix.club' in m.to)

        self.assertIn("Interview Confirmed", candidate_msg.subject)
        self.assertIn("Interview Booked", reviewer_msg.subject)
        # Check .ics attachment
        self.assertEqual(len(candidate_msg.attachments), 1)
        self.assertEqual(candidate_msg.attachments[0][0], "omnimatrix-interview.ics")
        self.assertEqual(candidate_msg.attachments[0][2], "text/calendar")
        self.assertIn("BEGIN:VCALENDAR", candidate_msg.attachments[0][1])

        mail.outbox.clear()

        # 2. Candidate reschedules to slot2
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(booking_url, {'action': 'book', 'slot_id': self.slot2.id})
        self.assertEqual(len(mail.outbox), 2)
        candidate_resched = next(m for m in mail.outbox if 'devika@example.com' in m.to)
        self.assertIn("Rescheduled", candidate_resched.subject)

        mail.outbox.clear()

        # 3. Candidate cancels slot2
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(booking_url, {'action': 'cancel', 'slot_id': self.slot2.id})
        self.assertEqual(len(mail.outbox), 2)
        cancel_msg = next(m for m in mail.outbox if 'devika@example.com' in m.to)
        self.assertIn("Cancelled", cancel_msg.subject)

    def test_staff_unbooking_and_deleting_slot_emails_candidate(self):
        """Staff unbooking or deleting a booked slot notifies the candidate with rebooking link."""
        self.slot1.is_booked = True
        self.slot1.application = self.candidate
        self.candidate.status = 'shortlisted'
        self.candidate.save()
        self.slot1.save()

        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')

        # 1. Staff unbooks slot
        self.client.post(portal_url, {
            'action': 'unbook_interview_slot',
            'slot_id': self.slot1.id,
            'active_tab': 'interviews',
        })
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.candidate.email])
        self.assertIn("Cancelled", mail.outbox[0].subject)
        self.assertIn("/apply/interview/book/", mail.outbox[0].body)

        mail.outbox.clear()

        # 2. Re-book and delete slot
        self.slot2.is_booked = True
        self.slot2.application = self.candidate
        self.slot2.save()

        self.client.post(portal_url, {
            'action': 'delete_interview_slot',
            'slot_id': self.slot2.id,
            'active_tab': 'interviews',
        })
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.candidate.email])
        self.assertIn("Cancelled", mail.outbox[0].subject)

    def test_blank_applicant_email_skipped_with_warning(self):
        """No email sent when candidate has blank email; portal reports warning."""
        no_email_cand = Application.objects.create(
            name='Silent Candidate',
            email='',
            year='1',
            branch='cse',
            status='new',
        )
        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')

        response = self.client.post(portal_url, {
            'action': 'update_application_status',
            'application_id': no_email_cand.id,
            'status': 'accepted',
            'send_email': 'true',
            'active_tab': 'applications',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertContains(response, 'Warning: No email on file')

    def test_internal_notes_never_in_candidate_emails(self):
        """Internal notes never leak to candidate email bodies across any status."""
        self.candidate.notes = "TOP_SECRET_INTERNAL_OBSERVATION_54321"
        self.candidate.save()

        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')

        for st in ['shortlisted', 'accepted', 'rejected', 'reviewed']:
            mail.outbox.clear()
            self.client.post(portal_url, {
                'action': 'update_application_status',
                'application_id': self.candidate.id,
                'status': st,
                'send_email': 'true',
                'active_tab': 'applications',
            })
            self.candidate.refresh_from_db()
            self.assertEqual(len(mail.outbox), 1)
            msg = mail.outbox[0]
            self.assertNotIn("TOP_SECRET_INTERNAL_OBSERVATION_54321", msg.body)
            for alt in getattr(msg, 'alternatives', []):
                self.assertNotIn("TOP_SECRET_INTERNAL_OBSERVATION_54321", alt[0])

    def test_smtp_failure_non_breaking_and_retry_action(self):
        """SMTP send failure does not crash view, logs failed row, and allows retry."""
        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')

        # Mock send to raise exception
        with patch('django.core.mail.EmailMultiAlternatives.send', side_effect=smtplib.SMTPException("SMTP Server Unreachable")):
            response = self.client.post(portal_url, {
                'action': 'update_application_status',
                'application_id': self.candidate.id,
                'status': 'accepted',
                'send_email': 'true',
                'active_tab': 'applications',
            }, follow=True)
            # View completed gracefully
            self.assertEqual(response.status_code, 200)

        # A failed EmailLog entry was recorded
        failed_log = EmailLog.objects.filter(status='failed', recipient=self.candidate.email).first()
        self.assertIsNotNone(failed_log)
        self.assertIn("SMTP Server Unreachable", failed_log.error_message)

        # Test retry action without mock
        retry_resp = self.client.post(portal_url, {
            'action': 'retry_failed_email',
            'log_id': failed_log.id,
            'active_tab': 'overview',
        }, follow=True)
        self.assertEqual(retry_resp.status_code, 200)
        failed_log.refresh_from_db()
        self.assertEqual(failed_log.status, 'sent')
        self.assertEqual(len(mail.outbox), 1)

    def test_interview_reminders_command_idempotency(self):
        """send_interview_reminders command sends once per slot window even if run repeatedly."""
        now = timezone.now()
        reminder_slot = InterviewSlot.objects.create(
            reviewer=self.reviewer_profile,
            start_time=now + timedelta(hours=24),  # Exactly in the 24h window
            end_time=now + timedelta(hours=24, minutes=30),
            location_or_link='https://meet.google.com/reminder-test',
            is_booked=True,
            application=self.candidate,
        )

        call_command('send_interview_reminders')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Reminder", mail.outbox[0].subject)

        # Run command second time - dedup should prevent sending again
        call_command('send_interview_reminders')
        self.assertEqual(len(mail.outbox), 1)

