import json
import uuid
from pathlib import Path
from django.conf import settings
from django.test import TestCase
from tracker.management.commands.sync_tracking_ids import apply_tracking_ids
from tracker.models import TrackingConfiguration, Website


class SyncTrackingIdsTests(TestCase):
    def test_ids_match_gtm_mapping(self):
        mapping = json.loads((Path(settings.BASE_DIR) / 'config' / 'tracking_ids.json').read_text())
        domain, wanted = next(iter(mapping.items()))
        site = Website.objects.create(name='T', domain=domain, url=f'https://{domain}')
        cfg, _ = TrackingConfiguration.objects.get_or_create(website=site)
        self.assertNotEqual(str(cfg.public_tracking_id), wanted)
        apply_tracking_ids()
        cfg.refresh_from_db()
        self.assertEqual(str(cfg.public_tracking_id), wanted)
        self.assertEqual(apply_tracking_ids()['updated'], 0)
