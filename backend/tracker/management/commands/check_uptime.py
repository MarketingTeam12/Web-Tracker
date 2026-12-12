from django.core.management.base import BaseCommand
from tracker.models import Website
from tracker.services import check_website_uptime


class Command(BaseCommand):
    help = 'Run uptime checks for tracked websites (ready for scheduled cron / Task Scheduler)'

    def add_arguments(self, parser):
        parser.add_argument(
            '--limit',
            type=int,
            default=0,
            help='Optional limit on number of websites to check (0 = all)',
        )

    def handle(self, *args, **options):
        qs = Website.objects.all()
        limit = options['limit']
        if limit > 0:
            qs = qs[:limit]

        total = qs.count()
        self.stdout.write(f'Checking {total} websites...')
        for site in qs:
            updated = check_website_uptime(site, actor='Scheduled Monitor')
            self.stdout.write(
                f' - {updated.domain}: {updated.status} '
                f'(HTTP {updated.http_status_code or "—"}, {updated.response_time or "—"} ms)'
            )
        self.stdout.write(self.style.SUCCESS('Uptime check run complete.'))
