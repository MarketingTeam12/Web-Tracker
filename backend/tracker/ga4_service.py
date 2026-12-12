"""
Google Analytics 4 (GA4) Data API integration skeleton.

Service account credentials stay strictly on the Django backend (configured via
GA4_SERVICE_ACCOUNT_FILE in .env) and are never exposed to the React frontend.
"""

import os
from typing import Any


def is_ga4_configured() -> bool:
    cred_path = os.getenv('GA4_SERVICE_ACCOUNT_FILE', '').strip()
    return bool(cred_path and os.path.exists(cred_path))


def fetch_ga4_property_metrics(property_id: str, start_date: str, end_date: str) -> dict[str, Any]:
    """
    Placeholder for future google-analytics-data BetaAnalyticsDataClient call.
    Returns an explicit not-connected status until credentials are configured.
    """
    if not property_id:
        return {'connected': False, 'reason': 'GA4 Property ID is not configured.'}

    if not is_ga4_configured():
        return {
            'connected': False,
            'reason': 'GA4_SERVICE_ACCOUNT_FILE is not configured on the backend.',
        }

    # Future implementation:
    # from google.analytics.data_v1beta import BetaAnalyticsDataClient
    # client = BetaAnalyticsDataClient.from_service_account_json(os.getenv('GA4_SERVICE_ACCOUNT_FILE'))
    return {
        'connected': True,
        'property_id': property_id,
        'start_date': start_date,
        'end_date': end_date,
        'metrics': {},
    }
