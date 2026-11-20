from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from datetime import date, timedelta

from .models import Event, EventType, Competition, CompetitionTeamMember, EventRegistration
from community.models import Division, TeamMember


class EventAndCompetitionTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.etype = EventType.objects.create(name='Hackathon', slug='hackathon')
        self.division = Division.objects.create(name='Robotics', slug='robotics')

        self.member1 = TeamMember.objects.create(name='Rohan Mehta', slug='rohan-mehta', role='lead')
        self.member2 = TeamMember.objects.create(name='Vivek Kumar', slug='vivek-kumar', role='member')

        # Event with max capacity = 2, waitlist enabled
        self.event_waitlist = Event.objects.create(
            name='Autonomous Systems Sprint',
            slug='autonomous-systems-sprint',
            event_type=self.etype,
            date=date.today() + timedelta(days=14),
            location='Campus Lab',
            description='Intensive build sprint.',
            registration_open=True,
            max_capacity=2,
            allow_waitlist=True,
        )

        # Event with max capacity = 1, waitlist disabled
        self.event_no_waitlist = Event.objects.create(
            name='Exclusive VIP Robotics Workshop',
            slug='vip-robotics-workshop',
            event_type=self.etype,
            date=date.today() + timedelta(days=20),
            location='Boardroom',
            description='Limited seating workshop.',
            registration_open=True,
            max_capacity=1,
            allow_waitlist=False,
        )

    def test_event_registration_and_waitlist(self):
        """Applicants beyond max capacity are assigned waitlisted status when allow_waitlist=True."""
        url = reverse('events:detail', kwargs={'slug': self.event_waitlist.slug})

        # Register 1st person -> Confirmed
        self.client.post(url, {
            'name': 'Participant One',
            'email': 'p1@test.com',
            'year': '1',
            'branch': 'CSE',
            'website': '',
        })
        # Register 2nd person -> Confirmed
        self.client.post(url, {
            'name': 'Participant Two',
            'email': 'p2@test.com',
            'year': '2',
            'branch': 'ECE',
            'website': '',
        })
        # Register 3rd person -> Waitlisted (capacity is 2)
        self.client.post(url, {
            'name': 'Participant Three',
            'email': 'p3@test.com',
            'year': '3',
            'branch': 'ME',
            'website': '',
        })

        p1 = EventRegistration.objects.get(event=self.event_waitlist, email='p1@test.com')
        p2 = EventRegistration.objects.get(event=self.event_waitlist, email='p2@test.com')
        p3 = EventRegistration.objects.get(event=self.event_waitlist, email='p3@test.com')

        self.assertEqual(p1.status, 'confirmed')
        self.assertEqual(p2.status, 'confirmed')
        self.assertEqual(p3.status, 'waitlisted')
        self.assertEqual(self.event_waitlist.spots_remaining, 0)
        self.assertTrue(self.event_waitlist.is_full)

    def test_duplicate_registration_prevention(self):
        """Registering with the same email for an event twice is rejected and displays warning message."""
        url = reverse('events:detail', kwargs={'slug': self.event_waitlist.slug})
        response1 = self.client.post(url, {
            'name': 'Participant Dup',
            'email': 'dup@test.com',
            'year': '1',
            'website': '',
        }, follow=True)
        self.assertEqual(EventRegistration.objects.filter(event=self.event_waitlist, email='dup@test.com').count(), 1)
        self.assertContains(response1, 'Registration Submitted')

        # Attempt second registration with same email
        response2 = self.client.post(url, {
            'name': 'Participant Dup',
            'email': 'dup@test.com',
            'year': '1',
            'website': '',
        }, follow=True)
        self.assertEqual(response2.status_code, 200)
        self.assertEqual(EventRegistration.objects.filter(event=self.event_waitlist, email='dup@test.com').count(), 1)
        self.assertContains(response2, 'already registered')

    def test_waitlist_promotion_on_cancellation(self):
        """Deleting or cancelling a confirmed registration automatically promotes the first waitlisted registration."""
        reg1 = EventRegistration.objects.create(
            event=self.event_waitlist,
            name='Confirmed One',
            email='c1@test.com',
            status='confirmed',
        )
        reg2 = EventRegistration.objects.create(
            event=self.event_waitlist,
            name='Confirmed Two',
            email='c2@test.com',
            status='confirmed',
        )
        waitlisted = EventRegistration.objects.create(
            event=self.event_waitlist,
            name='Waitlisted One',
            email='w1@test.com',
            status='waitlisted',
        )

        # Delete reg1 - waitlisted should be promoted to confirmed
        reg1.delete()
        waitlisted.refresh_from_db()
        self.assertEqual(waitlisted.status, 'confirmed')

    def test_full_capacity_rejection_when_no_waitlist(self):
        """When capacity is full and allow_waitlist=False, new registrations are rejected."""
        url = reverse('events:detail', kwargs={'slug': self.event_no_waitlist.slug})

        # Register 1st -> Confirmed
        self.client.post(url, {
            'name': 'First In Line',
            'email': 'first@test.com',
            'year': '1',
            'website': '',
        })
        self.assertEqual(EventRegistration.objects.filter(event=self.event_no_waitlist).count(), 1)

        # Attempt 2nd -> Rejected
        self.client.post(url, {
            'name': 'Second In Line',
            'email': 'second@test.com',
            'year': '2',
            'website': '',
        })
        self.assertEqual(EventRegistration.objects.filter(event=self.event_no_waitlist).count(), 1)

    def test_competition_deadline_and_7_day_warning(self):
        """Competitions within 7 days flag is_deadline_within_7_days."""
        comp_urgent = Competition.objects.create(
            title='National Sorting Derby',
            slug='national-sorting-derby',
            theme='Sorting Systems',
            level='national',
            deadline=timezone.now() + timedelta(days=3),
            team_lead=self.member1,
        )
        self.assertTrue(comp_urgent.is_deadline_within_7_days)
        self.assertFalse(comp_urgent.is_deadline_passed)

        comp_future = Competition.objects.create(
            title='Global Sorting Championship',
            slug='global-sorting-championship',
            theme='Sorting Systems',
            level='international',
            deadline=timezone.now() + timedelta(days=60),
            team_lead=self.member1,
        )
        self.assertFalse(comp_future.is_deadline_within_7_days)

    def test_competition_team_roster(self):
        """Competition team members with assigned roles are linked properly."""
        comp = Competition.objects.create(
            title='Autonomous Sorting Prix',
            slug='autonomous-sorting-prix',
            theme='Sorting Systems',
            level='national',
            team_lead=self.member1,
        )
        CompetitionTeamMember.objects.create(competition=comp, member=self.member1, role='Hardware Captain')
        CompetitionTeamMember.objects.create(competition=comp, member=self.member2, role='Firmware Engineer')

        self.assertEqual(comp.team_roster.count(), 2)
        roles = list(comp.team_roster.values_list('role', flat=True))
        self.assertIn('Hardware Captain', roles)
        self.assertIn('Firmware Engineer', roles)
