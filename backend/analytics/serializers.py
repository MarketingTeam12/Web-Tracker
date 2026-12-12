from typing import Any
from .services.heatmap_service import get_clarity_heatmap_links


def sanitize_website_config(site: dict[str, Any]) -> dict[str, Any]:
    """Return safe public website analytics configuration without any secrets."""
    ga4_id = str(site.get('ga4_property_id', '')).strip()
    gtm_id = str(site.get('gtm_container_id', '')).strip()
    clarity_id = str(site.get('clarity_project_id', '')).strip()
    gsc_url = str(site.get('gsc_site_url', '')).strip()
    return {
        'website_id': site.get('website_id'),
        'website_name': site.get('website_name', ''),
        'domain': site.get('domain', ''),
        'enabled': bool(site.get('enabled', True)),
        'ga4_property_id': ga4_id,
        'ga4_measurement_id': site.get('ga4_measurement_id', ''),
        'gtm_account_id': site.get('gtm_account_id', ''),
        'gtm_container_id': gtm_id,
        'clarity_project_id': clarity_id,
        'gsc_site_url': gsc_url,
        'ga4_configured': bool(ga4_id),
        'gtm_configured': bool(gtm_id),
        'clarity_configured': bool(clarity_id),
        'gsc_configured': bool(gsc_url),
        'heatmaps': get_clarity_heatmap_links(site),
    }
