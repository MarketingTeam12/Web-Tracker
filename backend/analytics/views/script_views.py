import os
from django.http import HttpResponse

WEBSITE_TRACKER_JS_TEMPLATE = r"""(function () {
  if (window.__WT_LIVE_INIT__) return;
  window.__WT_LIVE_INIT__ = true;

  var script = document.currentScript || document.querySelector('script[data-website-id]');
  if (!script) return;

  var websiteId = script.getAttribute('data-website-id');
  if (!websiteId) return;

  var apiBase = "__API_BASE__";
  if (!apiBase) {
    try { apiBase = new URL(script.src).origin; } catch (e) { apiBase = window.location.origin; }
  }

  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'wt-' + Math.random().toString(36).slice(2) + '-' + Date.now();
  }

  var visitorKey = 'wt_anon_vid_' + websiteId;
  var visitorId = localStorage.getItem(visitorKey);
  if (!visitorId) {
    visitorId = uuid();
    localStorage.setItem(visitorKey, visitorId);
  }

  var sessionKey = 'wt_anon_sid_' + websiteId;
  var sessionId = sessionStorage.getItem(sessionKey);
  var isNewSession = false;
  if (!sessionId) {
    sessionId = uuid();
    sessionStorage.setItem(sessionKey, sessionId);
    isNewSession = true;
  }

  var landingPage = sessionStorage.getItem('wt_lp_' + websiteId) || (window.location.pathname + window.location.search);
  sessionStorage.setItem('wt_lp_' + websiteId, landingPage);

  function getDevice() {
    var ua = navigator.userAgent;
    if (/iPad|Tablet/i.test(ua)) return 'Tablet';
    if (/Mobi|Android|iPhone/i.test(ua)) return 'Mobile';
    return 'Desktop';
  }

  function getBrowser() {
    var ua = navigator.userAgent;
    if (ua.indexOf('Edg') > -1) return 'Edge';
    if (ua.indexOf('Chrome') > -1) return 'Chrome';
    if (ua.indexOf('Firefox') > -1) return 'Firefox';
    if (ua.indexOf('Safari') > -1) return 'Safari';
    return 'Browser';
  }

  function post(path, extra, useBeacon) {
    if (window.WT_CONSENT === false) return;
    var payload = Object.assign({
      website_id: websiteId,
      visitor_id: visitorId,
      session_id: sessionId,
      event_id: uuid(),
      page_url: window.location.pathname + window.location.search,
      page_title: document.title,
      landing_page: landingPage,
      device_type: getDevice(),
      browser: getBrowser(),
      visibility: document.visibilityState
    }, extra || {});

    var url = apiBase + '/api/tracking/' + path;
    var body = JSON.stringify(payload);
    if (useBeacon && navigator.sendBeacon) {
      navigator.sendBeacon(url, new Blob([body], { type: 'application/json' }));
      return;
    }
    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body,
      keepalive: !!useBeacon
    }).catch(function () {});
  }

  var lastTrackedUrl = '';
  function trackPageView(newSess) {
    var currentUrl = window.location.pathname + window.location.search;
    if (currentUrl === lastTrackedUrl) return;
    lastTrackedUrl = currentUrl;
    post('pageview/', { is_new_session: !!newSess });
  }

  trackPageView(isNewSession);

  // SPA navigation support
  var origPush = history.pushState;
  history.pushState = function () {
    origPush.apply(this, arguments);
    setTimeout(function () { trackPageView(false); }, 50);
  };
  var origReplace = history.replaceState;
  history.replaceState = function () {
    origReplace.apply(this, arguments);
    setTimeout(function () { trackPageView(false); }, 50);
  };
  window.addEventListener('popstate', function () { trackPageView(false); });

  // 15-second heartbeat
  setInterval(function () {
    post('heartbeat/');
  }, 15000);

  document.addEventListener('visibilitychange', function () {
    post('heartbeat/');
  });

  window.addEventListener('pagehide', function () {
    post('session-end/', {}, true);
  });

  // Explicit button click tracking via data-track-button + tel/whatsapp/mailto links
  document.addEventListener('click', function (e) {
    var el = e.target && e.target.closest ? e.target.closest('[data-track-button], a, button') : null;
    if (!el) return;
    var explicitId = el.getAttribute('data-track-button');
    var href = (el.getAttribute('href') || '').toLowerCase();
    var text = (el.innerText || el.getAttribute('aria-label') || '').trim().slice(0, 80);

    var btnId = explicitId || '';
    var btnName = text || explicitId || '';
    if (!btnId) {
      if (href.indexOf('tel:') === 0) { btnId = 'call-now'; btnName = text || 'Call Now'; }
      else if (href.indexOf('wa.me') > -1 || href.indexOf('whatsapp') > -1) { btnId = 'whatsapp'; btnName = text || 'WhatsApp'; }
      else if (href.indexOf('mailto:') === 0) { btnId = 'email'; btnName = text || 'Email'; }
      else if (el.tagName === 'BUTTON' && text) { btnId = text.toLowerCase().replace(/[^a-z0-9]+/g, '-'); }
    }
    if (!btnId) return;

    post('button-click/', {
      button_id: btnId,
      button_name: btnName || btnId
    });
  });

  // Public helper for confirmed form submission callbacks (no form field values collected)
  window.wtTrackFormSuccess = function (formId, formName) {
    post('form-submit/', {
      form_id: formId || 'form',
      form_name: formName || formId || 'Form Submission',
      submission_status: 'success'
    }, true);
  };

  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form || form.getAttribute('data-wt-manual-confirm') === '1') return;
    var fId = form.getAttribute('data-track-form') || form.getAttribute('id') || 'website-form';
    var fName = form.getAttribute('data-tracker-form') || form.getAttribute('name') || fId;
    window.wtTrackFormSuccess(fId, fName);
  });
})();
"""


def website_tracker_js_view(request):
    host = request.get_host().lower()
    if host.startswith('127.0.0.1') or host.startswith('localhost'):
        configured = request.build_absolute_uri('/').rstrip('/')
    else:
        configured = os.getenv('TRACKING_API_BASE_URL', '').strip().rstrip('/') or request.build_absolute_uri('/').rstrip('/')
    js = WEBSITE_TRACKER_JS_TEMPLATE.replace('__API_BASE__', configured)
    return HttpResponse(js, content_type='application/javascript; charset=utf-8')
