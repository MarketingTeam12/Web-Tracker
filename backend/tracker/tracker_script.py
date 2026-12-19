from django.http import HttpResponse

TRACKER_JS = r"""(function () {
  if (window.__WT_INITIALIZED__) return;
  window.__WT_INITIALIZED__ = true;

  var currentScript = document.currentScript;
  var attrScript = (currentScript && currentScript.getAttribute('data-website-id'))
    ? currentScript
    : document.querySelector('script[data-website-id]');

  var websiteId = (attrScript && attrScript.getAttribute('data-website-id')) || window.WT_WEBSITE_ID || '';
  if (!websiteId && currentScript && currentScript.src) {
    try {
      websiteId = new URL(currentScript.src).searchParams.get('id') || '';
    } catch (e) {}
  }
  if (!websiteId) return;

  var baseUrl;
  try {
    var srcUrl = (currentScript && currentScript.src) || (attrScript && (attrScript.src || attrScript.getAttribute('data-gtmsrc'))) || '';
    baseUrl = srcUrl ? new URL(srcUrl).origin : window.location.origin;
  } catch (e) {
    baseUrl = window.location.origin;
  }

  var collectUrl = baseUrl + '/api/website-traker/collect/';
  var configUrl = baseUrl + '/api/website-traker/widget/config/?website_id=' + encodeURIComponent(websiteId);
  var chatStartUrl = baseUrl + '/api/website-traker/chat/public/start/';
  var chatMsgUrl = baseUrl + '/api/website-traker/chat/public/message/';

  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    return 'wt-' + Math.random().toString(36).slice(2) + '-' + Date.now();
  }

  function getSessionId() {
    var key = 'wt_sid_' + websiteId;
    var sid = sessionStorage.getItem(key);
    if (!sid) {
      sid = uuid();
      sessionStorage.setItem(key, sid);
    }
    return sid;
  }

  function getVisitorToken() {
    var key = 'wt_vt_' + websiteId;
    var vt = localStorage.getItem(key);
    if (!vt) {
      vt = uuid();
      localStorage.setItem(key, vt);
    }
    return vt;
  }

  function getDeviceType() {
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

  function getOS() {
    var ua = navigator.userAgent;
    if (ua.indexOf('Windows') > -1) return 'Windows';
    if (ua.indexOf('Mac') > -1) return 'macOS';
    if (ua.indexOf('Android') > -1) return 'Android';
    if (ua.indexOf('iPhone') > -1 || ua.indexOf('iPad') > -1) return 'iOS';
    if (ua.indexOf('Linux') > -1) return 'Linux';
    return 'Other';
  }

  var sessionId = getSessionId();
  var visitorToken = getVisitorToken();
  var landingPage = sessionStorage.getItem('wt_lp_' + websiteId) || window.location.pathname;
  sessionStorage.setItem('wt_lp_' + websiteId, landingPage);

  var urlParams = new URLSearchParams(window.location.search);
  var refHost = 'direct';
  var hasExternalRef = false;
  try {
    if (document.referrer) {
      var parsedRef = new URL(document.referrer).hostname.toLowerCase().replace(/^www\./, '');
      var curHost = window.location.hostname.toLowerCase().replace(/^www\./, '');
      if (parsedRef && parsedRef !== curHost) {
        refHost = parsedRef;
        hasExternalRef = true;
      }
    }
  } catch (e) {}
  var source = urlParams.get('utm_source') || refHost;
  var medium = urlParams.get('utm_medium') || (hasExternalRef ? 'referral' : '(none)');

  function sendEvent(eventType, extra, useBeacon) {
    if (window.WT_CONSENT === false) return;
    var payload = Object.assign({
      website_id: websiteId,
      session_id: sessionId,
      visitor_token: visitorToken,
      event_id: uuid(),
      event_type: eventType,
      page_url: window.location.pathname + window.location.search,
      page_title: document.title,
      landing_page: landingPage,
      referrer: document.referrer || '',
      source: source,
      medium: medium,
      device_type: getDeviceType(),
      browser: getBrowser(),
      os: getOS()
    }, extra || {});

    var body = JSON.stringify(payload);
    if (useBeacon && navigator.sendBeacon) {
      navigator.sendBeacon(collectUrl, new Blob([body], { type: 'application/json' }));
      return;
    }
    fetch(collectUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body,
      keepalive: true
    }).catch(function () {});
  }

  // Initial visitor & page view (with SPA navigation & duplicate guard)
  if (!sessionStorage.getItem('wt_opened_' + websiteId)) {
    sessionStorage.setItem('wt_opened_' + websiteId, '1');
    sendEvent('visitor_opened');
  }
  var lastTrackedUrl = '';
  function trackPageView() {
    var currentUrl = window.location.pathname + window.location.search;
    if (currentUrl === lastTrackedUrl) return;
    lastTrackedUrl = currentUrl;
    sendEvent('page_view');
  }
  trackPageView();

  var origPush = history.pushState;
  history.pushState = function () {
    origPush.apply(this, arguments);
    setTimeout(trackPageView, 50);
  };
  var origReplace = history.replaceState;
  history.replaceState = function () {
    origReplace.apply(this, arguments);
    setTimeout(trackPageView, 50);
  };
  window.addEventListener('popstate', function () {
    setTimeout(trackPageView, 50);
  });

  // Heartbeat every 25s
  var idleTimer;
  function resetIdle() {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(function () {
      sendEvent('visitor_idle');
    }, 120000);
  }
  ['mousemove', 'keydown', 'scroll', 'click'].forEach(function (ev) {
    window.addEventListener(ev, resetIdle, { passive: true });
  });
  resetIdle();

  setInterval(function () {
    if (document.visibilityState === 'visible') {
      sendEvent('heartbeat');
    }
  }, 15000);

  document.addEventListener('visibilitychange', function () {
    sendEvent('heartbeat');
  });

  window.addEventListener('pagehide', function () {
    sendEvent('visitor_left', {}, true);
  });

  // Track configured buttons, intent links & click coordinates for in-app heatmap
  var lastClickKey = '';
  var lastClickAt = 0;
  document.addEventListener('click', function (e) {
    var xPct = Math.max(0, Math.min(100, Math.round((e.clientX / Math.max(window.innerWidth, 1)) * 100)));
    var yPct = Math.max(0, Math.min(100, Math.round((e.clientY / Math.max(window.innerHeight, 1)) * 100)));
    var target = e.target && e.target.closest ? e.target.closest('a, button, [data-tracker-button], [data-tracker-event], [data-track-button]') : null;
    var rawTag = (e.target && e.target.tagName ? e.target.tagName.toLowerCase() : 'area');

    if (!target) {
      sendEvent('heatmap_click', {
        element_label: rawTag,
        metadata: { x_pct: xPct, y_pct: yPct }
      });
      return;
    }

    var trackerButton = target.getAttribute('data-tracker-button') || target.getAttribute('data-track-button');
    var customEvent = target.getAttribute('data-tracker-event');
    var href = (target.getAttribute('href') || '').toLowerCase();
    var label = (target.innerText || target.getAttribute('aria-label') || '').trim().slice(0, 80);
    var meta = { x_pct: xPct, y_pct: yPct };
    if (trackerButton) meta.button_id = trackerButton;

    // Prevent duplicate event submissions from a single click
    var clickKey = (trackerButton || customEvent || href || label || rawTag);
    var nowMs = Date.now();
    if (clickKey === lastClickKey && (nowMs - lastClickAt) < 350) {
      return;
    }
    lastClickKey = clickKey;
    lastClickAt = nowMs;

    if (trackerButton) {
      sendEvent('button_click', { element_label: label || trackerButton, metadata: meta });
    } else if (href.indexOf('tel:') === 0) {
      sendEvent('phone_click', { element_label: label || href, metadata: meta });
    } else if (href.indexOf('wa.me') > -1 || href.indexOf('whatsapp') > -1) {
      sendEvent('whatsapp_click', { element_label: label || 'WhatsApp', metadata: meta });
    } else if (href.indexOf('mailto:') === 0) {
      sendEvent('email_click', { element_label: label || href, metadata: meta });
    } else if (customEvent) {
      sendEvent('button_click', { element_label: customEvent, metadata: meta });
    } else {
      sendEvent('heatmap_click', { element_label: label || rawTag, metadata: meta });
    }
  }, true); // capture phase: still fires when the site stops click propagation

  // Track scroll depth milestones (25%, 50%, 75%, 100%)
  var sentMilestones = {};
  window.addEventListener('scroll', function () {
    var docH = Math.max(document.documentElement.scrollHeight - window.innerHeight, 1);
    var pct = Math.min(100, Math.round((window.scrollY / docH) * 100));
    [25, 50, 75, 100].forEach(function (m) {
      if (pct >= m && !sentMilestones[m]) {
        sentMilestones[m] = true;
        sendEvent('scroll_depth', { element_label: m + '%', metadata: { depth_pct: m } });
      }
    });
  }, { passive: true });

  // Track form submissions safely (never passwords/cards)
  var lastFormSig = '';
  var lastFormAt = 0;
  document.addEventListener('submit', function (e) {
    var form = e.target;
    if (!form || form.getAttribute('data-wt-chat-form') === '1') return;

    var nameEl = form.querySelector('input[name*="name" i], input[autocomplete="name"]');
    var emailEl = form.querySelector('input[type="email"], input[name*="email" i]');
    var phoneEl = form.querySelector('input[type="tel"], input[name*="phone" i], input[name*="mobile" i]');
    var formType = form.getAttribute('data-tracker-form') || 'Contact Form';
    var nameVal = nameEl ? nameEl.value.trim().slice(0, 120) : '';
    var emailVal = emailEl ? emailEl.value.trim().slice(0, 180) : '';
    var phoneVal = phoneEl ? phoneEl.value.trim().slice(0, 40) : '';
    var sig = formType + '|' + nameVal + '|' + emailVal + '|' + phoneVal;
    var nowMs = Date.now();
    if (sig === lastFormSig && (nowMs - lastFormAt) < 5000) return;
    lastFormSig = sig;
    lastFormAt = nowMs;

    sendEvent('form_submit', {
      form_type: formType,
      name: nameVal,
      email: emailVal,
      phone: phoneVal
    }, true);
  });

  // Load Live Chat Widget if enabled
  fetch(configUrl)
    .then(function (r) { return r.json(); })
    .then(function (cfg) {
      if (cfg && cfg.chat_enabled) {
        initChatWidget(cfg);
      }
    })
    .catch(function () {});

  function initChatWidget(cfg) {
    var convKey = 'wt_conv_' + websiteId;
    var conversationId = localStorage.getItem(convKey) || '';
    var ws = null;
    var isOpen = false;

    var btn = document.createElement('button');
    btn.type = 'button';
    btn.innerHTML = '💬';
    btn.setAttribute('aria-label', 'Open live chat');
    btn.style.cssText = 'position:fixed;bottom:20px;right:20px;z-index:99999;width:56px;height:56px;border-radius:9999px;border:none;cursor:pointer;background:linear-gradient(135deg,#2563eb,#0a1630);color:#fff;font-size:24px;box-shadow:0 10px 25px rgba(10,22,48,0.28);';

    var box = document.createElement('div');
    box.style.cssText = 'display:none;position:fixed;bottom:86px;right:20px;z-index:99999;width:340px;max-width:calc(100vw - 32px);height:440px;background:#fff;border-radius:16px;box-shadow:0 16px 40px rgba(10,22,48,0.22);border:1px solid #e2e8f0;flex-direction:column;overflow:hidden;font-family:system-ui,sans-serif;';

    box.innerHTML =
      '<div style="background:linear-gradient(135deg,#2563eb,#0a1630);color:#fff;padding:14px 16px;display:flex;justify-content:space-between;align-items:center;">' +
        '<div><div style="font-weight:700;font-size:14px;">' + (cfg.website_name || 'Live Support') + '</div><div style="font-size:11px;opacity:.85;">Sales Team Live Chat</div></div>' +
        '<button type="button" id="wt-chat-close" style="background:none;border:none;color:#fff;font-size:18px;cursor:pointer;">✕</button>' +
      '</div>' +
      '<div id="wt-chat-msgs" style="flex:1;padding:12px;overflow-y:auto;background:#f8fafc;display:flex;flex-direction:column;gap:8px;font-size:13px;"></div>' +
      '<form data-wt-chat-form="1" id="wt-chat-form" style="display:flex;gap:8px;padding:10px;border-top:1px solid #e2e8f0;background:#fff;">' +
        '<input id="wt-chat-input" type="text" placeholder="Type your message..." style="flex:1;border:1px solid #cbd5e1;border-radius:10px;padding:8px 10px;font-size:13px;outline:none;" />' +
        '<button type="submit" style="background:#2563eb;color:#fff;border:none;border-radius:10px;padding:8px 14px;font-size:13px;font-weight:600;cursor:pointer;">Send</button>' +
      '</form>';

    document.body.appendChild(btn);
    document.body.appendChild(box);

    var msgsEl = box.querySelector('#wt-chat-msgs');
    var formEl = box.querySelector('#wt-chat-form');
    var inputEl = box.querySelector('#wt-chat-input');
    var closeEl = box.querySelector('#wt-chat-close');

    function appendMsg(sender, text) {
      var div = document.createElement('div');
      div.style.cssText = sender === 'visitor'
        ? 'align-self:flex-end;background:#2563eb;color:#fff;padding:8px 12px;border-radius:12px 12px 2px 12px;max-width:80%;'
        : 'align-self:flex-start;background:#fff;color:#212121;border:1px solid #e2e8f0;padding:8px 12px;border-radius:12px 12px 12px 2px;max-width:80%;';
      div.textContent = text;
      msgsEl.appendChild(div);
      msgsEl.scrollTop = msgsEl.scrollHeight;
    }

    appendMsg('agent', cfg.welcome_message || 'Hi! How can we help?');

    function connectWs(cid) {
      if (!cid || ws) return;
      var wsProto = baseUrl.indexOf('https:') === 0 ? 'wss:' : 'ws:';
      var wsHost = new URL(baseUrl).host;
      ws = new WebSocket(wsProto + '//' + wsHost + '/ws/website-traker/chat/' + cid + '/');
      ws.onmessage = function (ev) {
        try {
          var d = JSON.parse(ev.data);
          if (d.type === 'chat.message' && d.sender_type === 'agent') {
            appendMsg('agent', d.message);
          }
        } catch (e) {}
      };
      ws.onclose = function () { ws = null; };
    }

    btn.onclick = function () {
      isOpen = !isOpen;
      box.style.display = isOpen ? 'flex' : 'none';
      if (isOpen && conversationId) connectWs(conversationId);
    };
    closeEl.onclick = function () {
      isOpen = false;
      box.style.display = 'none';
    };

    formEl.onsubmit = function (e) {
      e.preventDefault();
      var text = (inputEl.value || '').trim();
      if (!text) return;
      inputEl.value = '';
      appendMsg('visitor', text);

      if (!conversationId) {
        fetch(chatStartUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            website_id: websiteId,
            session_id: sessionId,
            visitor_token: visitorToken,
            message: text
          })
        })
          .then(function (r) { return r.json(); })
          .then(function (res) {
            if (res && res.conversation_id) {
              conversationId = res.conversation_id;
              localStorage.setItem(convKey, conversationId);
              connectWs(conversationId);
            }
          });
      } else {
        fetch(chatMsgUrl, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            conversation_id: conversationId,
            visitor_token: visitorToken,
            message: text
          })
        });
      }
    };
  }
})();
"""


def tracker_js_view(request):
    import json as _json
    site_id = request.GET.get('id', '').strip()
    prefix = f'window.WT_WEBSITE_ID={_json.dumps(site_id)};\n' if site_id else ''
    return HttpResponse(prefix + TRACKER_JS, content_type='application/javascript; charset=utf-8')


def test_visitor_view(request):
    from django.conf import settings
    from django.http import Http404
    from .models import TrackingConfiguration
    if not settings.DEBUG:
        raise Http404('Test visitor page is only available in DEBUG mode.')
    requested_domain = request.GET.get('domain', 'honeytranslations.com').strip()
    configs = list(TrackingConfiguration.objects.select_related('website').order_by('website__id'))
    config = next((c for c in configs if c.website.domain == requested_domain), None)
    if not config and configs:
        config = configs[0]
    pub_id = str(config.public_tracking_id) if config else ''
    domain = config.website.domain if config else 'hanioo.in'
    options_html = ''.join(
        f'<option value="{c.website.domain}" {"selected" if c.website.domain == domain else ""}>{c.website.domain}</option>'
        for c in configs
    )

    from analytics.services.website_config_service import get_all_websites
    analytics_site = next((w for w in get_all_websites() if w.get('domain') == domain), {})
    gtm_id = str(analytics_site.get('gtm_container_id', '') or (config.gtm_container_id if config else '')).strip()
    ga4_meas_id = str(analytics_site.get('ga4_measurement_id', '') or (config.ga4_measurement_id if config else '')).strip()
    clarity_id = str(analytics_site.get('clarity_project_id', '') or (config.clarity_project_id if config else '')).strip()

    head_scripts = []
    if gtm_id:
        head_scripts.append(
            f'<script async src="https://www.googletagmanager.com/gtm.js?id={gtm_id}"></script>\n'
            f'    <script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag("js",new Date());</script>'
        )
    if ga4_meas_id:
        head_scripts.append(
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={ga4_meas_id}"></script>\n'
            f'    <script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag("js",new Date());gtag("config","{ga4_meas_id}");</script>'
        )
    if clarity_id:
        head_scripts.append(
            '<script type="text/javascript">(function(c,l,a,r,i,t,y){c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};'
            't=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;'
            f'y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);}})(window,document,"clarity","script","{clarity_id}");</script>'
        )
    gtm_head = '\n    '.join(head_scripts)

    html = f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <title>Test Visitor — {domain}</title>
    {gtm_head}
  </head>
  <body style="font-family:system-ui,sans-serif;max-width:640px;margin:48px auto;padding:20px;">
    <h2>Test Visitor Page ({domain})</h2>
    <div style="margin-bottom:14px;">
      <label style="font-size:13px;color:#475569;">Switch Website: </label>
      <select onchange="window.location.href='/test-visitor/?domain=' + encodeURIComponent(this.value);" style="padding:6px 10px;border:1px solid #cbd5e1;border-radius:8px;">
        {options_html}
      </select>
    </div>
    <p style="color:#475569;">Use this page to test live visitors, form leads, and live chat in Website Tracker.</p>
    <form data-tracker-form="Request a Quote" onsubmit="event.preventDefault(); document.getElementById('msg').textContent='Form submitted! Check Leads & Notifications in Website Tracker.';" style="display:grid;gap:10px;padding:16px;border:1px solid #e2e8f0;border-radius:12px;">
      <input name="name" placeholder="Your Name" style="padding:8px;border:1px solid #cbd5e1;border-radius:8px;" />
      <input type="email" name="email" placeholder="Email" style="padding:8px;border:1px solid #cbd5e1;border-radius:8px;" />
      <input type="tel" name="phone" placeholder="Phone" style="padding:8px;border:1px solid #cbd5e1;border-radius:8px;" />
      <button type="submit" style="padding:10px;background:#2563eb;color:#fff;border:none;border-radius:8px;font-weight:600;cursor:pointer;">Submit Quote Form</button>
      <div id="msg" style="color:#059669;font-size:13px;"></div>
    </form>
    <div style="margin-top:16px;display:flex;flex-wrap:wrap;gap:8px;">
      <button type="button" data-tracker-button="contact-us" onclick="document.getElementById('btn-msg').textContent='Contact Us button clicked — event tracked successfully.';" style="padding:8px 14px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;cursor:pointer;">Contact Us</button>
      <button type="button" data-tracker-button="get-quote" onclick="document.getElementById('btn-msg').textContent='Get Quote button clicked — event tracked successfully.';" style="padding:8px 14px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;cursor:pointer;">Get Quote</button>
      <a href="https://wa.me/919999999999" data-tracker-button="whatsapp" onclick="event.preventDefault(); document.getElementById('btn-msg').textContent='WhatsApp button clicked — event tracked successfully.';" style="padding:8px 14px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;text-decoration:none;color:#212121;">WhatsApp</a>
      <a href="tel:+919999999999" data-tracker-button="call-now" onclick="event.preventDefault(); document.getElementById('btn-msg').textContent='Call Now button clicked — event tracked successfully.';" style="padding:8px 14px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;text-decoration:none;color:#212121;">Call Now</a>
    </div>
    <div id="btn-msg" style="margin-top:10px;color:#059669;font-size:13px;font-weight:500;"></div>
    <p style="margin-top:16px;color:#64748b;font-size:13px;">Click the blue chat icon in the bottom-right corner to send a live message to the sales team.</p>
    <script src="/tracker.js" data-website-id="{pub_id}" async></script>
  </body>
</html>"""
    return HttpResponse(html, content_type='text/html; charset=utf-8')
