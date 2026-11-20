import json
import os
import hmac
import hashlib
from datetime import timedelta, date, time
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.core import mail
from django.core.signing import TimestampSigner
from django.core.management import call_command
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User

from core.services import (
    send_templated_email,
    serialize_context,
    deserialize_context,
    deliver_outbox_email,
    ModelNotFoundError,
)
from accounts.models import MemberProfile, ActivityLog, EmailLog, EmailOutbox, EmailSuppression
from applications.models import (
    Application, InterviewSlot, ApplicationStatusChange,
    InterviewFeedback, InterviewTimeRequest
)
from applications.services import (
    change_status,
    release_held_decision,
    revert_held_decision,
)
from applications.emails import (
    send_application_status_email,
    send_interview_invite,
    send_interview_confirmation,
    send_interview_cancellation,
    build_ics_data,
)


class RecruitmentAndEmailSystemV2Tests(TestCase):
    """
    Comprehensive verification of Phases 1 to 6 of the Omnimatrix recruitment and email system.
    """

    def setUp(self):
        if hasattr(mail, 'outbox'):
            mail.outbox.clear()

        # Super Admin user
        self.admin_user = User.objects.create_superuser(
            username='admin_boss',
            email='admin@omnimatrix.club',
            password='Password123!',
        )
        self.admin_profile = MemberProfile.objects.create(
            user=self.admin_user,
            role='super_admin',
            is_active=True,
            must_change_password=False,
        )

        # Core team lead user
        self.lead_user = User.objects.create_user(
            username='core_lead',
            email='lead@omnimatrix.club',
            password='Password123!',
        )
        self.lead_profile = MemberProfile.objects.create(
            user=self.lead_user,
            role='core_team_lead',
            is_active=True,
            must_change_password=False,
        )

        # Application reviewer user
        self.reviewer_user = User.objects.create_user(
            username='tech_reviewer',
            email='reviewer@omnimatrix.club',
            password='Password123!',
        )
        self.reviewer_profile = MemberProfile.objects.create(
            user=self.reviewer_user,
            role='application_reviewer',
            is_active=True,
            must_change_password=False,
        )

        # Standard test applicant
        self.applicant = Application.objects.create(
            name='Rohit Sharma',
            email='rohit@example.com',
            year='2',
            branch='cse',
            why_join='Interested in autonomous robotics and edge AI.',
            status='new',
            email_verified=True,
        )

    # =========================================================================
    # PHASE 1: RELIABLE DELIVERY FOUNDATION
    # =========================================================================

    def test_outbox_context_serialization_and_rehydration(self):
        """Context serialization packs model instances and rehydrates them cleanly."""
        data = {
            'str_key': 'hello',
            'int_key': 42,
            'app': self.applicant,
            'list_vals': [1, self.applicant, 'text'],
        }
        serialized = serialize_context(data)
        self.assertEqual(serialized['app']['__model__'], 'applications.application')
        self.assertEqual(serialized['app']['pk'], self.applicant.pk)

        rehydrated = deserialize_context(serialized)
        self.assertEqual(rehydrated['app'].pk, self.applicant.pk)
        self.assertEqual(rehydrated['app'].name, 'Rohit Sharma')

    def test_outbox_missing_model_cancels_gracefully(self):
        """If a referenced model instance is deleted before delivery, outbox is cancelled without crashing."""
        temp_app = Application.objects.create(
            name='Temporary Candidate',
            email='temp@example.com',
            year='1',
            branch='ece',
            status='new',
        )
        outbox = EmailOutbox.objects.create(
            recipient='temp@example.com',
            subject='Under Review',
            html_template='emails/application_reviewed.html',
            context=serialize_context({'application': temp_app}),
            email_type='application_status',
            dedup_key='test_missing_model_123',
            status='pending',
        )
        # Delete the candidate instance before delivery
        temp_app.delete()

        delivered = deliver_outbox_email(outbox)
        self.assertFalse(delivered)
        outbox.refresh_from_db()
        self.assertEqual(outbox.status, 'cancelled')
        self.assertIn("Referenced model", outbox.last_error)

    def test_deduplication_key_prevents_duplicate_enqueue(self):
        """Duplicate dedup_key prevents queueing duplicate outbox entries."""
        key = f"unique_test_key_{int(timezone.now().timestamp())}"
        res1 = send_templated_email(
            recipient=self.applicant.email,
            subject='First Subject',
            html_template='emails/application_reviewed.html',
            context={'application': self.applicant},
            email_type='application_status',
            dedup_key=key,
            async_send=True,
        )
        self.assertEqual(res1, 'queued')

        res2 = send_templated_email(
            recipient=self.applicant.email,
            subject='Second Subject',
            html_template='emails/application_reviewed.html',
            context={'application': self.applicant},
            email_type='application_status',
            dedup_key=key,
            async_send=True,
        )
        self.assertEqual(res2, 'skipped_duplicate')

    def test_suppressed_email_skipped_for_non_essential(self):
        """Non-essential emails are skipped if recipient is in EmailSuppression."""
        EmailSuppression.objects.create(email=self.applicant.email, reason='user_opt_out')
        res = send_templated_email(
            recipient=self.applicant.email,
            subject='Club Hackathon Announcement',
            html_template='emails/application_reviewed.html',
            context={'application': self.applicant},
            email_type='event_announcement',
            dedup_key='event_ann_123',
        )
        self.assertEqual(res, 'skipped_unsubscribed')

    # =========================================================================
    # PHASE 2: APPLICATION MODEL & STATUS TRANSITIONS
    # =========================================================================

    def test_change_status_creates_audit_log_and_history(self):
        """change_status records ApplicationStatusChange and ActivityLog entries."""
        res = change_status(
            application=self.applicant,
            new_status='reviewed',
            user=self.reviewer_user,
            source='portal',
            send_email=False,
        )
        self.assertEqual(res['status'], 'reviewed')
        self.applicant.refresh_from_db()
        self.assertEqual(self.applicant.status, 'reviewed')

        # Check ApplicationStatusChange record
        history = ApplicationStatusChange.objects.filter(application=self.applicant).first()
        self.assertIsNotNone(history)
        self.assertEqual(history.old_status, 'new')
        self.assertEqual(history.new_status, 'reviewed')
        self.assertEqual(history.changed_by, self.reviewer_user)

        # Check ActivityLog
        activity = ActivityLog.objects.filter(action='status_change', object_id=str(self.applicant.id)).first()
        self.assertIsNotNone(activity)
        self.assertEqual(activity.user, self.reviewer_user)

    def test_change_status_invalid_choice_raises_value_error(self):
        """Passing an invalid status choice to change_status raises ValueError."""
        with self.assertRaises(ValueError):
            change_status(
                application=self.applicant,
                new_status='super_accepted',
                user=self.admin_user,
            )

    # =========================================================================
    # PHASE 3: EMAIL LAYER, TEMPLATES, ICS & WEBHOOKS
    # =========================================================================

    def test_ics_generation_utc_and_crlf(self):
        """build_ics_data generates valid RFC 5545 format with UTC timestamps and CRLF endings."""
        now = timezone.now()
        slot = InterviewSlot.objects.create(
            reviewer=self.reviewer_profile,
            start_time=now + timedelta(days=3),
            end_time=now + timedelta(days=3, minutes=30),
            location_or_link='https://meet.google.com/test-room',
            is_booked=True,
            application=self.applicant,
        )
        ics_text = build_ics_data(slot, self.applicant)
        self.assertTrue(ics_text.endswith("\r\n"))
        self.assertIn("BEGIN:VCALENDAR\r\n", ics_text)
        self.assertIn("METHOD:REQUEST\r\n", ics_text)
        self.assertIn("STATUS:CONFIRMED\r\n", ics_text)
        self.assertIn("Z\r\n", ics_text)  # UTC indicator

    @override_settings(BREVO_WEBHOOK_SECRET='test_brevo_secret_987')
    def test_brevo_webhook_hard_bounce_handling(self):
        """Brevo webhook processes hard bounce event and updates application status."""
        self.applicant.email_status = 'ok'
        self.applicant.save()

        payload = {
            'event': 'hard_bounce',
            'email': self.applicant.email,
            'reason': 'Mailbox does not exist',
            'message-id': '<msg-12345@smtp.brevo.com>',
        }

        url = reverse('accounts:brevo_webhook')
        resp = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_BREVO_WEBHOOK_SECRET='test_brevo_secret_987',
        )
        self.assertEqual(resp.status_code, 200)

        self.applicant.refresh_from_db()
        self.assertEqual(self.applicant.email_status, 'bounced')

        log = EmailLog.objects.filter(recipient=self.applicant.email, bounce_type='hard').first()
        self.assertIsNotNone(log)

    @override_settings(BREVO_WEBHOOK_SECRET='test_brevo_secret_987')
    def test_brevo_webhook_invalid_signature_rejected(self):
        """Webhook with missing or invalid secret returns 403 Forbidden."""
        payload = {'event': 'delivered', 'email': 'test@example.com'}
        url = reverse('accounts:brevo_webhook')
        resp = self.client.post(
            url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_BREVO_WEBHOOK_SECRET='wrong_secret',
        )
        self.assertEqual(resp.status_code, 403)

    # =========================================================================
    # PHASE 4: DECISION HOLDS & BULK ACTIONS
    # =========================================================================

    @override_settings(DECISION_HOLD_REQUIRED=True)
    def test_decision_holds_mask_status_from_applicant(self):
        """When DECISION_HOLD_REQUIRED is True, decision is held and booking view masks it."""
        self.applicant.status = 'shortlisted'
        self.applicant.save()

        # Reviewer proposes accepted decision
        res = change_status(
            application=self.applicant,
            new_status='accepted',
            user=self.reviewer_user,
            source='portal',
            send_email=True,
        )
        self.assertTrue(res['held'])
        self.applicant.refresh_from_db()
        self.assertEqual(self.applicant.decision_state, 'held')
        self.assertEqual(self.applicant.status, 'accepted')
        self.assertEqual(self.applicant.status_before_hold, 'shortlisted')

        # No email was dispatched while held
        self.assertEqual(len(mail.outbox), 0)

        # Candidate accessing booking link sees shortlisted view (status_before_hold)
        signer = TimestampSigner()
        token = signer.sign(str(self.applicant.id))
        resp = self.client.get(reverse('applications:book_interview', kwargs={'token': token}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'INTERVIEW SLOT')

        # Core Lead releases decision
        release_res = release_held_decision(self.applicant, released_by=self.lead_user)
        self.assertEqual(release_res['email_result'], 'queued')
        self.applicant.refresh_from_db()
        self.assertEqual(self.applicant.decision_state, 'released')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Welcome to Omnimatrix", mail.outbox[0].subject)

    # =========================================================================
    # PHASE 5: INTERVIEW CONFLICTS & ALTERNATIVE TIME REQUESTS
    # =========================================================================

    def test_interview_slot_overlap_validation_in_clean(self):
        """InterviewSlot.clean() prevents creating overlapping slots for the same reviewer."""
        now = timezone.now()
        slot1 = InterviewSlot.objects.create(
            reviewer=self.reviewer_profile,
            start_time=now + timedelta(days=2, hours=10),
            end_time=now + timedelta(days=2, hours=11),
            location_or_link='Room A',
        )

        overlapping_slot = InterviewSlot(
            reviewer=self.reviewer_profile,
            start_time=now + timedelta(days=2, hours=10, minutes=30),
            end_time=now + timedelta(days=2, hours=11, minutes=30),
            location_or_link='Room B',
        )
        with self.assertRaises(ValidationError):
            overlapping_slot.clean()

    @override_settings(REQUIRE_2FA_FOR_ADMINS=False)
    def test_time_request_flow_and_resolution(self):
        """Applicants can request alternative interview times and staff can mark them resolved."""
        self.applicant.status = 'shortlisted'
        self.applicant.save()

        signer = TimestampSigner()
        token = signer.sign(str(self.applicant.id))
        booking_url = reverse('applications:book_interview', kwargs={'token': token})

        # Candidate submits alternative time request
        resp = self.client.post(booking_url, {
            'action': 'request_time',
            'message': 'I have exams during all available slots. Available Friday afternoon.',
        }, follow=True)
        self.assertEqual(resp.status_code, 200)

        req = InterviewTimeRequest.objects.filter(application=self.applicant, resolved=False).first()
        self.assertIsNotNone(req)
        self.assertIn("Available Friday afternoon", req.message)

        # Reviewer resolves it in the portal
        self.client.force_login(self.reviewer_user)
        portal_url = reverse('accounts:admin_portal')
        res_post = self.client.post(portal_url, {
            'action': 'resolve_time_request',
            'request_id': req.id,
            'active_tab': 'interviews',
        }, follow=True)
        self.assertEqual(res_post.status_code, 200)
        req.refresh_from_db()
        self.assertTrue(req.resolved)

    # =========================================================================
    # PHASE 6: RETENTION ANONYMIZATION, HEALTH & CSV ESCAPING
    # =========================================================================

    def test_anonymize_old_applications_cli(self):
        """anonymize_old_applications anonymizes candidate PII after retention days."""
        old_date = timezone.now() - timedelta(days=400)
        old_app = Application.objects.create(
            name='Vikram Seth',
            email='vikram@sensitive.com',
            year='4',
            branch='cse',
            why_join='Confidential statement.',
            status='rejected',
        )
        Application.objects.filter(id=old_app.id).update(submitted_at=old_date, status_changed_at=old_date)

        # Dry run does not alter database
        call_command('anonymize_old_applications', days=365)
        old_app.refresh_from_db()
        self.assertEqual(old_app.name, 'Vikram Seth')

        # Apply anonymizes record
        call_command('anonymize_old_applications', days=365, apply=True)
        old_app.refresh_from_db()
        self.assertIn('(Anonymized)', old_app.name)
        self.assertEqual(old_app.email, '')
        self.assertIn('[Anonymized]', old_app.why_join)
        self.assertIsNotNone(old_app.anonymized_at)

    @override_settings(REQUIRE_2FA_FOR_ADMINS=False)
    def test_csv_export_injection_escaping(self):
        """CSV cell sanitizer prepends single quote to cells starting with formula characters."""
        dangerous_app = Application.objects.create(
            name='=cmd|"/C calc"!A0',
            email='exploit@example.com',
            year='1',
            branch='cse',
            why_join='+SUM(1,2)',
            status='new',
        )
        self.client.force_login(self.lead_user)
        portal_url = reverse('accounts:admin_portal')
        resp = self.client.get(portal_url, {'export': 'applications'})
        self.assertEqual(resp.status_code, 200)

        content = resp.content.decode('utf-8')
        # Expect formula characters to be safely escaped with single quote
        self.assertIn("'=cmd|", content)
        self.assertIn("'+SUM(1,2)", content)
