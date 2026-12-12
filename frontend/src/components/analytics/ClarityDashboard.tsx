import type { ServiceResult } from '../../api/analyticsApi';

export function ClarityDashboard({ clarity }: { clarity: ServiceResult<Record<string, unknown>> }) {
  if (!clarity.connected || !clarity.data) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-slate-50 p-5 text-xs text-slate-700">
        <div className="font-semibold text-[#212121]">Microsoft Clarity Status: {clarity.status}</div>
        <p className="mt-1">{clarity.error || 'Clarity Project ID or API token not configured.'}</p>
      </div>
    );
  }

  const d = clarity.data as Record<string, unknown>;
  const used = Number(d.daily_requests_used ?? 0);
  const limit = Number(d.daily_requests_limit ?? 10);
  const sections = [
    { title: 'Traffic', items: d.traffic },
    { title: 'Engagement Time', items: d.engagement_time },
    { title: 'Scroll Depth', items: d.scroll_depth },
    { title: 'Dead Clicks', items: d.dead_clicks },
    { title: 'Rage Clicks', items: d.rage_clicks },
    { title: 'Quick Backs', items: d.quick_backs },
    { title: 'Popular Pages', items: d.popular_pages },
    { title: 'Devices', items: d.devices },
    { title: 'Browsers', items: d.browsers },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>Reporting Period: <strong>{clarity.reporting_period}</strong></span>
        <div className="flex items-center gap-3">
          {limit > 0 && <span>Daily API Quota: <strong>{used}/{limit}</strong></span>}
          <span>Last Synced: <strong>{clarity.last_fetched ? new Date(clarity.last_fetched).toLocaleString() : '—'}</strong></span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3 text-xs">
        {sections.map((sec) => {
          const list = Array.isArray(sec.items) ? (sec.items as Record<string, unknown>[]) : [];
          return (
            <div key={sec.title} className="rounded-2xl border border-slate-200 bg-white p-4">
              <h4 className="mb-2 font-semibold text-[#212121]">{sec.title}</h4>
              {list.length === 0 ? (
                <p className="text-slate-400">No data returned for this metric.</p>
              ) : (
                <div className="max-h-44 space-y-1.5 overflow-auto">
                  {list.slice(0, 5).map((item, idx) => (
                    <div key={idx} className="rounded-lg bg-slate-50 p-2 text-[11px] text-slate-700">
                      {Object.entries(item).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-2">
                          <span className="truncate text-slate-500">{k}</span>
                          <strong className="shrink-0 text-[#212121]">{String(v ?? '—')}</strong>
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
