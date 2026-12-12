from django.core.management.base import BaseCommand
from analytics.services.snapshot_service import sync_all_websites_integrations


class Command(BaseCommand):
    help = 'Sync GA4, GTM, Search Console, and Clarity snapshots into PostgreSQL (rate-limit & lock safe).'

    def add_arguments(self, parser):
        parser.add_argument('--preset', default='30d', help='Date preset: today, yesterday, 7d, 30d, 90d')
        parser.add_argument(
            '--provider',
            default='all',
            choices=['all', 'ga4', 'gtm', 'gsc', 'clarity'],
            help='Sync a specific integration provider or all.',
        )
        parser.add_argument('--website-id', type=int, default=None, help='Sync only a single Website ID.')
        parser.add_argument('--stale-only', action='store_true', help='Skip providers with fresh snapshots.')
        parser.add_argument('--include-clarity', action='store_true', help='Also force-refresh Clarity (10 req/day limit)')
        parser.add_argument('--delay', type=float, default=None, help='Delay in seconds between websites')
        parser.add_argument('--triggered-by', default='scheduler', help='Attribution stored in IntegrationSyncHistory')

    def handle(self, *args, **options):
        res = sync_all_websites_integrations(
            preset=options['preset'],
            force_refresh=True,
            include_clarity=bool(options['include_clarity']),
            delay_seconds=options['delay'],
            provider=options['provider'],
            website_id=options['website_id'],
            stale_only=bool(options['stale_only']),
            triggered_by=options['triggered_by'],
        )
        if res.get('locked'):
            self.stdout.write(self.style.WARNING(res.get('message', 'Sync already running.')))
            return
        self.stdout.write(
            self.style.SUCCESS(
                f"Synced provider={res['provider']} websites={res['synced_websites']} "
                f"skipped={res.get('skipped_websites', 0)} at {res['synced_at']}"
            )
        )
