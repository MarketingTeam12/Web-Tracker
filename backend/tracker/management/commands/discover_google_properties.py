import json
from django.core.management.base import BaseCommand
from analytics.services.google_discovery_service import discover_google_properties


class Command(BaseCommand):
    help = 'Discover GA4, GTM, and Search Console properties and optionally map them to PostgreSQL websites.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Save matched GA4, GTM, and Search Console IDs into PostgreSQL TrackingConfiguration.',
        )

    def handle(self, *args, **options):
        apply_changes = bool(options['apply'])
        result = discover_google_properties(apply_changes=apply_changes)
        if not result.get('connected'):
            self.stderr.write(self.style.ERROR(result.get('error', 'Not connected to Google APIs.')))
            return

        self.stdout.write(
            self.style.SUCCESS(
                f"Discovered -> GA4: {result['ga4_discovered']}, "
                f"GTM: {result['gtm_discovered']}, "
                f"GSC: {result['gsc_discovered']}"
            )
        )
        if apply_changes:
            self.stdout.write(
                self.style.SUCCESS(f"Updated {result['updated_websites_count']} PostgreSQL website configs.")
            )
        else:
            self.stdout.write('Dry run complete. Re-run with --apply to save mappings to PostgreSQL.')

        if result.get('errors'):
            for err in result['errors']:
                self.stderr.write(self.style.WARNING(err))

        matched = [
            m for m in result['matched_websites']
            if m['ga4'] or m['gtm'] or m['gsc_site_url']
        ]
        self.stdout.write(f'Matched websites: {len(matched)} / {len(result["matched_websites"])}')
        self.stdout.write(json.dumps(matched[:5], indent=2))
