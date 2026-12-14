import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from tracker.models import TrackingConfiguration, Website


class Command(BaseCommand):
    help = 'Backfill slugs and analytics IDs from config/analytics_websites.json into PostgreSQL (non-destructive).'

    def handle(self, *args, **options):
        json_path = Path(settings.BASE_DIR) / 'config' / 'analytics_websites.json'
        by_domain = {}
        if json_path.exists():
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            for item in data.get('websites', []):
                domain = str(item.get('domain', '')).strip().lower()
                if domain:
                    by_domain[domain] = item

        updated_sites = 0
        updated_configs = 0

        for site in Website.objects.all().order_by('id'):
            if not site.slug:
                site.slug = site.domain.lower().replace('.', '-')
                site.save(update_fields=['slug'])
                updated_sites += 1

            cfg, _ = TrackingConfiguration.objects.get_or_create(website=site)
            src = by_domain.get(site.domain.lower())
            if not src:
                continue

            changed = []
            field_map = {
                'ga4_property_id': 'ga4_property_id',
                'ga4_measurement_id': 'ga4_measurement_id',
                'gtm_account_id': 'gtm_account_id',
                'gtm_container_id': 'gtm_container_id',
                'gsc_site_url': 'gsc_site_url',
                'clarity_project_id': 'clarity_project_id',
                'clarity_api_token_env': 'clarity_api_token_env',
                'clarity_dashboard_url': 'clarity_dashboard_url',
            }
            for model_field, json_key in field_map.items():
                incoming = str(src.get(json_key, '') or '').strip()
                current = str(getattr(cfg, model_field, '') or '').strip()
                if incoming and (not current or (model_field == 'clarity_api_token_env' and current == 'CLARITY_API_TOKEN' and incoming != current)):
                    setattr(cfg, model_field, incoming)
                    changed.append(model_field)

            if changed:
                cfg.save(update_fields=changed)
                updated_configs += 1

        from .sync_tracking_ids import apply_tracking_ids
        apply_tracking_ids()

        self.stdout.write(
            self.style.SUCCESS(
                f'PostgreSQL sync complete: {updated_sites} slugs updated, {updated_configs} tracking configs enriched.'
            )
        )
