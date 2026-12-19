from datetime import date, timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone

from core.models import SiteConfig, SiteStat
from community.models import (
    AboutOmnimatrix, Division, TeamMember, CommunityUpdate,
    SkillTrack, SkillLevel, SkillResource,
)
from projects.models import ProjectCategory, Project
from ideas.models import IdeaType, Idea
from events.models import EventType, Event, Competition
from memories.models import Album, AlbumSection, MediaItem
from accounts.models import MemberProfile


class Command(BaseCommand):
    help = 'Seed clearly marked [DEMO] placeholder data across all Omnimatrix modules so no page looks empty.'

    def handle(self, *args, **options):
        self.stdout.write('Seeding [DEMO] placeholder data...')

        # 1. SiteConfig & Stats
        config = SiteConfig.get_solo()
        if not config.hero_headline:
            config.hero_headline = "BUILD WHAT'S NEXT."
        if not config.email:
            config.email = 'contact@omnimatrix.club'
        config.save()

        stats_data = [
            ('Active Builders', '45+', '⚡', 1),
            ('Projects Shipped', '12+', '🚀', 2),
            ('Skill Tracks', '5', '🧬', 3),
            ('Competitions', '8+', '🏆', 4),
        ]
        for label, value, icon, order in stats_data:
            SiteStat.objects.get_or_create(
                label=label,
                defaults={'value': value, 'icon': icon, 'order': order, 'is_active': True},
            )

        # 2. About Omnimatrix (expanded Mission, Vision, Beliefs)
        AboutOmnimatrix.get_solo()

        # 3. Divisions
        divisions_spec = [
            ('AI & ML', 'ai-ml', 'Applied machine learning, computer vision, NLP, and edge inference systems.', '🤖', 1),
            ('Autonomous Robotics', 'robotics', 'Autonomous mobile robots, drones, ROS2 navigation, and control systems.', '⚙️', 2),
            ('Embedded & IoT', 'embedded-iot', 'Microcontrollers, PCB design, sensor fusion, and real-time firmware.', '🔌', 3),
            ('Research & Software', 'research-software', 'Full-stack tooling, simulation pipelines, and open-access research papers.', '🔬', 4),
        ]
        divisions = {}
        for name, slug, desc, icon, order in divisions_spec:
            div, _ = Division.objects.get_or_create(
                slug=slug,
                defaults={'name': name, 'description': f'[Placeholder] {desc}', 'icon': icon, 'order': order},
            )
            divisions[slug] = div

        # 4. Team Members (leads + members)
        members_spec = [
            ('Aarav Mehta [Demo]', 'demo-aarav-mehta', 'lead', 'AI & ML Division Lead', 'ai-ml', 'demo_aarav@example.com', 2025, 1),
            ('Diya Nair [Demo]', 'demo-diya-nair', 'lead', 'Robotics Division Lead', 'robotics', 'demo_diya@example.com', 2025, 2),
            ('Rohan Kulkarni [Demo]', 'demo-rohan-kulkarni', 'core', 'Embedded Systems Builder', 'embedded-iot', 'demo_rohan@example.com', 2025, 3),
            ('Ananya Iyer [Demo]', 'demo-ananya-iyer', 'member', 'Computer Vision Member', 'ai-ml', 'demo_ananya@example.com', 2026, 4),
            ('Vikram Joshi [Demo]', 'demo-vikram-joshi', 'member', 'ROS2 Developer', 'robotics', 'demo_vikram@example.com', 2026, 5),
            ('Sneha Gupta [Demo]', 'demo-sneha-gupta', 'member', 'Full-Stack Developer', 'research-software', 'demo_sneha@example.com', 2026, 6),
        ]
        members = {}
        for name, slug, role, title, div_slug, email, year_joined, order in members_spec:
            m, _ = TeamMember.objects.get_or_create(
                slug=slug,
                defaults={
                    'name': name,
                    'role': role,
                    'role_title': title,
                    'division': divisions[div_slug],
                    'bio': f'[Placeholder] {title} at Omnimatrix.',
                    'email': email,
                    'year_joined': year_joined,
                    'is_active': True,
                    'order': order,
                },
            )
            members[slug] = m

        # 5. Skill Tracks -> Levels -> Resources (linked to Join form keys)
        tracks_spec = [
            ('Python & Data', 'python-data', 'python', 'From scripting fundamentals to clean data pipelines and automation.', '🐍', 1, [
                ('basic', 'Foundations', '[Placeholder] Core Python syntax, loops, functions, and Git.', 'Python, Variables, Git, Virtualenvs', [
                    ('Official Python Tutorial', 'https://docs.python.org/3/tutorial/', 'docs'),
                ]),
                ('intermediate', 'Applied Scripting & APIs', '[Placeholder] Object-oriented code, NumPy, Pandas, and REST APIs.', 'OOP, NumPy, Pandas, Requests', [
                    ('Pandas Getting Started', 'https://pandas.pydata.org/docs/getting_started/index.html', 'docs'),
                ]),
                ('advanced', 'Production Engineering', '[Placeholder] Async Python, testing, packaging, and deployment.', 'FastAPI, Pytest, Docker, CI/CD', [
                    ('Pytest Documentation', 'https://docs.pytest.org/en/stable/', 'docs'),
                ]),
            ]),
            ('AI & Machine Learning', 'ai-ml', 'ml_ai', 'Build, evaluate, and deploy neural models on real datasets.', '🤖', 2, [
                ('basic', 'ML Fundamentals', '[Placeholder] Linear regression, classification, and model evaluation.', 'Scikit-Learn, Matplotlib, Feature Engineering', [
                    ('Scikit-Learn User Guide', 'https://scikit-learn.org/stable/user_guide.html', 'docs'),
                ]),
                ('intermediate', 'Deep Learning', '[Placeholder] Neural networks, CNNs, and PyTorch training loops.', 'PyTorch, CNNs, Transfer Learning', [
                    ('PyTorch Tutorials', 'https://pytorch.org/tutorials/', 'course'),
                ]),
                ('advanced', 'Edge AI & LLMs', '[Placeholder] Quantization, ONNX runtime, and retrieval pipelines.', 'ONNX, TensorRT, RAG, Fine-tuning', [
                    ('Hugging Face Course', 'https://huggingface.co/learn', 'course'),
                ]),
            ]),
            ('Autonomous Robotics', 'robotics', 'robotics', 'Sensors, actuation, ROS2 middleware, and autonomous navigation.', '⚙️', 3, [
                ('basic', 'Hardware Basics', '[Placeholder] Microcontrollers, motor drivers, and basic circuits.', 'Arduino, PWM, Sensors, Breadboards', [
                    ('Arduino Docs', 'https://docs.arduino.cc/', 'docs'),
                ]),
                ('intermediate', 'ROS2 & Simulation', '[Placeholder] Nodes, topics, TF trees, and Gazebo simulation.', 'ROS2, URDF, Gazebo, Linux', [
                    ('ROS2 Documentation', 'https://docs.ros.org/', 'docs'),
                ]),
                ('advanced', 'SLAM & Control', '[Placeholder] Localization, path planning, and PID control.', 'Nav2, SLAM Toolbox, Kalman Filters', [
                    ('Nav2 Guide', 'https://docs.nav2.org/', 'docs'),
                ]),
            ]),
        ]
        for t_name, t_slug, skill_key, t_desc, icon, order, levels in tracks_spec:
            track, _ = SkillTrack.objects.get_or_create(
                slug=t_slug,
                defaults={'name': t_name, 'skill_key': skill_key, 'description': f'[Placeholder] {t_desc}', 'icon': icon, 'order': order},
            )
            if not track.skill_key:
                track.skill_key = skill_key
                track.save(update_fields=['skill_key'])
            for l_idx, (lvl_key, l_title, l_desc, topics, resources) in enumerate(levels, start=1):
                lvl, _ = SkillLevel.objects.get_or_create(
                    track=track,
                    level=lvl_key,
                    defaults={'title': l_title, 'description': l_desc, 'topics': topics, 'order': l_idx},
                )
                for r_idx, (r_title, r_url, r_type) in enumerate(resources, start=1):
                    SkillResource.objects.get_or_create(
                        level=lvl,
                        title=r_title,
                        defaults={'url': r_url, 'resource_type': r_type, 'description': '[Placeholder] Starter resource', 'order': r_idx},
                    )

        # 6. Projects (10 items to exercise pagination)
        cat_ai, _ = ProjectCategory.objects.get_or_create(slug='ai-ml', defaults={'name': 'AI & ML'})
        cat_rob, _ = ProjectCategory.objects.get_or_create(slug='robotics', defaults={'name': 'Autonomous Robotics'})
        cat_emb, _ = ProjectCategory.objects.get_or_create(slug='embedded-iot', defaults={'name': 'Embedded & IoT'})
        cat_sw, _ = ProjectCategory.objects.get_or_create(slug='research-software', defaults={'name': 'Research & Software'})

        projects_spec = [
            ('Demo Vision Sorter', 'demo-vision-sorter', cat_rob, 'in_progress', True, 'Autonomous Robotics', 'OpenCV,ROS2'),
            ('Demo Campus Air Node', 'demo-campus-air-node', cat_emb, 'completed', True, 'Embedded & IoT', 'ESP32,MQTT'),
            ('Demo Study Copilot', 'demo-study-copilot', cat_ai, 'in_progress', True, 'AI & ML', 'Python,PyTorch'),
            ('Demo Rover Nav Stack', 'demo-rover-nav-stack', cat_rob, 'prototype', False, 'Autonomous Robotics', 'ROS2,Nav2'),
            ('Demo Smart Hydroponics', 'demo-smart-hydroponics', cat_emb, 'planned', False, 'Embedded & IoT', 'Arduino,IoT'),
            ('Demo Gesture Arm', 'demo-gesture-arm', cat_rob, 'completed', False, 'Autonomous Robotics', 'MediaPipe,Servo'),
            ('Demo Lab Inventory App', 'demo-lab-inventory-app', cat_sw, 'completed', False, 'Research & Software', 'Django,PostgreSQL'),
            ('Demo Sign Language Translator', 'demo-sign-translator', cat_ai, 'in_progress', False, 'AI & ML', 'OpenCV,TensorFlow'),
            ('Demo Battery Monitor', 'demo-battery-monitor', cat_emb, 'prototype', False, 'Embedded & IoT', 'STM32,CAN'),
            ('Demo Traffic Sim', 'demo-traffic-sim', cat_sw, 'planned', False, 'Research & Software', 'Python,Unity'),
        ]
        created_projects = []
        for name, slug, cat, status, featured, div_name, tags in projects_spec:
            proj, _ = Project.objects.get_or_create(
                slug=slug,
                defaults={
                    'name': f'{name} [Placeholder]',
                    'category': cat,
                    'status': status,
                    'featured': featured,
                    'division': div_name,
                    'short_description': '[Placeholder] Demo project entry created by seed_demo command.',
                    'full_description': '[Placeholder] Full technical overview, architecture, and lessons learned.',
                    'problem_solved': '[Placeholder] Demonstrates end-to-end engineering workflow.',
                },
            )
            for tag in tags.split(','):
                proj.technologies.add(tag.strip())
            created_projects.append(proj)

        # 7. Ideas (10 items to exercise pagination)
        itype_future, _ = IdeaType.objects.get_or_create(slug='future-project', defaults={'name': 'Future Project', 'order': 1})
        itype_res, _ = IdeaType.objects.get_or_create(slug='research-direction', defaults={'name': 'Research Direction', 'order': 2})
        stages = ['idea', 'research', 'prototype', 'development', 'completed']
        for i in range(1, 11):
            Idea.objects.get_or_create(
                slug=f'demo-idea-{i}',
                defaults={
                    'title': f'Demo Concept #{i} [Placeholder]',
                    'idea_type': itype_future if i % 2 else itype_res,
                    'stage': stages[i % len(stages)],
                    'short_description': f'[Placeholder] Sample roadmap idea #{i} for Omnimatrix.',
                    'full_description': '[Placeholder] Detailed exploration plan, target problem, and prototype milestones.',
                    'tags': 'demo,ai,robotics',
                    'division': 'AI & ML' if i % 2 else 'Autonomous Robotics',
                    'is_active': True,
                },
            )

        # 8. Events across multiple real months (for dynamic month filter + Home Upcoming Competitions)
        et_comp, _ = EventType.objects.get_or_create(slug='competition', defaults={'name': 'Competition', 'order': 1})
        et_work, _ = EventType.objects.get_or_create(slug='workshop', defaults={'name': 'Workshop', 'order': 2})
        et_hack, _ = EventType.objects.get_or_create(slug='hackathon', defaults={'name': 'Hackathon', 'order': 3})

        today = timezone.now().date()
        events_spec = [
            ('Demo Robotics Hackathon', 'demo-robotics-hackathon', et_hack, today + timedelta(days=15), 'Main Auditorium', True),
            ('Demo Autonomous Sorting Challenge', 'demo-sorting-challenge', et_comp, today + timedelta(days=45), 'Robotics Lab', False),
            ('Demo AI & Vision Workshop', 'demo-ai-vision-workshop', et_work, today + timedelta(days=75), 'Seminar Hall B', False),
            ('Demo Embedded Firmware Sprint', 'demo-firmware-sprint', et_hack, today + timedelta(days=105), 'Maker Space', False),
            ('Demo National Bot Qualifier', 'demo-national-bot-qualifier', et_comp, today + timedelta(days=135), 'Innovation Arena', False),
            ('Demo ROS2 Bootcamp', 'demo-ros2-bootcamp', et_work, today - timedelta(days=40), 'Lab 204', False),
            ('Demo Open Build Expo', 'demo-open-build-expo', et_comp, today - timedelta(days=90), 'Central Lawn', False),
        ]
        for name, slug, etype, ev_date, loc, featured in events_spec:
            Event.objects.get_or_create(
                slug=slug,
                defaults={
                    'name': f'{name} [Placeholder]',
                    'event_type': etype,
                    'date': ev_date,
                    'end_date': ev_date + timedelta(days=1),
                    'location': loc,
                    'description': '[Placeholder] Sample event seeded by seed_demo command.',
                    'organizers': 'Omnimatrix Core Team',
                    'featured': featured,
                    'registration_open': ev_date >= today,
                    'max_capacity': 60,
                },
            )

        # 9. Memories (Albums)
        albums_spec = [
            ('Demo Build Sprint 2026', 'demo-build-sprint-2026', 2026, 'projects', 'Highlights from a weekend robotics build sprint.'),
            ('Demo Hackathon Archive', 'demo-hackathon-archive', 2026, 'hackathons', 'Moments from student teams shipping prototypes.'),
            ('Demo Workshop Series', 'demo-workshop-series', 2025, 'workshops', 'Hands-on AI and embedded sessions.'),
            ('Demo Team Retreat', 'demo-team-retreat', 2025, 'team', 'Planning the semester roadmap together.'),
            ('Demo Lab Milestones', 'demo-lab-milestones', 2026, 'milestones', 'Hardware tests and first autonomous runs.'),
            ('Demo Tech Summit', 'demo-tech-summit', 2025, 'events', 'Demos and lightning talks from members.'),
            ('Demo Early Prototypes', 'demo-early-prototypes', 2024, 'behind_the_scenes', 'Our earliest breadboard and chassis builds.'),
        ]
        for title, slug, year, cat, desc in albums_spec:
            album, _ = Album.objects.get_or_create(
                slug=slug,
                defaults={
                    'title': f'{title} [Placeholder]',
                    'year': year,
                    'category': cat,
                    'description': f'[Placeholder] {desc}',
                },
            )
            AlbumSection.objects.get_or_create(album=album, title='Highlights', defaults={'order': 1})

        # 10. Announcements (CommunityUpdate)
        updates_spec = [
            ('Welcome to the New Semester [Placeholder]', 'demo-welcome-semester', 'announcement', 'Applications and project squads are now open across all divisions.'),
            ('Demo Vision Sorter Hits Prototype [Placeholder]', 'demo-vision-milestone', 'new_project', 'Our robotics squad successfully completed the first camera calibration run.'),
            ('Finalist Spot in Regional Bot Expo [Placeholder]', 'demo-regional-finalist', 'achievement', 'Congrats to the team for qualifying with their autonomous sorting rover.'),
            ('ROS2 Study Group Kickoff [Placeholder]', 'demo-ros2-kickoff', 'team_update', 'Weekly beginner-friendly study sessions start this Saturday in Lab 204.'),
        ]
        for title, slug, utype, content in updates_spec:
            CommunityUpdate.objects.get_or_create(
                slug=slug,
                defaults={'title': title, 'update_type': utype, 'content': f'[Placeholder] {content}', 'is_active': True},
            )

        # 11. Queries Placeholder FAQs (8 items)
        from queries.models import FAQ
        faqs_spec = [
            ('Do I need prior coding or robotics experience to join? [Placeholder]', '[Placeholder] Not at all! Beginners from every branch are warmly welcomed. We run starter cohorts matched to our Skill Tracks.', 'joining', 1),
            ('How does the Omnimatrix recruitment process work? [Placeholder]', '[Placeholder] Submit the Join the Matrix form, verify your email, and shortlisted applicants pick an interview slot with our team.', 'joining', 2),
            ('Can I propose my own project idea? [Placeholder]', '[Placeholder] Yes! Use the Submit Your Ideas page. Our team reads every pitch and promotes strong concepts to our public roadmap.', 'projects', 3),
            ('How are members assigned to projects and divisions? [Placeholder]', '[Placeholder] After onboarding, you are matched with a division based on your interests, skill track comfort level, and squad capacity.', 'projects', 4),
            ('Are Omnimatrix workshops open to non-members? [Placeholder]', '[Placeholder] Many of our open seminars, hackathons, and bootcamps are open to all students. Check the Events page for registration details.', 'events', 5),
            ('Can other clubs or startups collaborate with Omnimatrix? [Placeholder]', '[Placeholder] Yes! Submit a query under the Collaboration category with your timeline and goals.', 'collaboration', 6),
            ('What hardware or software tools does the lab provide? [Placeholder]', '[Placeholder] Active members get access to shared microcontrollers, sensors, ROS2 simulation guides, and peer mentorship.', 'technical_help', 7),
            ('How can I contact the team for privacy or data requests? [Placeholder]', '[Placeholder] You can reach us through the contact email listed on the Privacy Policy page or submit a query under Other.', 'other', 8),
        ]
        for question, answer, category, order in faqs_spec:
            FAQ.objects.get_or_create(
                question=question,
                defaults={'answer': answer, 'category': category, 'order': order, 'is_published': True},
            )

        self.stdout.write(self.style.SUCCESS('Successfully seeded [DEMO] placeholder data across all modules!'))
