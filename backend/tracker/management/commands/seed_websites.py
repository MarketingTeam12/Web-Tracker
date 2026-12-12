from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from tracker.models import TrackingConfiguration, Website

DOMAINS_35 = [
    'honeytranslations.com',
    'honeytranslations.in',
    'honeytranslation.in',
    'honeytranslations.co.in',
    'honeytranslations.ae',
    'honeyuniversal.com',
    'hanioo.cn',
    'hanioo.co.uk',
    'hanioo.us',
    'hanioo.ch',
    'hanioo.de',
    'hanioo.nl',
    'hanioo.co.za',
    'hanioo.cz',
    'hanioo.at',
    'hanioo.ad',
    'hanioo.cv',
    'hanioo.bz',
    'hanioo.com',
    'hanioo.in',
    'hanioo.pw',
    'hanioo.cc',
    'hanioo.co.nz',
    'hanioo.li',
    'honeyautomations.com',
    'honeytranslation.com',
    'honeytranslation.co.in',
    'honeystudyabroad.com',
    'honeyattestation.com',
    'hanioo.me',
    'hanioo.co.in',
    'hanioo.pl',
    'hanioo.app',
    'hanioo.org',
    'hanioo.tw',
]


def format_name(domain: str) -> str:
    base, tld = domain.split('.', 1)
    pretty = (
        base.replace('honeytranslations', 'Honey Translations')
        .replace('honeytranslation', 'Honey Translation')
        .replace('honeyuniversal', 'Honey Universal')
        .replace('honeyautomations', 'Honey Automations')
        .replace('honeystudyabroad', 'Honey Study Abroad')
        .replace('honeyattestation', 'Honey Attestation')
        .replace('hanioo', 'Hanioo')
    )
    return f'{pretty} ({tld.upper()})'


def infer_language(domain: str) -> str:
    if domain == 'hanioo.in':
        return 'English'
    if domain.endswith(('.cn', '.tw')):
        return 'Chinese'
    if domain.endswith(('.de', '.at', '.ch')):
        return 'German'
    if domain.endswith('.nl'):
        return 'Dutch'
    if domain.endswith('.cz'):
        return 'Czech'
    if domain.endswith('.pl'):
        return 'Polish'
    if domain.endswith('.ae'):
        return 'Arabic / English'
    return 'English'


class Command(BaseCommand):
    help = 'Seed the 35 unique Website Traker domains and default roles'

    def handle(self, *args, **options):
        created_count = 0
        for domain in DOMAINS_35:
            website, created = Website.objects.get_or_create(
                domain=domain,
                defaults={
                    'name': format_name(domain),
                    'url': f'https://{domain}',
                    'language': infer_language(domain),
                    'status': 'Unknown',
                },
            )
            if domain == 'hanioo.in' and website.language != 'English':
                website.language = 'English'
                website.save(update_fields=['language'])

            TrackingConfiguration.objects.get_or_create(website=website)
            if created:
                created_count += 1

        for role_name in ('Developer', 'Manager', 'Viewer'):
            Group.objects.get_or_create(name=role_name)

        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded {created_count} new websites (total: {Website.objects.count()}).'
            )
        )
