import { useEffect, useState } from 'react';
import { Activity, RefreshCw, Users } from 'lucide-react';
import { apiClient, trackingApi } from '../api/client';
import { useRealtime } from '../context/RealtimeContext';

interface TrackingVisitor {
  website_slug: string;
  website_name: string;
  domain: string;
  visitor_id: string;
  session_id: string;
  current_page: string;
  device_type: string;
  browser: string;
  entry_time: string;
  last_activity: string;
  status: string;
}

interface ActivityEvent {
  id: string;
  domain: string;
  event_type: string;
  message: string;
  page_url: string;
  timestamp: string;
}

function formatActivityMessage(ev: ActivityEvent): string {
  // Show the website domain before the page path: "Page viewed (hanioo.cc/about.php)".
  const path = ((ev.page_url || '/').split('?')[0]) || '/';
  let base = ev.message || '';
  if (base.endsWith(`(${path})`)) base = base.slice(0, -`(${path})`.length).trimEnd();
  if (!ev.domain) return ev.message;
  return `${base} (${ev.domain}${path})`.trim();
}

function formatEventType(raw: string): string {
  const clean = (raw || '').replace(/_/g, ' ').trim().toLowerCase();
  if (!clean) return 'Event';
  if (clean === 'heatmap click') return 'Heatmap Clicks';
  return clean.charAt(0).toUpperCase() + clean.slice(1);
}

function getEventBadgeClass(eventType: string): string {
  const map: Record<string, string> = {
    visitor_opened: 'border-emerald-200 bg-emerald-50 text-emerald-700',
    page_view: 'border-blue-200 bg-blue-50 text-[#2563eb]',
    button_click: 'border-indigo-200 bg-indigo-50 text-indigo-700',
    heatmap_click: 'border-purple-200 bg-purple-50 text-purple-700',
    phone_click: 'border-teal-200 bg-teal-50 text-teal-700',
    whatsapp_click: 'border-teal-200 bg-teal-50 text-teal-700',
    email_click: 'border-teal-200 bg-teal-50 text-teal-700',
    form_submit: 'border-green-200 bg-green-50 text-green-700',
    confirmed_lead: 'border-green-200 bg-green-50 text-green-700',
    scroll_depth: 'border-sky-200 bg-sky-50 text-sky-700',
    visitor_idle: 'border-amber-200 bg-amber-50 text-amber-700',
    visitor_left: 'border-rose-200 bg-rose-50 text-rose-700',
  };
  return map[eventType] || 'border-slate-200 bg-slate-100 text-slate-700';
}

export function LiveVisitorsPage() {
  const { liveVisitors, liveActivities, wsConnected, refreshLiveVisitors } = useRealtime();
  const [activityFeed, setActivityFeed] = useState<ActivityEvent[]>([]);
  const [storageBackend, setStorageBackend] = useState<string>('postgresql');
  const [websiteFilter, setWebsiteFilter] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<'All' | 'Active' | 'Idle' | 'Offline'>('All');

  const loadTracking = async () => {
    try {
      const [actRes, pgEventsRes] = await Promise.all([
        trackingApi.get<{ activity: ActivityEvent[] }>('/activity/', {
          params: websiteFilter ? { website: websiteFilter } : {},
        }),
        apiClient.get<
          Array<{
            id: number;
            domain: string;
            event_type: string;
            element_label: string;
            page_url: string;
            created_at: string;
          }>
        >('/events/'),
      ]);
      setStorageBackend('postgresql');
      const friendlyLabels: Record<string, (label: string) => string> = {
        visitor_opened: () => 'New visitor arrived',
        page_view: () => 'Page viewed',
        button_click: (lbl) => (lbl ? `Clicked "${lbl}"` : 'Button clicked'),
        heatmap_click: (lbl) => (lbl ? `Heatmap Clicks: "${lbl}"` : 'Heatmap Clicks'),
        phone_click: () => 'Phone link clicked',
        whatsapp_click: () => 'WhatsApp link clicked',
        email_click: () => 'Email link clicked',
        form_submit: () => 'Lead form submitted',
        confirmed_lead: () => 'Lead form submitted',
        visitor_idle: () => 'Visitor became idle',
        visitor_left: () => 'Visitor left page',
        scroll_depth: (lbl) => (lbl ? `Scrolled ${lbl}` : 'Scrolled page'),
      };
      const pgFeed: ActivityEvent[] = (pgEventsRes.data || []).map((ev) => {
        const cleanPath = (ev.page_url || '/').split('?')[0] || '/';
        const formatter = friendlyLabels[ev.event_type];
        const baseMsg = formatter
          ? formatter(ev.element_label)
          : ev.event_type.replace(/_/g, ' ');
        return {
          id: `pg-${ev.id}`,
          domain: ev.domain,
          event_type: ev.event_type,
          message: cleanPath !== '/' ? `${baseMsg} (${cleanPath})` : baseMsg,
          page_url: cleanPath,
          timestamp: ev.created_at,
        };
      });
      const mergedFeed = [...liveActivities, ...pgFeed, ...(actRes.data.activity || [])]
        .filter((item, idx, arr) => arr.findIndex((x) => x.id === item.id) === idx)
        .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
      setActivityFeed(mergedFeed.slice(0, 50));
    } catch {
      // ignore if backend offline
    }
  };

  useEffect(() => {
    loadTracking();
  }, [websiteFilter, liveVisitors.length, liveActivities.length]);

  const mergedVisitors: TrackingVisitor[] = Array.from(
    new Map(
      liveVisitors.map((lv) => [
        lv.session_id,
        {
          website_slug: lv.domain.replace(/\./g, '-'),
          website_name: lv.website_name,
          domain: lv.domain,
          visitor_id: lv.session_id,
          session_id: lv.session_id,
          current_page: lv.current_page,
          device_type: lv.device_type,
          browser: lv.browser,
          entry_time: lv.first_seen,
          last_activity: lv.last_heartbeat,
          status: lv.status === 'Active' ? 'Online' : lv.status,
        },
      ])
    ).values()
  );

  const filtered = mergedVisitors.filter((v) => {
    const matchesSite = !websiteFilter || v.domain === websiteFilter || v.website_slug === websiteFilter;
    const normStatus = v.status === 'Online' ? 'Active' : v.status === 'Inactive' ? 'Idle' : v.status;
    const matchesStatus = statusFilter === 'All' || normStatus === statusFilter;
    return matchesSite && matchesStatus;
  });

  const uniqueDomains = Array.from(new Set(mergedVisitors.map((v) => v.domain)));

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold text-[#212121]">Live Visitors</h1>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                wsConnected ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
              }`}
            >
              <span className={`h-2 w-2 rounded-full ${wsConnected ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'}`} />
              {wsConnected ? 'Live WebSocket' : 'Reconnecting'}
            </span>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600">
              {storageBackend === 'postgresql' ? 'Live Database' : 'Live Memory'}
            </span>
          </div>
          <p className="text-sm text-slate-500">
            Real-time visitors across connected websites (15s heartbeat, 60s active window)
          </p>
        </div>

        <button
          type="button"
          onClick={() => {
            refreshLiveVisitors();
            loadTracking();
          }}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#212121] hover:border-[#2563eb]"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="flex items-center justify-between rounded-2xl border border-slate-200 p-4">
          <div>
            <p className="text-xs text-slate-500">Currently Online</p>
            <p className="mt-1 text-2xl font-bold text-emerald-600">
              {mergedVisitors.filter((v) => v.status === 'Online' || v.status === 'Active').length}
            </p>
          </div>
          <Users className="h-6 w-6 text-emerald-600" />
        </div>
        <div className="flex items-center justify-between rounded-2xl border border-slate-200 p-4">
          <div>
            <p className="text-xs text-slate-500">Inactive / Idle</p>
            <p className="mt-1 text-2xl font-bold text-amber-600">
              {mergedVisitors.filter((v) => v.status === 'Inactive' || v.status === 'Idle').length}
            </p>
          </div>
          <Activity className="h-6 w-6 text-amber-500" />
        </div>
        <div className="flex items-center justify-between rounded-2xl border border-slate-200 p-4">
          <div>
            <p className="text-xs text-slate-500">Total Live Sessions</p>
            <p className="mt-1 text-2xl font-bold text-[#2563eb]">{mergedVisitors.length}</p>
          </div>
          <Users className="h-6 w-6 text-[#2563eb]" />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="flex gap-2">
          {(['All', 'Active', 'Idle', 'Offline'] as const).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold ${
                statusFilter === st ? 'bg-[#2563eb] text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              {st}
            </button>
          ))}
        </div>

        <select
          value={websiteFilter}
          onChange={(e) => setWebsiteFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium"
        >
          <option value="">All Websites</option>
          {uniqueDomains.map((dom) => (
            <option key={dom} value={dom}>{dom}</option>
          ))}
        </select>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Website</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Current Page</th>
                <th className="px-4 py-3">Device / Browser</th>
                <th className="px-4 py-3">Visitor Session</th>
                <th className="px-4 py-3">Entry Time</th>
                <th className="px-4 py-3">Last Activity</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((v, idx) => (
                <tr key={v.session_id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-[#212121]">{v.domain}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        v.status === 'Online' || v.status === 'Active'
                          ? 'bg-emerald-50 text-emerald-700'
                          : v.status === 'Inactive' || v.status === 'Idle'
                          ? 'bg-amber-50 text-amber-700'
                          : 'bg-slate-100 text-slate-600'
                      }`}
                    >
                      {v.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs text-[#2563eb]">{v.current_page}</td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {v.device_type} • {v.browser}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600" title={v.visitor_id}>
                    Visitor #{idx + 1}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {new Date(v.entry_time).toLocaleTimeString()}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500">
                    {new Date(v.last_activity).toLocaleTimeString()}
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-sm text-slate-500">
                    {statusFilter === 'Offline'
                      ? 'No offline visitor sessions found.'
                      : statusFilter === 'Idle'
                        ? 'No idle visitors right now.'
                        : statusFilter === 'Active'
                          ? 'No active visitors online right now.'
                          : 'No live visitors online right now.'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Live Activity Feed */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="mb-3 text-base font-semibold text-[#212121]">Live Activity Feed</h2>
        <div className="space-y-2 text-xs">
          {activityFeed.slice(0, 20).map((ev) => (
            <div key={ev.id} className="flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2">
              <div>
                <span className="font-semibold text-[#2563eb]">
                  {new Date(ev.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </span>
                {' — '}
                <span className="text-[#212121]">{formatActivityMessage(ev)}</span>
              </div>
              <span
                className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${getEventBadgeClass(ev.event_type)}`}
              >
                {formatEventType(ev.event_type)}
              </span>
            </div>
          ))}
          {activityFeed.length === 0 && (
            <p className="text-slate-400">No live activity recorded yet.</p>
          )}
        </div>
      </div>
    </div>
  );
}
