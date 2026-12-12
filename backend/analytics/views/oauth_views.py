import os
from django.core.cache import cache
from django.http import HttpResponse, HttpResponseRedirect
from google_auth_oauthlib.flow import Flow
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from tracker.models import ActivityLog, GoogleOAuthCredential
from tracker.permissions import IsDeveloperOrReadOnly
from ..services.google_discovery_service import discover_google_properties
from ..utils.authentication import (
    GA_SCOPES,
    GTM_WRITE_SCOPES,
    encrypt_token,
    get_google_oauth_status,
    get_oauth_client_config,
)

OAUTH_STATE_PREFIX = 'wt_google_oauth_state:'


def _build_redirect_uri(request) -> str:
    configured = os.getenv('GOOGLE_OAUTH_REDIRECT_URI', '').strip()
    if configured:
        return configured
    return request.build_absolute_uri('/api/analytics/google/oauth/callback/')


@api_view(['GET'])
def google_oauth_status_view(request):
    return Response(get_google_oauth_status())


@api_view(['GET'])
@permission_classes([IsDeveloperOrReadOnly])
def google_oauth_start_view(request):
    client_config = get_oauth_client_config()
    if not client_config:
        return Response(
            {
                'error': (
                    'OAuth client not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET '
                    '(or GOOGLE_OAUTH_CLIENT_SECRETS_FILE) in backend/.env.'
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    redirect_uri = _build_redirect_uri(request)
    include_gtm_write = request.query_params.get('gtm_write') in ('1', 'true', 'yes')
    scopes = GTM_WRITE_SCOPES if include_gtm_write else GA_SCOPES
    flow = Flow.from_client_config(client_config, scopes=scopes, redirect_uri=redirect_uri)
    auth_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent',
    )
    cache.set(
        f'{OAUTH_STATE_PREFIX}{state}',
        {
            'redirect_uri': redirect_uri,
            'code_verifier': getattr(flow, 'code_verifier', None),
            'scopes': scopes,
        },
        timeout=600,
    )
    if request.query_params.get('redirect') in ('1', 'true', 'yes'):
        return HttpResponseRedirect(auth_url)
    return Response({'authorization_url': auth_url, 'redirect_uri': redirect_uri})


@api_view(['GET'])
@permission_classes([AllowAny])
def google_oauth_callback_view(request):
    err = request.query_params.get('error')
    if err:
        return HttpResponse(
            f'<h3>Google OAuth Authorization Cancelled / Failed</h3><p>{err}</p>',
            status=400,
        )

    state = request.query_params.get('state', '')
    code = request.query_params.get('code', '')
    cached = cache.get(f'{OAUTH_STATE_PREFIX}{state}') if state else None
    if not code or not cached:
        return HttpResponse(
            '<h3>Invalid or expired OAuth state</h3><p>Please restart authorization from the backend.</p>',
            status=400,
        )
    cache.delete(f'{OAUTH_STATE_PREFIX}{state}')

    client_config = get_oauth_client_config()
    if not client_config:
        return HttpResponse('<h3>OAuth client configuration missing in backend/.env</h3>', status=500)

    flow = Flow.from_client_config(
        client_config,
        scopes=cached.get('scopes') or GA_SCOPES,
        state=state,
        redirect_uri=cached['redirect_uri'],
        code_verifier=cached.get('code_verifier'),
    )
    flow.fetch_token(code=code)
    creds = flow.credentials

    if not creds.refresh_token:
        return HttpResponse(
            '<h3>No refresh token returned</h3>'
            '<p>Revoke prior app access at myaccount.google.com/permissions and retry with prompt=consent.</p>',
            status=400,
        )

    account_email = os.getenv('GOOGLE_ACCOUNT_EMAIL', 'honeytranslationmarketing@gmail.com').strip()
    GoogleOAuthCredential.objects.update_or_create(
        account_email=account_email,
        defaults={
            'encrypted_refresh_token': encrypt_token(creds.refresh_token),
            'scopes': list(creds.scopes or GA_SCOPES),
            'is_active': True,
        },
    )

    ActivityLog.objects.create(
        website=None,
        website_name='Google Cloud OAuth',
        action='Google OAuth 2.0 Connected',
        category='Settings',
        actor='Developer',
        details=f'Authorized Google APIs for {account_email}.',
    )

    return HttpResponse(
        '<!doctype html><html><body style="font-family:sans-serif;padding:2rem;">'
        '<h2>Google OAuth 2.0 Connected</h2>'
        f'<p>Authorized account: <strong>{account_email}</strong></p>'
        '<p>Refresh token encrypted and saved in PostgreSQL. You can close this tab and run property discovery.</p>'
        '</body></html>'
    )


@api_view(['POST'])
@permission_classes([IsDeveloperOrReadOnly])
def google_discover_view(request):
    apply_changes = bool(request.data.get('apply', False))
    result = discover_google_properties(apply_changes=apply_changes)
    if apply_changes and result.get('connected'):
        ActivityLog.objects.create(
            website=None,
            website_name='Google Cloud Discovery',
            action='Mapped Google Properties to Websites',
            category='Settings',
            actor=request.headers.get('X-User-Role', 'Developer'),
            details=(
                f"GA4: {result.get('ga4_discovered', 0)}, "
                f"GTM: {result.get('gtm_discovered', 0)}, "
                f"GSC: {result.get('gsc_discovered', 0)}, "
                f"Updated: {result.get('updated_websites_count', 0)}"
            ),
        )
    return Response(result)
