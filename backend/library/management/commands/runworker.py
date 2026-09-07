import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from library.worker import process_one


class Command(BaseCommand):
    help = 'Process the PostgreSQL PDF queue. Run one worker initially.'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true')

    def handle(self, *args, **options):
        self.stdout.write('CourseShelf PDF worker started.')
        try:
            while True:
                close_old_connections()
                processed = process_one()
                if options['once']:
                    break
                if not processed:
                    time.sleep(2)
        except KeyboardInterrupt:
            self.stdout.write('Worker stopped; unfinished leases can be recovered.')
