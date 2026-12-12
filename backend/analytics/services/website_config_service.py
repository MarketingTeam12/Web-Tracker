import json
import os
from pathlib import Path
from typing import Any, Optional
from django.conf import settings

CONFIG_PATH = Path(settings.BASE_DIR) / 'config' / 'analytics_websites.json'


def load_analytics_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {'google_account': '', 'websites': []}
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


def _site_to_dict(site, cfg) -> dict[str, Any]:
    slug = site.slug or site.domain.lower().replace('.', '-')
    return {
        'website_id': site.id,
        'website_name': site.name,
        'domain': site.domain,
        'slug': slug,
        'website_url': site.url,
        'ga4_property_id': (cfg.ga4_property_id if cfg else '') or '',
        'ga4_measurement_id': (cfg.ga4_measurement_id if cfg else '') or '',
        'gtm_account_id': (cfg.gtm_account_id if cfg else '') or '',
        'gtm_container_id': (cfg.gtm_container_id if cfg else '') or '',
        'gsc_site_url': (cfg.gsc_site_url if cfg else '') or '',
        'clarity_project_id': (cfg.clarity_project_id if cfg else '') or '',
        'clarity_api_token_env': (cfg.clarity_api_token_env if cfg else '') or 'CLARITY_API_TOKEN',
        'clarity_dashboard_url': (cfg.clarity_dashboard_url if cfg else '') or '',
        'enabled': True,
        'tracking_enabled': bool(cfg.tracking_enabled) if cfg else False,
    }


def get_all_websites() -> list[dict[str, Any]]:
    from tracker.models import Website

    qs = Website.objects.prefetch_related('tracking_configs').order_by('id')
    if qs.exists():
        return [_site_to_dict(site, site.tracking_configs.first()) for site in qs]
    return load_analytics_config().get('websites', [])


def get_website_by_id(website_id: Any) -> Optional[dict[str, Any]]:
    target = str(website_id).strip().lower()
    for site in get_all_websites():
        if (
            str(site.get('website_id', '')).lower() == target
            or str(site.get('slug', '')).lower() == target
            or str(site.get('domain', '')).lower() == target
        ):
            return site
    return None


def get_google_account() -> str:
    from tracker.models import GoogleOAuthCredential

    cred = GoogleOAuthCredential.objects.filter(is_active=True).order_by('-updated_at').first()
    if cred:
        return cred.account_email
    env_email = os.getenv('GOOGLE_ACCOUNT_EMAIL', '').strip()
    if env_email:
        return env_email
    return load_analytics_config().get('google_account', 'honeytranslationmarketing@gmail.com')
