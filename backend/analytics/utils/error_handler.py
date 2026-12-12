from typing import Any


def build_service_status(
    configured: bool,
    connected: bool,
    error: str = '',
    data: Any = None,
    last_fetched: str = '',
    reporting_period: str = '',
) -> dict[str, Any]:
    return {
        'configured': configured,
        'connected': connected,
        'status': 'Connected' if connected else ('Error' if configured and error else 'Not Configured'),
        'error': error,
        'last_fetched': last_fetched,
        'reporting_period': reporting_period,
        'data': data,
    }
