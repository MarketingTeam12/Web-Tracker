import json
from urllib.parse import urlparse
from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from ..services.live_tracking_service import (
    get_activity_feed,
    get_live_visitors,
    get_storage_backend_name,
    get_tracking_overview,
    get_website_buttons,
    get_website_forms,
    get_website_pages,
    record_button_click,
    record_form_submit,
    record_heartbeat,
    record_pageview,
    record_session_end,
)
from ..services.website_config_service import get_all_websites, get_website_by_id

BOT_KEYWORDS = ('bot', 'crawler', 'spider', 'headless', 'slurp', 'bingpreview')
MAX_PAYLOAD_BYTES = 16384


def _is_bot(request) -> bool:
    ua = (request.META.get('HTTP_USER_AGENT') or '').lower()
    return any(k in ua for k in BOT_KEYWORDS)


def _origin_valid(request, site: dict) -> bool:
    if settings.DEBUG:
        return True
    origin = request.headers.get('Origin') or request.headers.get('Referer') or ''
    if not origin:
        return True
    host = (urlparse(origin).hostname or '').lower()
    domain = str(site.get('domain', '')).lower()
    return host == domain or host.endswith(f'.{domain}')


def _rate_limited(request, website_id: str) -> bool:
    ip = request.META.get('REMOTE_ADDR', 'unknown')
    key = f'wt_trk_rl:{website_id}:{ip}'
    count = cache.get(key, 0)
    if count >= 180:
        return True
    cache.set(key, count + 1, timeout=60)
    return False


def _parse_and_validate(request):
    if len(request.body or b'') > MAX_PAYLOAD_BYTES:
        return None, None, Response({'error': 'Payload too large'}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
    if _is_bot(request):
        return None, None, Response({'ignored': True, 'reason': 'bot'}, status=status.HTTP_200_OK)

    data = request.data
    if not data and request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            return None, None, Response({'error': 'Invalid JSON'}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(data, (bytes, str)):
        try:
            data = json.loads(data)
        except Exception:
            return None, None, Response({'error': 'Invalid JSON'}, status=status.HTTP_400_BAD_REQUEST)

    website_id = str((data or {}).get('website_id', '')).strip()
    if not website_id:
        return None, None, Response({'error': 'website_id is required'}, status=status.HTTP_400_BAD_REQUEST)

    site = get_website_by_id(website_id)
    if not site:
        return None, None, Response({'error': 'Unknown website_id'}, status=status.HTTP_404_NOT_FOUND)
    if not site.get('tracking_enabled', site.get('enabled', True)):
        return None, None, Response({'ignored': True, 'reason': 'disabled'}, status=status.HTTP_200_OK)
    if not _origin_valid(request, site):
        return None, None, Response({'error': 'Origin not allowed'}, status=status.HTTP_403_FORBIDDEN)
    if _rate_limited(request, website_id):
        return None, None, Response({'error': 'Rate limit exceeded'}, status=status.HTTP_429_TOO_MANY_REQUESTS)

    return site, data, None


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def tracking_pageview_view(request):
    site, data, err = _parse_and_validate(request)
    if err:
        return err
    return Response(record_pageview(site, data), status=status.HTTP_201_CREATED)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def tracking_heartbeat_view(request):
    site, data, err = _parse_and_validate(request)
    if err:
        return err
    return Response(record_heartbeat(site, data))


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def tracking_button_click_view(request):
    site, data, err = _parse_and_validate(request)
    if err:
        return err
    return Response(record_button_click(site, data), status=status.HTTP_201_CREATED)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def tracking_form_submit_view(request):
    site, data, err = _parse_and_validate(request)
    if err:
        return err
    return Response(record_form_submit(site, data), status=status.HTTP_201_CREATED)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def tracking_session_end_view(request):
    site, data, err = _parse_and_validate(request)
    if err:
        return err
    return Response(record_session_end(site, data))


@api_view(['GET'])
def tracking_live_visitors_view(request):
    website = request.query_params.get('website', '').strip()
    visitors = get_live_visitors(website)
    return Response({
        'online_count': len(visitors),
        'storage_backend': get_storage_backend_name(),
        'visitors': visitors,
    })


@api_view(['GET'])
def tracking_activity_view(request):
    website = request.query_params.get('website', '').strip()
    event_type = request.query_params.get('event_type', '').strip()
    return Response({'activity': get_activity_feed(website, event_type)})


@api_view(['GET'])
def tracking_overview_view(request):
    return Response(get_tracking_overview(get_all_websites()))


@api_view(['GET'])
def tracking_website_detail_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    slug = site.get('slug', site.get('domain', ''))
    return Response({
        'website': site,
        'live_visitors': get_live_visitors(slug),
        'pages': get_website_pages(slug),
        'buttons': get_website_buttons(slug),
        'forms': get_website_forms(slug),
    })


@api_view(['GET'])
def tracking_website_buttons_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    slug = site.get('slug', site.get('domain', ''))
    return Response({'website_id': slug, 'buttons': get_website_buttons(slug)})


@api_view(['GET'])
def tracking_website_pages_view(request, website_id: str):
    site = get_website_by_id(website_id)
    if not site:
        return Response({'error': 'Website not found'}, status=status.HTTP_404_NOT_FOUND)
    slug = site.get('slug', site.get('domain', ''))
    return Response({'website_id': slug, 'pages': get_website_pages(slug)})
