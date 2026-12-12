import base64
import hashlib
import json
import os
from typing import Any, Optional
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials

GA_SCOPES = [
    'https://www.googleapis.com/auth/analytics.readonly',
    'https://www.googleapis.com/auth/tagmanager.readonly',
    'https://www.googleapis.com/auth/webmasters.readonly',
]

GTM_WRITE_SCOPES = GA_SCOPES + [
    'https://www.googleapis.com/auth/tagmanager.edit.containers',
    'https://www.googleapis.com/auth/tagmanager.edit.containerversions',
    'https://www.googleapis.com/auth/tagmanager.publish',
]


def _get_fernet() -> Fernet:
    digest = hashlib.sha256(settings.SECRET_KEY.encode('utf-8')).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_token(plain_token: str) -> str:
    if not plain_token:
        return ''
    return _get_fernet().encrypt(plain_token.encode('utf-8')).decode('utf-8')


def decrypt_token(cipher_text: str) -> str:
    if not cipher_text:
        return ''
    try:
        return _get_fernet().decrypt(cipher_text.encode('utf-8')).decode('utf-8')
    except (InvalidToken, ValueError):
        return ''


def get_oauth_client_config() -> Optional[dict[str, Any]]:
    """
    Return Google OAuth 2.0 client_config dict from GOOGLE_OAUTH_CLIENT_SECRETS_FILE
    or GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET environment variables.
    """
    secrets_file = os.getenv('GOOGLE_OAUTH_CLIENT_SECRETS_FILE', '').strip()
    if secrets_file and os.path.exists(secrets_file):
        with open(secrets_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if 'web' in data or 'installed' in data:
            return data

    client_id = os.getenv('GOOGLE_CLIENT_ID', '').strip()
    client_secret = os.getenv('GOOGLE_CLIENT_SECRET', '').strip()
    if client_id and client_secret:
        return {
            'web': {
                'client_id': client_id,
                'client_secret': client_secret,
                'auth_uri': 'https://accounts.google.com/o/oauth2/auth',
                'token_uri': 'https://oauth2.googleapis.com/token',
            }
        }
    return None


def _extract_client_id_secret(client_config: dict[str, Any]) -> tuple[str, str]:
    section = client_config.get('web') or client_config.get('installed') or {}
    return section.get('client_id', ''), section.get('client_secret', '')


def get_google_credentials() -> tuple[Optional[object], Optional[str]]:
    """
    Load Google credentials strictly on the backend from:
    1. Service Account JSON (GOOGLE_APPLICATION_CREDENTIALS)
    2. Encrypted OAuth 2.0 Refresh Token stored in PostgreSQL (GoogleOAuthCredential)
    3. OAuth 2.0 Refresh Token in backend .env (GOOGLE_REFRESH_TOKEN)
    """
    sa_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', '').strip()
    if sa_path:
        if not os.path.exists(sa_path):
            return None, f'GOOGLE_APPLICATION_CREDENTIALS file not found: {sa_path}'
        try:
            creds = service_account.Credentials.from_service_account_file(sa_path, scopes=GA_SCOPES)
            return creds, None
        except Exception as exc:
            return None, f'Invalid Google service account file: {exc}'

    client_config = get_oauth_client_config()
    if client_config:
        client_id, client_secret = _extract_client_id_secret(client_config)

        # Prefer PostgreSQL-stored encrypted refresh token if present
        try:
            from tracker.models import GoogleOAuthCredential

            db_cred = GoogleOAuthCredential.objects.filter(is_active=True).order_by('-updated_at').first()
            if db_cred and db_cred.encrypted_refresh_token:
                refresh_token = decrypt_token(db_cred.encrypted_refresh_token)
                if refresh_token:
                    creds = Credentials(
                        token=None,
                        refresh_token=refresh_token,
                        token_uri='https://oauth2.googleapis.com/token',
                        client_id=client_id,
                        client_secret=client_secret,
                        scopes=db_cred.scopes or GA_SCOPES,
                    )
                    return creds, None
        except Exception:
            pass

        refresh_token = os.getenv('GOOGLE_REFRESH_TOKEN', '').strip()
        if refresh_token:
            try:
                creds = Credentials(
                    token=None,
                    refresh_token=refresh_token,
                    token_uri='https://oauth2.googleapis.com/token',
                    client_id=client_id,
                    client_secret=client_secret,
                    scopes=GA_SCOPES,
                )
                return creds, None
            except Exception as exc:
                return None, f'Invalid Google OAuth credentials: {exc}'

    return None, (
        'Google credentials not configured. Set GOOGLE_CLIENT_ID & GOOGLE_CLIENT_SECRET '
        '(or GOOGLE_OAUTH_CLIENT_SECRETS_FILE) and authorize via OAuth 2.0, or set GOOGLE_APPLICATION_CREDENTIALS.'
    )


def get_google_oauth_status() -> dict[str, Any]:
    """Return safe, non-secret status of Google API / OAuth 2.0 configuration."""
    sa_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', '').strip()
    client_config = get_oauth_client_config()
    creds, err = get_google_credentials()
    account_email = os.getenv('GOOGLE_ACCOUNT_EMAIL', 'honeytranslationmarketing@gmail.com').strip()

    auth_mode = 'unconfigured'
    if sa_path and os.path.exists(sa_path):
        auth_mode = 'service_account'
    elif creds is not None:
        auth_mode = 'oauth2'

    try:
        from tracker.models import GoogleOAuthCredential

        db_cred = GoogleOAuthCredential.objects.filter(is_active=True).order_by('-updated_at').first()
        if db_cred:
            account_email = db_cred.account_email
    except Exception:
        pass

    return {
        'oauth_client_configured': bool(client_config),
        'connected': creds is not None and err is None,
        'auth_mode': auth_mode,
        'account_email': account_email,
        'scopes': GA_SCOPES,
        'error': err or '',
    }


def get_clarity_api_token(env_name: str = 'CLARITY_API_TOKEN', slug: str = '') -> Optional[str]:
    """
    Resolve Microsoft Clarity Data Export API token from backend environment variables.
    Checks in priority order:
    1. Explicit custom env_name on TrackingConfiguration (if not default 'CLARITY_API_TOKEN')
    2. Per-website env var CLARITY_TOKEN_<SLUG_UPPER_UNDERSCORE>
    3. Default CLARITY_API_TOKEN fallback
    """
    if env_name and env_name != 'CLARITY_API_TOKEN':
        custom = os.getenv(env_name, '').strip()
        if custom:
            return custom
    if slug:
        slug_key = 'CLARITY_TOKEN_' + slug.upper().replace('-', '_').replace('.', '_')
        per_site = os.getenv(slug_key, '').strip()
        if per_site:
            return per_site
    token = os.getenv(env_name or 'CLARITY_API_TOKEN', '').strip()
    return token or None
