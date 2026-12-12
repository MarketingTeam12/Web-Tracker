/**
 * Resolves the HTTP API base URL and WebSocket base URL for Django/Daphne endpoints.
 *
 * Uses VITE_API_BASE_URL (default http://127.0.0.1:8000) and VITE_WS_BASE_URL
 * (default ws://127.0.0.1:8000) in local dev so requests target Django on port 8000.
 * When served over HTTPS (e.g., ngrok or production), avoids mixed-content blocks
 * by falling back to same-origin relative API paths / wss://${window.location.host}
 * if an insecure http:// or ws:// URL was configured.
 */
export function getApiBaseUrl(): string {
  const configured = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim().replace(/\/+$/, '');
  const isHttps = typeof window !== 'undefined' && window.location.protocol === 'https:';

  if (configured) {
    if (isHttps && configured.startsWith('http://')) {
      return '';
    }
    return configured;
  }

  return '';
}

export function getWsBaseUrl(): string {
  const configured = (import.meta.env.VITE_WS_BASE_URL as string | undefined)?.trim().replace(/\/+$/, '');
  const isHttps = typeof window !== 'undefined' && window.location.protocol === 'https:';

  if (configured) {
    if (isHttps && configured.startsWith('ws://')) {
      return `wss://${window.location.host}`;
    }
    return configured;
  }

  if (typeof window !== 'undefined') {
    if (isHttps) {
      return `wss://${window.location.host}`;
    }
    return `ws://${window.location.hostname || '127.0.0.1'}:8000`;
  }

  return 'ws://127.0.0.1:8000';
}

export function buildWsUrl(path: string): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${getWsBaseUrl()}${normalizedPath}`;
}
