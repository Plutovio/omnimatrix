from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from core.management.commands.seed_data import Command as SeedCommand
from projects.models import Project
from community.models import TeamMember, Division
from accounts.models import MemberProfile


class SeedDataManagementTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.super_user = User.objects.create_superuser(
            username='admin_test',
            email='admin@test.com',
            password='AdminPassword123'
        )
        MemberProfile.objects.create(
            user=self.super_user,
            role='super_admin',
            must_change_password=False
        )

    def test_management_command_seed_and_delete(self):
        cmd = SeedCommand()

        # Seed everything
        cmd.seed_all()
        self.assertGreater(Project.objects.count(), 0)
        self.assertGreater(TeamMember.objects.count(), 0)
        self.assertGreater(Division.objects.count(), 0)

        # Delete without members
        cmd.delete_seed_data(include_members=False)
        self.assertEqual(Project.objects.count(), 0)
        self.assertGreater(TeamMember.objects.count(), 0)

        # Delete with members
        cmd.delete_seed_data(include_members=True)
        self.assertEqual(Project.objects.count(), 0)
        self.assertEqual(TeamMember.objects.count(), 0)
        self.assertEqual(Division.objects.count(), 0)
        # Superuser remains safe
        self.assertTrue(User.objects.filter(username='admin_test').exists())

    def test_admin_portal_seed_actions(self):
        self.client.force_login(self.super_user)
        portal_url = reverse('accounts:admin_portal')

        # Trigger seed all via admin portal POST
        response = self.client.post(portal_url, {
            'action': 'seed_all_data',
            'active_tab': 'site_config',
        })
        self.assertEqual(response.status_code, 302)
        self.assertGreater(Project.objects.count(), 0)
        self.assertGreater(TeamMember.objects.count(), 0)

        # Trigger delete seed data including members via admin portal POST
        response = self.client.post(portal_url, {
            'action': 'delete_seed_data',
            'include_members': 'on',
            'active_tab': 'site_config',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Project.objects.count(), 0)
        self.assertEqual(TeamMember.objects.count(), 0)

    def test_assign_roles_and_site_access_to_team_member(self):
        self.client.force_login(self.super_user)
        portal_url = reverse('accounts:admin_portal')

        division = Division.objects.create(name='AI Division', slug='ai-division')
        member = TeamMember.objects.create(
            name='Test Engineer',
            slug='test-engineer',
            role='member',
            division=division,
            year_joined=2026
        )

        # Grant site access with role core_team_lead and set credentials
        response = self.client.post(portal_url, {
            'action': 'update_member_access',
            'member_id': member.id,
            'club_role': 'lead',
            'role_title': 'Lead AI Engineer',
            'division_id': division.id,
            'has_portal_access': 'on',
            'portal_role': 'core_team_lead',
            'username': 'testengineer',
            'password': 'CustomPassword@123',
            'active_tab': 'team',
        })
        self.assertEqual(response.status_code, 302)

        member.refresh_from_db()
        self.assertEqual(member.role, 'lead')
        self.assertEqual(member.role_title, 'Lead AI Engineer')

        # Verify created User and MemberProfile
        user = User.objects.get(username='testengineer')
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password('CustomPassword@123'))

        profile = MemberProfile.objects.get(user=user)
        self.assertEqual(profile.team_member, member)
        self.assertEqual(profile.role, 'core_team_lead')
        self.assertEqual(profile.division, division)

        # Now test disabling site access
        response = self.client.post(portal_url, {
            'action': 'update_member_access',
            'member_id': member.id,
            'club_role': 'lead',
            'role_title': 'Lead AI Engineer',
            'division_id': division.id,
            'active_tab': 'team',
        })
        self.assertEqual(response.status_code, 302)

        user.refresh_from_db()
        profile.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertFalse(profile.is_active)


class AuthSecurityAndAccessTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='contributor_user',
            email='contributor@test.com',
            password='ValidPassword123'
        )
        self.profile = MemberProfile.objects.create(
            user=self.user,
            role='content_contributor',
            must_change_password=False
        )

    def test_login_failure_displays_message(self):
        """Failed login displays error flash message."""
        login_url = reverse('accounts:login')
        response = self.client.post(login_url, {
            'username': 'contributor_user',
            'password': 'WrongPassword!',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username or password')

    def test_login_open_redirect_prevention(self):
        """Malicious external next parameter redirects safely to default redirect URL."""
        login_url = reverse('accounts:login') + '?next=https://attacker.com/malicious'
        response = self.client.post(login_url, {
            'username': 'contributor_user',
            'password': 'ValidPassword123',
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, '/dashboard/')

        # Protocol-relative url check
        login_url_rel = reverse('accounts:login') + '?next=//attacker.com/phishing'
        response_rel = self.client.post(login_url_rel, {
            'username': 'contributor_user',
            'password': 'ValidPassword123',
        })
        self.assertEqual(response_rel.status_code, 302)
        self.assertEqual(response_rel.url, '/dashboard/')

    def test_portal_role_permissions_content_contributor_restricted(self):
        """Content contributor cannot delete events or export applications CSV."""
        self.client.force_login(self.user)
        portal_url = reverse('accounts:admin_portal')

        # Attempt to delete event
        response = self.client.post(portal_url, {
            'action': 'delete_event',
            'event_id': 999,
            'active_tab': 'events',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Permission denied: Your role does not allow this action (delete_event)')

        # Attempt to export applications CSV
        response_csv = self.client.get(portal_url, {'export': 'applications'}, follow=True)
        self.assertEqual(response_csv.status_code, 200)
        self.assertContains(response_csv, 'Permission denied: You do not have permission to export applicant data')


