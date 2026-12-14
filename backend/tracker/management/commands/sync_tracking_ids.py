import json
import uuid
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from tracker.models import TrackingConfiguration, Website


def apply_tracking_ids() -> dict:
    """
    Make each website's public_tracking_id match the ID already published in its GTM
    container (config/tracking_ids.json). Without this, a freshly seeded database generates
    random IDs, /tracker.js on the customer sites sends an unknown website_id, collect/ answers
    404 and Live Visitors / Button Clicks stay at 0.
    """
    path = Path(settings.BASE_DIR) / 'config' / 'tracking_ids.json'
    if not path.exists():
        return {'updated': 0, 'unchanged': 0, 'missing_site': 0, 'conflicts': 0}
    mapping = json.loads(path.read_text(encoding='utf-8'))
    updated = unchanged = missing = conflicts = 0
    for domain, raw_id in mapping.items():
        wanted = uuid.UUID(raw_id)
        site = Website.objects.filter(domain__iexact=domain).first()
        if not site:
            missing += 1
            continue
        cfg, _ = TrackingConfiguration.objects.get_or_create(website=site)
        if cfg.public_tracking_id == wanted:
            unchanged += 1
            continue
        other = TrackingConfiguration.objects.filter(public_tracking_id=wanted).exclude(pk=cfg.pk).first()
        if other:
            conflicts += 1
            continue
        cfg.public_tracking_id = wanted
        cfg.save(update_fields=['public_tracking_id'])
        updated += 1
    return {'updated': updated, 'unchanged': unchanged, 'missing_site': missing, 'conflicts': conflicts}


class Command(BaseCommand):
    help = 'Align each website public_tracking_id with the ID published in its GTM tracker tag.'

    def handle(self, *args, **options):
        r = apply_tracking_ids()
        self.stdout.write(self.style.SUCCESS(
            f"Tracking IDs: {r['updated']} updated, {r['unchanged']} already correct, "
            f"{r['missing_site']} domains not in DB, {r['conflicts']} skipped (ID already used by another site)."
        ))
