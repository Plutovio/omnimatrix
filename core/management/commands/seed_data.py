import os
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group, Permission
from django.utils import timezone
from datetime import date, timedelta


class Command(BaseCommand):
    help = 'Seed the database with sample data or delete existing seed data'

    def add_arguments(self, parser):
        parser.add_argument(
            '--delete',
            action='store_true',
            help='Delete all seed data from the database',
        )
        parser.add_argument(
            '--include-members',
            action='store_true',
            help='When deleting, also delete team members, non-superuser accounts, and divisions',
        )
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Delete existing seed data and re-seed everything fresh',
        )
        parser.add_argument(
            '--admin-password',
            type=str,
            default=None,
            help='Password to assign to seeded demo users (defaults to SEED_ADMIN_PASSWORD env or Admin@123)',
        )

    def handle(self, *args, **options):
        self.admin_password = options.get('admin_password')
        do_delete = options.get('delete', False)
        include_members = options.get('include_members', False)
        do_reset = options.get('reset', False)

        if do_reset:
            self.stdout.write(self.style.WARNING('Resetting database (deleting & re-seeding)...'))
            self.delete_seed_data(include_members=include_members)
            self.seed_all()
        elif do_delete:
            self.stdout.write(self.style.WARNING('Deleting database data...'))
            self.delete_seed_data(include_members=include_members)
            self.stdout.write(self.style.SUCCESS('All requested data successfully deleted.'))
        else:
            self.stdout.write(self.style.SUCCESS('Seeding database...'))
            self.seed_all()

    def seed_all(self):
        self._seed_site_config()
        self._seed_stats()
        self._seed_divisions()
        self._seed_team_members()
        self._seed_about()
        self._seed_project_categories()
        self._seed_projects()
        self._seed_idea_types()
        self._seed_ideas()
        self._seed_event_types()
        self._seed_events()
        self._seed_albums()
        self._seed_updates()
        self._seed_users()
        self._seed_skill_tracks()
        self._seed_competitions()
        self._seed_idea_submissions()
        self._seed_applications()
        self._seed_interview_slots()
        self.stdout.write(self.style.SUCCESS('\n Database seeded successfully!'))

        from django.conf import settings
        if settings.DEBUG:
            default_pwd = getattr(self, 'admin_password', None) or os.environ.get('SEED_ADMIN_PASSWORD', 'Admin@123')
            demo_pwd = getattr(self, 'admin_password', None) or os.environ.get('SEED_DEMO_PASSWORD', 'Demo@123')
            self.stdout.write(self.style.WARNING('\n=== DEV CREDENTIALS (change in production) ==='))
            self.stdout.write(f'Super Admin: username=admin, password={default_pwd}')
            self.stdout.write(f'Core Lead: username=corelead, password={demo_pwd}')
            self.stdout.write(f'Division Member: username=divmember, password={demo_pwd}')
            self.stdout.write(f'App Reviewer: username=appreviewer, password={demo_pwd}')
            self.stdout.write(f'Content Contributor: username=contributor, password={demo_pwd}')

    def delete_seed_data(self, include_members=True):
        from django.db import transaction
        from core.models import SiteStat
        from community.models import Division, TeamMember, CommunityUpdate, SkillTrack, SkillLevel
        from projects.models import Project, ProjectCategory
        from ideas.models import Idea, IdeaType, IdeaUpdate, IdeaSubmission
        from events.models import Event, EventType, Competition, CompetitionTeamMember, EventRegistration, EventAnnouncement
        from memories.models import Album, AlbumSection, MediaItem
        from applications.models import Application, InterviewSlot
        from accounts.models import MemberProfile
        from django.contrib.auth.models import User

        with transaction.atomic():
            InterviewSlot.objects.all().delete()
            Application.objects.all().delete()
            EventRegistration.objects.all().delete()
            EventAnnouncement.objects.all().delete()
            CompetitionTeamMember.objects.all().delete()
            Competition.objects.all().delete()
            Event.objects.all().delete()
            EventType.objects.all().delete()
            IdeaSubmission.objects.all().delete()
            IdeaUpdate.objects.all().delete()
            Idea.objects.all().delete()
            IdeaType.objects.all().delete()
            Project.objects.all().delete()
            ProjectCategory.objects.all().delete()
            MediaItem.objects.all().delete()
            AlbumSection.objects.all().delete()
            Album.objects.all().delete()
            CommunityUpdate.objects.all().delete()
            SkillLevel.objects.all().delete()
            SkillTrack.objects.all().delete()
            SiteStat.objects.all().delete()

            if include_members:
                # Remove staff / non-superuser profiles and users
                MemberProfile.objects.filter(user__is_superuser=False).delete()
                User.objects.filter(is_superuser=False).delete()
                # Clear team_member link from superuser profile if any
                MemberProfile.objects.filter(user__is_superuser=True).update(team_member=None, division=None)
                TeamMember.objects.all().delete()
                Division.objects.all().delete()
                self.stdout.write(self.style.SUCCESS('   Deleted members, non-superuser accounts, and divisions.'))
            else:
                self.stdout.write(self.style.SUCCESS('   Preserved members, divisions, and user accounts.'))

        self.stdout.write(self.style.SUCCESS('   Cleared projects, ideas, events, competitions, applications, and stats.'))

    def _seed_site_config(self):
        from core.models import SiteConfig
        config, _ = SiteConfig.objects.get_or_create(pk=1)
        config.site_name = 'Omnimatrix'
        config.tagline = 'Build What\'s Next'
        config.hero_headline = 'Build What\'s Next'
        config.hero_subheadline = 'Where AI, Robotics, Research & Innovation converge. We are the builders, the thinkers, the problem solvers.'
        config.about_short = 'Omnimatrix is a student-led innovation club at the intersection of Artificial Intelligence, Robotics, Research, and Technology. We build real projects, solve real problems, and create the future  together.'
        config.founded_year = 2024
        config.email = 'hello@omnimatrix.club'
        config.save()
        self.stdout.write('   Site config')

    def _seed_stats(self):
        from core.models import SiteStat
        stats = [
            ('Active Members', '47', '', 0),
            ('Projects Built', '12', '', 1),
            ('Workshops Hosted', '8', '', 2),
            ('Hackathons Participated', '6', '', 3),
            ('Awards Won', '4', '', 4),
            ('Collaborations', '15', '', 5),
        ]
        for label, value, icon, order in stats:
            SiteStat.objects.get_or_create(label=label, defaults={'value': value, 'icon': icon, 'order': order})
        self.stdout.write('   Stats')

    def _seed_divisions(self):
        from community.models import Division
        divisions = [
            ('AI/ML Team', 'aiml-team', 'Artificial Intelligence & Machine Learning', '', 0),
            ('Robotics Team', 'robotics-team', 'Hardware, Embedded Systems & Robotics', '', 1),
            ('Research Team', 'research-team', 'Academic Research & Innovation', '', 2),
            ('Developers & Designers', 'dev-design', 'Software Development & UI/UX Design', '', 3),
        ]
        for name, slug, desc, icon, order in divisions:
            Division.objects.get_or_create(slug=slug, defaults={'name': name, 'description': desc, 'icon': icon, 'order': order})
        self.stdout.write('   Divisions')

    def _seed_team_members(self):
        from community.models import TeamMember, Division
        aiml = Division.objects.filter(slug='aiml-team').first()
        robotics = Division.objects.filter(slug='robotics-team').first()
        research = Division.objects.filter(slug='research-team').first()
        dev = Division.objects.filter(slug='dev-design').first()

        members = [
            ('Aryan Sharma', 'aryan-sharma', 'founder', 'Founder & President', None, 'Visionary behind Omnimatrix. Passionate about AI and building communities.', 0),
            ('Priya Nair', 'priya-nair', 'lead', 'AI/ML Team Lead', aiml, 'Leading AI research and ML projects at Omnimatrix.', 1),
            ('Rohan Mehta', 'rohan-mehta', 'lead', 'Robotics Team Lead', robotics, 'Building robots and embedded systems from scratch.', 2),
            ('Sneha Patel', 'sneha-patel', 'core', 'Research Head', research, 'Driving academic research and innovation.', 3),
            ('Kiran Dev', 'kiran-dev', 'core', 'Full Stack Developer', dev, 'Building the digital infrastructure of Omnimatrix.', 4),
            ('Anjali Singh', 'anjali-singh', 'member', 'AI/ML Engineer', aiml, 'Working on NLP and computer vision projects.', 5),
            ('Vivek Kumar', 'vivek-kumar', 'member', 'Robotics Engineer', robotics, 'Specializes in ROS and autonomous systems.', 6),
        ]
        for name, slug, role, role_title, division, bio, order in members:
            TeamMember.objects.get_or_create(slug=slug, defaults={
                'name': name, 'role': role, 'role_title': role_title,
                'division': division, 'bio': bio, 'order': order, 'year_joined': 2024
            })
        self.stdout.write('   Team members')

    def _seed_about(self):
        from community.models import AboutOmnimatrix
        about, _ = AboutOmnimatrix.objects.get_or_create(pk=1)
        about.mission = 'To build a community of curious, driven students who turn ideas into reality through AI, Robotics, Research, and Innovation  creating real impact while learning together.'
        about.vision = 'To be the most impactful student innovation club in the country  one that produces world-class builders, researchers, and entrepreneurs who solve problems that matter.'
        about.what_we_believe = 'We believe anyone can build the future, regardless of their background. We believe in learning by doing, failing forward, and shipping things that work. We believe the best ideas come from diverse minds working together.'
        about.what_makes_us_different = 'We are not a club that puts certificates on a wall. We build things. Real robots. Real AI systems. Real research papers. Real products. Every member here is a maker. We move fast, think big, and stay humble.'
        about.save()
        self.stdout.write('   About')

    def _seed_project_categories(self):
        from projects.models import ProjectCategory
        cats = [('AI/ML', 'aiml', 0), ('Robotics', 'robotics', 1), ('Research', 'research', 2), ('Web', 'web', 3), ('Other', 'other', 4)]
        for name, slug, order in cats:
            ProjectCategory.objects.get_or_create(slug=slug, defaults={'name': name, 'order': order})
        self.stdout.write('   Project categories')

    def _seed_projects(self):
        from projects.models import Project, ProjectCategory
        aiml = ProjectCategory.objects.filter(slug='aiml').first()
        robotics = ProjectCategory.objects.filter(slug='robotics').first()
        research = ProjectCategory.objects.filter(slug='research').first()

        projects = [
            {
                'name': 'NeuroVision', 'slug': 'neurovision', 'category': aiml,
                'short_description': 'Real-time object detection and scene understanding using deep learning.',
                'full_description': 'NeuroVision is a computer vision system built using YOLOv8 and custom-trained models. It processes live video feeds to detect, classify, and track objects in real time. Deployed on edge devices for low-latency inference.',
                'problem_solved': 'Standard object detection models are too slow for real-time edge deployment. NeuroVision optimizes inference speed without sacrificing accuracy.',
                'team_members': 'Priya Nair, Anjali Singh, Kiran Dev',
                'status': 'completed', 'featured': True, 'division': 'AI/ML Team', 'order': 0,
            },
            {
                'name': 'AutoBot-X', 'slug': 'autobot-x', 'category': robotics,
                'short_description': 'An autonomous navigation robot using ROS2 and computer vision.',
                'full_description': 'AutoBot-X is a fully autonomous robot capable of navigating complex environments using LiDAR, camera-based obstacle detection, and a custom path-planning algorithm built on ROS2.',
                'problem_solved': 'Low-cost autonomous navigation for indoor environments without GPS.',
                'team_members': 'Rohan Mehta, Vivek Kumar',
                'status': 'in_progress', 'featured': True, 'division': 'Robotics Team', 'order': 1,
            },
            {
                'name': 'ResearchPulse', 'slug': 'researchpulse', 'category': research,
                'short_description': 'AI-powered academic paper summarization and recommendation engine.',
                'full_description': 'ResearchPulse scrapes, indexes, and summarizes academic papers using transformer models. It recommends papers based on user interest profiles and tracks research trends across domains.',
                'problem_solved': 'Students and researchers struggle to keep up with the exponential growth of academic publications.',
                'team_members': 'Sneha Patel, Aryan Sharma',
                'status': 'in_progress', 'featured': True, 'division': 'Research Team', 'order': 2,
            },
        ]
        for data in projects:
            p, created = Project.objects.get_or_create(slug=data['slug'], defaults=data)
            if created:
                if p.category and p.category.slug == 'aiml':
                    p.technologies.add('PyTorch', 'YOLOv8', 'OpenCV', 'FastAPI')
                elif p.category and p.category.slug == 'robotics':
                    p.technologies.add('ROS2', 'C++', 'LiDAR', 'Python', 'Arduino')
                else:
                    p.technologies.add('Transformers', 'Python', 'HuggingFace', 'PostgreSQL')
        self.stdout.write('   Projects')

    def _seed_idea_types(self):
        from ideas.models import IdeaType
        types = [
            ('Future Project', 'future-project', 0),
            ('Research Direction', 'research-direction', 1),
            ('Technology Exploration', 'tech-exploration', 2),
            ('Problem to Solve', 'problem-to-solve', 3),
            ('Experimental Concept', 'experimental', 4),
        ]
        for name, slug, order in types:
            IdeaType.objects.get_or_create(slug=slug, defaults={'name': name, 'order': order})
        self.stdout.write('   Idea types')

    def _seed_ideas(self):
        from ideas.models import Idea, IdeaType, IdeaUpdate
        future = IdeaType.objects.filter(slug='future-project').first()
        research = IdeaType.objects.filter(slug='research-direction').first()
        tech = IdeaType.objects.filter(slug='tech-exploration').first()

        ideas_data = [
            {
                'title': 'SwarmBot Network', 'slug': 'swarmbot-network', 'idea_type': future,
                'short_description': 'A network of small robots that collaborate to complete complex tasks using swarm intelligence.',
                'full_description': 'Inspired by ant colonies and bee swarms, the SwarmBot Network envisions a group of 10-20 small, cheap robots that communicate wirelessly and divide tasks intelligently. Applications in search-and-rescue, agriculture, and warehouse automation.',
                'stage': 'research', 'tags': 'robotics,swarm,embedded,ROS',
            },
            {
                'title': 'EduLens AI', 'slug': 'edulens-ai', 'idea_type': tech,
                'short_description': 'Personalized learning paths generated by AI based on each student\'s strengths and gaps.',
                'full_description': 'EduLens AI would analyze a student\'s quiz performance, learning speed, and interests to generate a customized curriculum. Uses reinforcement learning and knowledge graphs.',
                'stage': 'idea', 'tags': 'AI,education,NLP,personalization',
            },
            {
                'title': 'Bias Detection in LLMs', 'slug': 'bias-detection-llms', 'idea_type': research,
                'short_description': 'Research into identifying and quantifying societal biases in large language models.',
                'full_description': 'A systematic research effort to design benchmark datasets and automated tools for detecting gender, racial, and cultural biases in popular LLMs. Would result in a published paper and open-source toolkit.',
                'stage': 'prototype', 'tags': 'research,LLM,NLP,ethics,AI',
            },
        ]
        for data in ideas_data:
            idea, created = Idea.objects.get_or_create(slug=data['slug'], defaults=data)
            if created:
                IdeaUpdate.objects.create(
                    idea=idea, date=date.today() - timedelta(days=10),
                    title='Kick-off', text='Started initial research and literature review.'
                )
                IdeaUpdate.objects.create(
                    idea=idea, date=date.today() - timedelta(days=3),
                    title='Architecture Design', text='Finalized system architecture and simulation environment setup.'
                )
        self.stdout.write('   Ideas')

    def _seed_event_types(self):
        from events.models import EventType
        types = [('Hackathon', 'hackathon', 0), ('Competition', 'competition', 1), ('Workshop', 'workshop', 2), ('Conference', 'conference', 3), ('Meetup', 'meetup', 4)]
        for name, slug, order in types:
            EventType.objects.get_or_create(slug=slug, defaults={'name': name, 'order': order})
        self.stdout.write('   Event types')

    def _seed_events(self):
        from events.models import Event, EventType, EventAnnouncement
        today = timezone.now().date()
        hackathon_type = EventType.objects.filter(slug='hackathon').first()
        workshop_type = EventType.objects.filter(slug='workshop').first()

        # iQOO Hackathon (completed event)
        event, created = Event.objects.get_or_create(slug='iqoo-hackathon', defaults={
            'name': 'iQOO Hackathon', 'event_type': hackathon_type,
            'date': today - timedelta(days=40), 'location': 'Bengaluru',
            'description': 'iQOO\'s flagship hackathon challenges teams to build innovative mobile-first solutions. Omnimatrix sent 2 strong teams to compete against the best engineering colleges across India.',
            'organizers': 'iQOO India', 'omnimatrix_teams': 2, 'omnimatrix_participants': 12,
            'selection_status': 'selected', 'status': 'completed',
            'registration_open': False, 'registration_link': 'https://iqoo.com/hackathon', 'featured': False,
        })
        if created:
            EventAnnouncement.objects.create(
                event=event, title='Both teams selected!',
                text='Congratulations to all 12 participants! Both Omnimatrix teams have been selected for the iQOO Hackathon in Bengaluru. Travel and accommodation details will be shared soon.',
            )

        # Another upcoming event (Tier 1: On-site registration with capacity and waitlist)
        Event.objects.get_or_create(slug='ai-workshop-oct-2026', defaults={
            'name': 'AI Foundations Workshop', 'event_type': workshop_type,
            'date': today + timedelta(days=14), 'location': 'Campus Auditorium',
            'description': 'A hands-on workshop covering neural networks, gradient descent, and building your first ML model from scratch. Open to all students.',
            'organizers': 'Omnimatrix AI/ML Team', 'omnimatrix_teams': 1, 'omnimatrix_participants': 5,
            'selection_status': 'na', 'status': 'upcoming', 'registration_open': True,
            'max_capacity': 50, 'allow_waitlist': True,
        })

        # Omnimatrix Inaugural Summit 2027 (Featured Upcoming Event)
        summit_event, s_created = Event.objects.get_or_create(slug='omnimatrix-inaugural-summit-2027', defaults={
            'name': 'Omnimatrix Inaugural Summit 2027', 'event_type': hackathon_type,
            'date': today + timedelta(days=130), 'end_date': today + timedelta(days=132),
            'location': 'Ujjain, India',
            'description': 'A 3-day server celebration of technology, creativity, autonomous robotics, AI engineering, and guild innovation. Join developers, designers, and innovators from across the country.',
            'organizers': 'Omnimatrix Core Guild', 'omnimatrix_teams': 10, 'omnimatrix_participants': 80,
            'selection_status': 'selected', 'status': 'upcoming',
            'registration_open': True, 'max_capacity': 250, 'allow_waitlist': True, 'featured': True,
        })
        if s_created:
            EventAnnouncement.objects.create(
                event=summit_event,
                title='Registrations Now Live!',
                text='Registrations and team passes are officially open for the Omnimatrix Inaugural Summit 2027 in Ujjain.',
            )

        # A completed event (Tier 3: View details only)
        Event.objects.get_or_create(slug='robotics-sprint-2026', defaults={
            'name': 'Robotics Sprint 2026', 'event_type': hackathon_type,
            'date': today - timedelta(days=70), 'location': 'IIT Bombay',
            'description': 'A 24-hour robotics hackathon where teams built autonomous robots from scratch.',
            'organizers': 'IIT Bombay Robotics Club', 'omnimatrix_teams': 1, 'omnimatrix_participants': 5,
            'selection_status': 'selected', 'status': 'completed',
            'registration_open': False,
            'results_text': 'Omnimatrix\'s team reached the Top 10 out of 80+ teams. Incredible performance!',
        })
        self.stdout.write('   Events')

    def _seed_albums(self):
        from memories.models import Album, AlbumSection
        album, created = Album.objects.get_or_create(slug='iqoo-hackathon-2026', defaults={
            'title': 'iQOO Hackathon 2026', 'year': 2026,
            'category': 'hackathons',
            'description': 'Our journey at the iQOO Hackathon in Bengaluru  from preparation to the final presentation stage.',
            'order': 0,
        })
        if created:
            sections = ['Team Photos', 'Building Phase', 'Final Presentation', 'Results', 'Behind the Scenes']
            for i, title in enumerate(sections):
                AlbumSection.objects.create(album=album, title=title, order=i)
        self.stdout.write('   Albums')

    def _seed_updates(self):
        from community.models import CommunityUpdate
        updates = [
            ('Omnimatrix Selected for iQOO Hackathon', 'omnimatrix-selected-iqoo', 'achievement',
             'We are thrilled to announce that not one, but TWO Omnimatrix teams have been selected for the iQOO Hackathon 2026 in Bengaluru! 12 of our members will represent the club.'),
            ('NeuroVision Project Completed', 'neurovision-completed', 'new_project',
             'Our AI/ML team has successfully completed the NeuroVision real-time object detection system. Check it out in the Projects section!'),
            ('New Members Welcome!', 'new-members-welcome', 'team_update',
             'We are delighted to welcome 8 new members to the Omnimatrix family this semester. Applications are now closed but stay tuned for the next cycle.'),
        ]
        for title, slug, utype, content in updates:
            CommunityUpdate.objects.get_or_create(slug=slug, defaults={'title': title, 'update_type': utype, 'content': content})
        self.stdout.write('   Community updates')

    def _seed_users(self, password=None):
        import sys
        from django.conf import settings
        if not (settings.DEBUG or 'test' in sys.argv):
            self.stdout.write(self.style.WARNING('   DEBUG=False: Skipping demo user creation in production environment.'))
            return

        from accounts.models import MemberProfile
        from community.models import Division

        default_pwd = password or getattr(self, 'admin_password', None) or os.environ.get('SEED_ADMIN_PASSWORD', 'Admin@123')
        demo_pwd = password or getattr(self, 'admin_password', None) or os.environ.get('SEED_DEMO_PASSWORD', 'Demo@123')

        # Super Admin
        admin_user, created = User.objects.get_or_create(username='admin', defaults={
            'email': 'admin@omnimatrix.club', 'first_name': 'Admin', 'last_name': 'Omnimatrix',
            'is_staff': True, 'is_superuser': True,
        })
        if created:
            admin_user.set_password(default_pwd)
            admin_user.save()
        MemberProfile.objects.update_or_create(user=admin_user, defaults={
            'role': 'super_admin', 'must_change_password': False,
        })

        # Core Team Lead
        aiml = Division.objects.filter(slug='aiml-team').first()
        lead_user, created = User.objects.get_or_create(username='corelead', defaults={
            'email': 'corelead@omnimatrix.club', 'first_name': 'Core', 'last_name': 'Lead',
            'is_staff': True,
        })
        if created:
            lead_user.set_password(demo_pwd)
            lead_user.save()
        MemberProfile.objects.update_or_create(user=lead_user, defaults={
            'role': 'core_team_lead', 'must_change_password': False, 'division': aiml,
        })

        # Division Member
        robotics = Division.objects.filter(slug='robotics-team').first()
        div_user, created = User.objects.get_or_create(username='divmember', defaults={
            'email': 'divmember@omnimatrix.club', 'first_name': 'Division', 'last_name': 'Member',
            'is_staff': True,
        })
        if created:
            div_user.set_password(demo_pwd)
            div_user.save()
        MemberProfile.objects.update_or_create(user=div_user, defaults={
            'role': 'division_member', 'must_change_password': False, 'division': robotics,
        })

        # App Reviewer
        reviewer_user, created = User.objects.get_or_create(username='appreviewer', defaults={
            'email': 'reviewer@omnimatrix.club', 'first_name': 'App', 'last_name': 'Reviewer',
            'is_staff': True,
        })
        if created:
            reviewer_user.set_password(demo_pwd)
            reviewer_user.save()
        MemberProfile.objects.update_or_create(user=reviewer_user, defaults={
            'role': 'application_reviewer', 'must_change_password': False,
        })

        # Content Contributor
        contrib_user, created = User.objects.get_or_create(username='contributor', defaults={
            'email': 'contributor@omnimatrix.club', 'first_name': 'Content', 'last_name': 'Contributor',
            'is_staff': True,
        })
        if created:
            contrib_user.set_password(demo_pwd)
            contrib_user.save()
        MemberProfile.objects.update_or_create(user=contrib_user, defaults={
            'role': 'content_contributor', 'must_change_password': False,
        })

        # Link team members to user accounts where applicable
        from community.models import TeamMember
        aryan = TeamMember.objects.filter(slug='aryan-sharma').first()
        if aryan:
            admin_prof = MemberProfile.objects.filter(user=admin_user).first()
            if admin_prof:
                admin_prof.team_member = aryan
                admin_prof.save()

        priya = TeamMember.objects.filter(slug='priya-nair').first()
        if priya:
            lead_prof = MemberProfile.objects.filter(user=lead_user).first()
            if lead_prof:
                lead_prof.team_member = priya
                lead_prof.save()

        rohan = TeamMember.objects.filter(slug='rohan-mehta').first()
        if rohan:
            div_prof = MemberProfile.objects.filter(user=div_user).first()
            if div_prof:
                div_prof.team_member = rohan
                div_prof.save()

        self.stdout.write('   Users created and linked to team members')

    def _seed_skill_tracks(self):
        from community.models import SkillTrack, SkillLevel
        tracks_data = [
            {
                'name': 'Software Languages',
                'slug': 'software-languages',
                'icon': '💻',
                'order': 0,
                'description': 'Core programming languages powering backend infrastructure, high-performance systems, and intelligent microservices.',
                'levels': [
                    {
                        'level': 'basic',
                        'title': 'Foundational Syntax & Algorithmic Logic',
                        'description': 'Foundational syntax, data structures, loops, functions, and algorithmic thinking.',
                        'topics': 'Python, C++, JavaScript, Git Version Control, Clean Code Principles',
                        'resource_links': "Python 3 Official Tutorial | https://docs.python.org/3/tutorial/\nModern C++ Crash Course | https://learncpp.com\nMDN JavaScript Guide | https://developer.mozilla.org/",
                        'order': 0,
                    },
                    {
                        'level': 'intermediate',
                        'title': 'Object-Oriented & Asynchronous Engineering',
                        'description': 'Object-Oriented Programming, Memory Management, Asynchronous I/O, REST APIs, and Testing.',
                        'topics': 'Modern C++ (Smart Pointers, STL), Django & FastAPI, TypeScript, Concurrency & Multithreading, Unit Testing',
                        'resource_links': "Django Documentation | https://docs.djangoproject.com/\nFastAPI Tutorial | https://fastapi.tiangolo.com/",
                        'order': 1,
                    },
                    {
                        'level': 'advanced',
                        'title': 'Low-Latency & Distributed Systems',
                        'description': 'Low-latency architecture, Distributed Systems, Custom Compilers, and High-Performance Computing.',
                        'topics': 'Rust, SIMD & Cache Optimization, Distributed Consensus, IPC & Socket Programming, WebAssembly',
                        'resource_links': "The Rust Book | https://doc.rust-lang.org/book/\nMIT Distributed Systems Course | https://pdos.csail.mit.edu/6.824/",
                        'order': 2,
                    }
                ]
            },
            {
                'name': 'Hardware',
                'slug': 'hardware',
                'icon': '⚡',
                'order': 1,
                'description': 'Robotics embedded engineering, circuit synthesis, sensor fusion, and micro-controller architectures.',
                'levels': [
                    {
                        'level': 'basic',
                        'title': 'Microcontrollers & Circuit Foundations',
                        'description': 'Breadboarding, Ohm’s Law, digital/analog I/O, Arduino programming, and sensor reading.',
                        'topics': 'Arduino, Basic Circuit Theory, GPIO, Sensors (Ultrasonic, IR, IMU), Soldering',
                        'resource_links': "Arduino Getting Started | https://docs.arduino.cc/\nSparkFun Electronics Basics | https://learn.sparkfun.com/",
                        'order': 0,
                    },
                    {
                        'level': 'intermediate',
                        'title': 'ARM Architectures & PCB Schematic Capture',
                        'description': 'ARM Cortex microcontrollers, custom schematic capture, PCB layout, and serial buses.',
                        'topics': 'ESP32 / STM32, KiCad PCB Design, I2C / SPI / UART, Power Management & Motor Drivers',
                        'resource_links': "KiCad Tutorial Series | https://www.kicad.org/\nESP32 Technical Reference | https://www.espressif.com/",
                        'order': 1,
                    },
                    {
                        'level': 'advanced',
                        'title': 'Real-Time Operating Systems & FPGA Synthesis',
                        'description': 'High-speed multilayer PCB design, FPGA verilog programming, Real-Time Operating Systems (FreeRTOS).',
                        'topics': 'FreeRTOS, FPGA (Verilog/VHDL), High-Speed Differential Routing, ROS2 Micro-XRCE-DDS, EMC Shielding',
                        'resource_links': "FreeRTOS Architecture Guide | https://www.freertos.org/",
                        'order': 2,
                    }
                ]
            },
            {
                'name': 'AI / ML',
                'slug': 'aiml',
                'icon': '🧠',
                'order': 2,
                'description': 'Deep neural networks, computer vision, reinforcement learning, and large-scale autonomous perception.',
                'levels': [
                    {
                        'level': 'basic',
                        'title': 'Mathematical Foundations & Classical ML',
                        'description': 'Mathematical foundations, linear algebra, probability, data pre-processing, and regression.',
                        'topics': 'NumPy, Pandas, Matplotlib, Scikit-Learn, Linear Regression, Decision Trees',
                        'resource_links': "Python Data Science Handbook | https://jakevdp.github.io/PythonDataScienceHandbook/\n3Blue1Brown Linear Algebra | https://www.3blue1brown.com/",
                        'order': 0,
                    },
                    {
                        'level': 'intermediate',
                        'title': 'Deep Neural Networks & Computer Vision',
                        'description': 'Neural architectures, backpropagation, CNNs for computer vision, Transformers, PyTorch models.',
                        'topics': 'PyTorch, Convolutional Neural Networks, Object Detection (YOLO), Transformers & Attention, Hugging Face',
                        'resource_links': "PyTorch Tutorials | https://pytorch.org/tutorials/\nFast.ai Practical Deep Learning | https://course.fast.ai/",
                        'order': 1,
                    },
                    {
                        'level': 'advanced',
                        'title': 'Autonomous Perception & Large Scale Models',
                        'description': 'Self-supervised representation learning, Diffusion architectures, LLM fine-tuning (LoRA), and edge inference optimization.',
                        'topics': 'TensorRT / ONNX Optimization, Reinforcement Learning (PPO), LLM Quantization & Fine-Tuning, Multi-modal Vision-Language Models',
                        'resource_links': "Deep RL Bootcamp | https://sites.google.com/view/deep-rl-bootcamp/",
                        'order': 2,
                    }
                ]
            },
            {
                'name': 'Others',
                'slug': 'others',
                'icon': '🌐',
                'order': 3,
                'description': 'Product design, technical writing, cloud deployments, research methodology, and systems operations.',
                'levels': [
                    {
                        'level': 'basic',
                        'title': 'Design Systems & Technical Writing',
                        'description': 'Design thinking, UI/UX fundamentals, Figma wireframing, Markdown documentation.',
                        'topics': 'Figma, Markdown & LaTeX, Git & GitHub, Product Wireframing',
                        'resource_links': "Figma Learn Portal | https://help.figma.com/hc/en-us",
                        'order': 0,
                    },
                    {
                        'level': 'intermediate',
                        'title': 'Containerization & DevOps Pipelines',
                        'description': 'Docker containerization, CI/CD pipelines, technical paper drafting, telemetry logging.',
                        'topics': 'Docker, GitHub Actions, Overleaf LaTeX Publishing, Observability & Grafana',
                        'resource_links': "Docker Official Get Started | https://docs.docker.com/get-started/",
                        'order': 1,
                    },
                    {
                        'level': 'advanced',
                        'title': 'Cloud Orchestration & Academic Research',
                        'description': 'Kubernetes orchestration, patent & paper peer review, threat modeling & cryptographic hardening.',
                        'topics': 'Kubernetes, Security Auditing, Academic Peer Review Process, High-Availability Cloud Infrastructure',
                        'resource_links': "Kubernetes Documentation | https://kubernetes.io/docs/",
                        'order': 2,
                    }
                ]
            }
        ]
        for t_data in tracks_data:
            levels = t_data.pop('levels')
            track, _ = SkillTrack.objects.get_or_create(slug=t_data['slug'], defaults=t_data)
            for lvl_data in levels:
                SkillLevel.objects.get_or_create(track=track, level=lvl_data['level'], defaults=lvl_data)
        self.stdout.write('   Skill tracks and levels')

    def _seed_competitions(self):
        from events.models import Competition, CompetitionTeamMember
        from community.models import Division, TeamMember
        from projects.models import Project

        robotics = Division.objects.filter(slug='robotics-team').first()
        aiml = Division.objects.filter(slug='aiml-team').first()
        dev = Division.objects.filter(slug='dev-design').first()

        rohan = TeamMember.objects.filter(slug='rohan-mehta').first()
        priya = TeamMember.objects.filter(slug='priya-nair').first()
        aryan = TeamMember.objects.filter(slug='aryan-sharma').first()
        vivek = TeamMember.objects.filter(slug='vivek-kumar').first()
        anjali = TeamMember.objects.filter(slug='anjali-singh').first()
        kiran = TeamMember.objects.filter(slug='kiran-dev').first()

        proj = Project.objects.first()

        # National Dec (urgent deadline < 7 days from now to showcase countdown highlight)
        urgent_deadline = timezone.now() + timedelta(days=4, hours=6)
        comp_dec, created = Competition.objects.get_or_create(slug='national-robotics-sorting-challenge-2026', defaults={
            'title': 'National Robotics Sorting Challenge',
            'theme': 'Sorting Systems',
            'level': 'national',
            'track': robotics,
            'month_window': 'December 2026',
            'deadline': urgent_deadline,
            'short_description': 'Autonomous multi-spectral parcel sorting mechanism using delta robotic arms and high-throughput conveyor belts.',
            'status': 'upcoming',
            'team_lead': rohan,
            'linked_project': proj,
        })
        if created and rohan and vivek:
            CompetitionTeamMember.objects.get_or_create(competition=comp_dec, member=rohan, defaults={'role': 'Hardware Lead'})
            CompetitionTeamMember.objects.get_or_create(competition=comp_dec, member=vivek, defaults={'role': 'Kinematics Engineer'})
            if aryan:
                CompetitionTeamMember.objects.get_or_create(competition=comp_dec, member=aryan, defaults={'role': 'Embedded Integration'})

        # National Jan
        jan_deadline = timezone.now() + timedelta(days=45)
        comp_jan, created = Competition.objects.get_or_create(slug='all-india-ai-conveyor-sorting-cup-2027', defaults={
            'title': 'All-India AI Conveyor Sorting Cup',
            'theme': 'Sorting Systems',
            'level': 'national',
            'track': aiml,
            'month_window': 'January 2027',
            'deadline': jan_deadline,
            'short_description': 'Real-time computer vision defect detection and classification for industrial sorting pipelines operating at 120 FPS.',
            'status': 'upcoming',
            'team_lead': priya,
            'linked_project': proj,
        })
        if created and priya and anjali:
            CompetitionTeamMember.objects.get_or_create(competition=comp_jan, member=priya, defaults={'role': 'Computer Vision Lead'})
            CompetitionTeamMember.objects.get_or_create(competition=comp_jan, member=anjali, defaults={'role': 'Edge Model Optimization'})

        # National Feb
        feb_deadline = timezone.now() + timedelta(days=75)
        comp_feb, created = Competition.objects.get_or_create(slug='bharat-autonomous-sorting-hackathon-2027', defaults={
            'title': 'Bharat Autonomous Sorting Hackathon',
            'theme': 'Sorting Systems',
            'level': 'national',
            'track': dev,
            'month_window': 'February 2027',
            'deadline': feb_deadline,
            'short_description': 'Cloud telemetry dashboard and fleet management dispatch system orchestrating distributed autonomous sorting rovers.',
            'status': 'upcoming',
            'team_lead': kiran,
        })
        if created and kiran:
            CompetitionTeamMember.objects.get_or_create(competition=comp_feb, member=kiran, defaults={'role': 'Fleet Control Architect'})

        # International Competition
        intl_deadline = timezone.now() + timedelta(days=120)
        comp_intl, created = Competition.objects.get_or_create(slug='international-robocup-sorting-grand-prix-2027', defaults={
            'title': 'International RoboCup Sorting Grand Prix',
            'theme': 'Sorting Systems',
            'level': 'international',
            'track': robotics,
            'month_window': 'May 2027',
            'deadline': intl_deadline,
            'short_description': 'Global robotics championship challenging autonomous mobile manipulators to classify, sort, and shelve irregular cargo packages.',
            'status': 'upcoming',
            'team_lead': rohan,
            'linked_project': proj,
        })
        if created and rohan and vivek:
            CompetitionTeamMember.objects.get_or_create(competition=comp_intl, member=rohan, defaults={'role': 'Team Captain'})
            CompetitionTeamMember.objects.get_or_create(competition=comp_intl, member=vivek, defaults={'role': 'ROS2 Navigation Specialist'})
            if priya:
                CompetitionTeamMember.objects.get_or_create(competition=comp_intl, member=priya, defaults={'role': 'Perception Pipeline Lead'})

        self.stdout.write('   Competitions')

    def _seed_idea_submissions(self):
        from ideas.models import IdeaSubmission, Idea
        idea = Idea.objects.first()

        submissions = [
            {
                'name': 'Devansh Verma',
                'email': 'devansh@example.com',
                'year': '2',
                'branch': 'Computer Science & Engineering',
                'title': 'Self-Balancing Autonomous LiDAR Cart',
                'description': 'A two-wheeled inverted pendulum cart equipped with a solid-state LiDAR sensor for indoor mapping of lab equipment.',
                'track': 'robotics',
                'status': 'accepted',
                'reviewer_notes': 'Strong prototype potential. Assigned to Robotics Team for incubation.',
                'converted_idea': idea,
            },
            {
                'name': 'Ritika Sharma',
                'email': 'ritika@example.com',
                'year': '1',
                'branch': 'Electronics & Communication',
                'title': 'Sound Localization Drone Sensor Array',
                'description': 'Using a 4-microphone acoustic array to guide emergency search drones toward localized human voice signals.',
                'track': 'hardware',
                'status': 'under_review',
                'reviewer_notes': 'Reviewing acoustic signal-to-noise feasibility on active rotor blades.',
            },
            {
                'name': 'Siddharth Sen',
                'email': 'siddharth@example.com',
                'year': '3',
                'branch': 'Information Technology',
                'title': 'Decentralized Campus Resource Sharing Protocol',
                'description': 'Peer-to-peer verifiable compute network allowing students to train small neural models across idle university computer labs.',
                'track': 'software',
                'status': 'new',
            },
        ]
        for sub_data in submissions:
            IdeaSubmission.objects.get_or_create(
                email=sub_data['email'],
                title=sub_data['title'],
                defaults=sub_data
            )
        self.stdout.write('   Idea submissions')

    def _seed_applications(self):
        from applications.models import Application
        from events.models import EventRegistration, Event
        
        apps_data = [
            {
                'name': 'Ravi Teja',
                'email': 'ravi.teja@example.com',
                'year': '2',
                'branch': 'cse',
                'why_join': 'I am truly eager to build autonomous robotic perception systems with the team and learn together.',
                'skills': 'Python, ROS2, OpenCV',
                'skill_levels': {'Python': 'Intermediate', 'ROS2': 'Beginner'},
                'status': 'shortlisted',
                'notes': 'Promising robotics candidate. Invited for an interview.',
            },
            {
                'name': 'Meera Krishnan',
                'email': 'meera.k@example.com',
                'year': '1',
                'branch': 'aids',
                'why_join': 'Passionate about deep learning architectures and wanting to contribute to club projects.',
                'skills': 'Python, PyTorch, Math',
                'skill_levels': {'Python': 'Intermediate', 'PyTorch': 'Beginner'},
                'status': 'new',
                'notes': 'First year enthusiast.',
            },
            {
                'name': 'Arjun Rao',
                'email': 'arjun.rao@example.com',
                'year': '3',
                'branch': 'ece',
                'why_join': 'Interested in PCB design, micro-controllers, and real-time sensor integration.',
                'skills': 'C++, KiCad, ESP32, Arduino',
                'skill_levels': {'C++': 'Advanced', 'ESP32': 'Intermediate'},
                'status': 'accepted',
                'notes': 'Strong embedded systems background.',
            },
        ]
        for a_data in apps_data:
            Application.objects.get_or_create(
                email=a_data['email'],
                defaults=a_data
            )
        self.stdout.write('   Applications')

        # Seed event registrations if an event exists
        event = Event.objects.first()
        if event:
            EventRegistration.objects.get_or_create(
                event=event,
                email='aditi.sharma@example.com',
                defaults={
                    'name': 'Aditi Sharma',
                    'college': 'University Engineering College',
                    'year': '2',
                    'branch': 'CSE',
                    'phone': '+91 98765 43210',
                    'status': 'confirmed',
                }
            )
            EventRegistration.objects.get_or_create(
                event=event,
                email='karan.verma@example.com',
                defaults={
                    'name': 'Karan Verma',
                    'college': 'Tech Institute',
                    'year': '3',
                    'branch': 'IT',
                    'phone': '+91 98123 45678',
                    'status': 'waitlisted',
                }
            )
        self.stdout.write('   Event registrations')

    def _seed_interview_slots(self):
        from applications.models import InterviewSlot, Application
        from accounts.models import MemberProfile
        lead_user = User.objects.filter(username='corelead').first()
        lead_profile = MemberProfile.objects.filter(user=lead_user).first() if lead_user else None
        app = Application.objects.first()

        # Delete any legacy unbooked past slots
        InterviewSlot.objects.filter(is_booked=False).delete()

        now = timezone.now()
        slots_data = [
            {
                'reviewer': lead_profile,
                'start_time': now + timedelta(days=2, hours=14),
                'end_time': now + timedelta(days=2, hours=14, minutes=30),
                'location_or_link': 'https://meet.google.com/omni-int-01',
                'is_booked': False,
            },
            {
                'reviewer': lead_profile,
                'start_time': now + timedelta(days=2, hours=15),
                'end_time': now + timedelta(days=2, hours=15, minutes=30),
                'location_or_link': 'https://meet.google.com/omni-int-02',
                'is_booked': False,
            },
            {
                'reviewer': lead_profile,
                'start_time': now + timedelta(days=3, hours=10),
                'end_time': now + timedelta(days=3, hours=10, minutes=30),
                'location_or_link': 'Omnimatrix R&D Lab Room 304',
                'is_booked': True if app else False,
                'application': app if app else None,
            },
        ]
        for s in slots_data:
            InterviewSlot.objects.create(**s)
        self.stdout.write('   Interview slots')

