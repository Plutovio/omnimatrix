from django.test import TestCase, Client
from django.urls import reverse
from .models import CommunityUpdate, Division, TeamMember, AboutOmnimatrix


class CommunityViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.active_update = CommunityUpdate.objects.create(
            title='Major Milestone Achieved',
            slug='major-milestone',
            update_type='announcement',
            content='We reached 100 club members!',
            is_active=True,
        )
        self.inactive_update = CommunityUpdate.objects.create(
            title='Draft Private Announcement',
            slug='draft-announcement',
            update_type='announcement',
            content='Internal notes only.',
            is_active=False,
        )

    def test_update_detail_active(self):
        """Active community update renders successfully."""
        url = reverse('community:update_detail', kwargs={'slug': self.active_update.slug})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Major Milestone Achieved')
        self.assertContains(response, 'We reached 100 club members!')

    def test_update_detail_inactive_returns_404(self):
        """Inactive community updates must return 404 to protect unpublished updates."""
        url = reverse('community:update_detail', kwargs={'slug': self.inactive_update.slug})
        response = self.client.get(url)
        self.assertEqual(response.status_code, 404)

    def test_community_page_renders_only_active_updates(self):
        """Community index page includes active updates and excludes inactive ones."""
        url = reverse('community:community')
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Major Milestone Achieved')
        self.assertNotContains(response, 'Draft Private Announcement')
