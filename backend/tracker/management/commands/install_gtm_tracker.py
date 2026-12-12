import time
from django.core.management.base import BaseCommand, CommandError
from googleapiclient.discovery import build
from analytics.services.snapshot_service import run_with_retry
from analytics.utils.authentication import get_google_credentials
from tracker.models import TrackingConfiguration

TAG_NAME = 'Website Tracker - First Party'


class Command(BaseCommand):
    help = (
        'Safely install (and optionally publish) the first-party /tracker.js Custom HTML tag '
        'across GTM-connected websites. Defaults to dry-run preview.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--base-url',
            required=True,
            help='Permanent HTTPS backend URL, e.g. https://tracker-api.yourdomain.com',
        )
        parser.add_argument(
            '--domain',
            default='',
            help='Optional single domain to target (default: all GTM-configured websites)',
        )
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Create/update the Custom HTML tag in GTM workspaces (otherwise dry-run).',
        )
        parser.add_argument(
            '--publish',
            action='store_true',
            help='Also create a container version and publish it live (requires --apply).',
        )

    def handle(self, *args, **options):
        base_url = options['base_url'].strip().rstrip('/')
        if not base_url.startswith('https://') or '127.0.0.1' in base_url or 'localhost' in base_url:
            raise CommandError('--base-url must be a public https:// URL (never localhost/127.0.0.1).')

        apply_changes = bool(options['apply'])
        publish_live = bool(options['publish'])
        if publish_live and not apply_changes:
            raise CommandError('--publish requires --apply.')

        qs = TrackingConfiguration.objects.select_related('website').exclude(gtm_container_id='').order_by('website__id')
        if options['domain']:
            qs = qs.filter(website__domain=options['domain'].strip().lower())

        configs = list(qs)
        if not configs:
            self.stdout.write(self.style.WARNING('No matching GTM-configured websites found.'))
            return

        if not apply_changes:
            self.stdout.write(f'DRY RUN: Would install /tracker.js ({base_url}) on {len(configs)} GTM containers:')
            for cfg in configs:
                self.stdout.write(
                    f' - {cfg.website.domain} ({cfg.gtm_container_id}) -> id={cfg.public_tracking_id}'
                )
            self.stdout.write('Re-run with --apply (and optionally --publish) once GTM write OAuth is authorized.')
            return

        creds, err = get_google_credentials()
        if err or not creds:
            raise CommandError(err or 'Google credentials unavailable.')

        service = build('tagmanager', 'v2', credentials=creds, cache_discovery=False)

        for idx, cfg in enumerate(configs):
            domain = cfg.website.domain
            acc_id = cfg.gtm_account_id.strip()
            cont_pub_id = cfg.gtm_container_id.strip()
            pub_id = str(cfg.public_tracking_id)
            html_snippet = (
                f'<script\n'
                f'  src="{base_url}/tracker.js?id={pub_id}"\n'
                f'  data-website-id="{pub_id}"\n'
                f'  async\n'
                f'></script>'
            )

            try:
                if not acc_id:
                    self.stdout.write(self.style.WARNING(f'SKIP {domain}: missing gtm_account_id'))
                    continue

                conts = run_with_retry(
                    lambda a=acc_id: service.accounts().containers().list(parent=f'accounts/{a}').execute()
                ).get('container', [])
                matched = next(
                    (c for c in conts if c.get('publicId') == cont_pub_id or c.get('containerId') == cont_pub_id),
                    None,
                )
                if not matched:
                    self.stdout.write(self.style.WARNING(f'SKIP {domain}: container {cont_pub_id} not found'))
                    continue

                workspaces = run_with_retry(
                    lambda p=matched['path']: service.accounts().containers().workspaces().list(parent=p).execute()
                ).get('workspace', [])
                if not workspaces:
                    self.stdout.write(self.style.WARNING(f'SKIP {domain}: no workspace found'))
                    continue
                ws_path = workspaces[0]['path']

                tags = run_with_retry(
                    lambda p=ws_path: service.accounts().containers().workspaces().tags().list(parent=p).execute()
                ).get('tag', [])
                existing = next((t for t in tags if t.get('name') == TAG_NAME), None)

                # Built-in GTM All Pages trigger ID is 2147479553
                tag_body = {
                    'name': TAG_NAME,
                    'type': 'html',
                    'parameter': [
                        {'type': 'template', 'key': 'html', 'value': html_snippet},
                        {'type': 'boolean', 'key': 'supportDocumentWrite', 'value': 'false'},
                    ],
                    'firingTriggerId': ['2147479553'],
                }

                if existing:
                    existing_html = next(
                        (p.get('value', '') for p in existing.get('parameter', []) if p.get('key') == 'html'),
                        '',
                    )
                    if existing_html == html_snippet:
                        self.stdout.write(f'OK (already up-to-date): {domain} ({cont_pub_id})')
                    else:
                        run_with_retry(
                            lambda p=existing['path'], b=tag_body: service.accounts()
                            .containers()
                            .workspaces()
                            .tags()
                            .update(path=p, body=b)
                            .execute()
                        )
                        self.stdout.write(self.style.SUCCESS(f'UPDATED: {domain} ({cont_pub_id})'))
                else:
                    run_with_retry(
                        lambda p=ws_path, b=tag_body: service.accounts()
                        .containers()
                        .workspaces()
                        .tags()
                        .create(parent=p, body=b)
                        .execute()
                    )
                    self.stdout.write(self.style.SUCCESS(f'CREATED: {domain} ({cont_pub_id})'))

                if publish_live:
                    ver = run_with_retry(
                        lambda p=ws_path: service.accounts()
                        .containers()
                        .workspaces()
                        .create_version(path=p, body={'name': 'Website Tracker First-Party Tag'})
                        .execute()
                    )
                    ver_path = (ver.get('containerVersion') or {}).get('path')
                    if ver_path:
                        run_with_retry(
                            lambda vp=ver_path: service.accounts()
                            .containers()
                            .versions()
                            .publish(path=vp)
                            .execute()
                        )
                        self.stdout.write(self.style.SUCCESS(f'PUBLISHED: {domain} ({cont_pub_id})'))

            except Exception as exc:
                self.stderr.write(self.style.ERROR(f'ERROR {domain}: {exc}'))

            if idx < len(configs) - 1:
                time.sleep(2.5)
