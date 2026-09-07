import os
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError

from library.demo_pdf import make_pdf
from library.models import Bookmark, Comment, Course, Rating, Resource
from library.services import create_resource


class Command(BaseCommand):
    help = 'Create clearly marked original demonstration data in a development database only.'

    def add_arguments(self, parser):
        parser.add_argument('--allow-demo-data', action='store_true', required=True)

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError('Demo seeding is forbidden when debug is disabled.')
        User = get_user_model()
        password = os.getenv('DEMO_PASSWORD') or secrets.token_urlsafe(18)
        users = []
        for username in ['demo_admin', 'demo_alice', 'demo_bob']:
            existing = User.objects.filter(username=username).first()
            if existing:
                users.append(existing)
                self.stdout.write(f'{username}: retained existing account and password')
                continue
            if username == 'demo_admin':
                user = User.objects.create_superuser(username=username, password=password)
            else:
                user = User.objects.create_user(username=username, password=password)
            users.append(user)
            self.stdout.write(f'{username}: {password}')
        admin_user, alice, bob = users
        courses = [Course.objects.get_or_create(code=code, defaults={'name': name})[0] for code, name in [
            ('DEMO-DB', 'Database Systems (demo)'), ('DEMO-ML', 'Machine Learning (demo)'), ('DEMO-MATH', 'Linear Algebra (demo)'),
        ]]
        samples = [
            ('Relational design, one relationship at a time', 0, 'A concise walkthrough of keys, relationships, and normalization.', ['database', 'revision'], ['Relational design: original demonstration notes.', 'A foreign key references an existing parent record.', 'A unique constraint prevents duplicate relationships.', 'Normalization separates independent facts and reduces update anomalies.']),
            ('A practical guide to SQL joins', 0, 'Inner joins, left joins, and the surprisingly important missing row.', ['sql', 'study-guide'], ['SQL joins: original demonstration notes.', 'An inner join returns rows satisfying the join condition.', 'A left join preserves unmatched rows from the left relation.', 'Aggregating several one-to-many joins can multiply rows.']),
            ('Gradient descent without the guesswork', 1, 'From a loss function to an update step, with the intuition in between.', ['machine-learning', 'notes'], ['Gradient descent: original demonstration notes.', 'Optimize parameters by moving against the gradient of a loss function.', 'The learning rate controls the size of each update.', 'A very large step can diverge; a small step may converge slowly.']),
            ('Vectors, spaces, and a change of perspective', 2, 'A gentle refresher on linear independence and basis vectors.', ['linear-algebra', 'revision'], ['Linear algebra: original demonstration notes.', 'A basis spans a vector space and is linearly independent.', 'Changing basis changes coordinates, not the underlying vector.', 'Eigenvectors preserve their direction under a linear transformation.']),
            ('数据库事务与并发控制', 0, '从原子性、外键到并发控制：数据库学习笔记。Original synthetic demo.', ['数据库', 'transactions'], ['Transactions: original demonstration notes.', 'Atomicity makes a group of changes succeed or fail together.', 'Row locks coordinate conflicting updates.', 'Always keep slow file parsing outside database transactions.']),
            ('My next study session', 1, 'Private original demo notes. These must not appear on the shared shelf.', ['private-demo'], ['Private planning: original demonstration notes.', 'Private sentinel: hidden-kiwifruit.', 'Review regression and revisit the gradient descent exercises.']),
        ]
        for index, (title, course_index, description, tags, lines) in enumerate(samples):
            if Resource.objects.filter(owner__in=users, title=title).exists():
                continue
            owner = alice if index % 2 == 0 else bob
            resource = create_resource(owner, {'title': title, 'description': description, 'course_id': courses[course_index].pk, 'tags': tags + ['demo'], 'visibility': 'private' if index == 5 else 'public'}, SimpleUploadedFile(f'demo-notes-{index + 1}.pdf', make_pdf(lines), content_type='application/pdf'))
            if resource.visibility == 'public':
                other = bob if owner == alice else alice
                Rating.objects.create(user=other, resource=resource, score=5 if index % 2 == 0 else 4)
                Comment.objects.create(author=other, resource=resource, body='Original demo feedback: the explanation is easy to follow.')
                Bookmark.objects.create(user=admin_user, resource=resource)
        self.stdout.write(self.style.SUCCESS('Demo data ready. Run the worker to extract the original PDF text. Never use demo credentials for a real pilot.'))
