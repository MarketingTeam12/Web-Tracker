import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { ServiceResult } from '../../api/analyticsApi';

export function GSCDashboard({ gsc }: { gsc?: ServiceResult<Record<string, unknown>> }) {
  if (!gsc) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-slate-50 p-5 text-xs text-slate-600">
        Connect to Django backend to load Google Search Console status.
      </div>
    );
  }

  const raw = (gsc.data || {}) as Record<string, unknown>;
  const siteUrl = String(raw.site_url || '');

  if (!gsc.connected || !gsc.data) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-slate-50 p-5 text-xs text-slate-700">
        <div className="font-semibold text-[#212121]">Google Search Console Status: {gsc.status}</div>
        {siteUrl && (
          <div className="mt-1 text-slate-600">
            Property URL: <strong>{siteUrl}</strong>
          </div>
        )}
        <p className="mt-1 text-slate-500">{gsc.error || 'Google Search Console is not configured.'}</p>
      </div>
    );
  }

  const trend = (raw.trend as Array<{ date: string; clicks: number; impressions: number }>) || [];
  const topQueries = (raw.top_queries as Array<{ query: string; clicks: number; impressions: number; ctr: number; position: number }>) || [];
  const topPages = (raw.top_pages as Array<{ page: string; clicks: number; impressions: number; ctr: number; position: number }>) || [];
  const countries = (raw.countries as Array<{ country: string; clicks: number; impressions: number; ctr: number; position: number }>) || [];
  const devices = (raw.devices as Array<{ device: string; clicks: number; impressions: number; ctr: number; position: number }>) || [];
  const sitemaps = (raw.sitemaps as Array<{ path: string; last_submitted: string; is_pending: boolean; errors: number; warnings: number }>) || [];
  const urlInspection = (raw.url_inspection as Record<string, unknown>) || null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <span>Reporting Period: <strong>{gsc.reporting_period}</strong></span>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl border border-slate-200 p-3.5">
          <div className="text-[11px] text-slate-500">Total Clicks</div>
          <div className="mt-1 text-lg font-bold text-[#2563eb]">{Number(raw.clicks || 0).toLocaleString()}</div>
        </div>
        <div className="rounded-xl border border-slate-200 p-3.5">
          <div className="text-[11px] text-slate-500">Total Impressions</div>
          <div className="mt-1 text-lg font-bold text-[#212121]">{Number(raw.impressions || 0).toLocaleString()}</div>
        </div>
        <div className="rounded-xl border border-slate-200 p-3.5">
          <div className="text-[11px] text-slate-500">Average CTR</div>
          <div className="mt-1 text-lg font-bold text-[#212121]">{String(raw.ctr ?? 0)}%</div>
        </div>
        <div className="rounded-xl border border-slate-200 p-3.5">
          <div className="text-[11px] text-slate-500">Avg. Position</div>
          <div className="mt-1 text-lg font-bold text-[#212121]">{String(raw.avg_position ?? 0)}</div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 p-4">
        <h3 className="mb-3 text-sm font-semibold text-[#212121]">Search Clicks &amp; Impressions</h3>
        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={trend}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#64748b' }} />
              <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
              <Tooltip />
              <Area type="monotone" dataKey="clicks" name="Clicks" stroke="#2563eb" fill="#dbeafe" />
              <Area type="monotone" dataKey="impressions" name="Impressions" stroke="#60a5fa" fill="transparent" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 text-xs">
        <div className="rounded-2xl border border-slate-200 p-4">
          <h3 className="mb-2 font-semibold text-[#212121]">Top Search Queries</h3>
          <div className="space-y-1.5">
            {topQueries.map((q) => (
              <div key={q.query} className="flex justify-between gap-2 border-b border-slate-100 py-1">
                <span className="truncate font-medium">{q.query}</span>
                <span className="shrink-0 text-slate-500">{q.clicks} clicks • Pos {q.position}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="rounded-2xl border border-slate-200 p-4">
          <h3 className="mb-2 font-semibold text-[#212121]">Top Search Pages</h3>
          <div className="space-y-1.5">
            {topPages.map((p) => (
              <div key={p.page} className="flex justify-between gap-2 border-b border-slate-100 py-1">
                <span className="truncate font-medium">{p.page}</span>
                <span className="shrink-0 text-slate-500">{p.clicks} clicks • Pos {p.position}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 text-xs">
        <div className="rounded-2xl border border-slate-200 p-4">
          <h3 className="mb-2 font-semibold text-[#212121]">Country Performance</h3>
          {countries.length === 0 ? (
            <p className="text-slate-400">No country search data for this period.</p>
          ) : (
            <div className="space-y-1.5">
              {countries.map((c) => (
                <div key={c.country} className="flex justify-between gap-2 border-b border-slate-100 py-1 uppercase">
                  <span className="font-medium">{c.country}</span>
                  <span className="text-slate-500">{c.clicks} clicks • {c.impressions} impr.</span>
                </div>
              ))}
            </div>
          )}
        </div>
        <div className="rounded-2xl border border-slate-200 p-4">
          <h3 className="mb-2 font-semibold text-[#212121]">Device Performance</h3>
          {devices.length === 0 ? (
            <p className="text-slate-400">No device search data for this period.</p>
          ) : (
            <div className="space-y-1.5">
              {devices.map((dv) => (
                <div key={dv.device} className="flex justify-between gap-2 border-b border-slate-100 py-1">
                  <span className="font-medium capitalize">{dv.device.toLowerCase()}</span>
                  <span className="text-slate-500">{dv.clicks} clicks • CTR {dv.ctr}%</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 text-xs">
        <div className="rounded-2xl border border-slate-200 p-4">
          <h3 className="mb-2 font-semibold text-[#212121]">Sitemaps ({sitemaps.length})</h3>
          {sitemaps.length === 0 ? (
            <p className="text-slate-400">No sitemaps reported for this property.</p>
          ) : (
            <div className="space-y-1.5">
              {sitemaps.map((sm) => (
                <div key={sm.path} className="flex justify-between gap-2 border-b border-slate-100 py-1">
                  <span className="truncate font-medium">{sm.path}</span>
                  <span className="shrink-0 text-slate-500">
                    {sm.errors} err • {sm.warnings} warn
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
        <div className="rounded-2xl border border-slate-200 p-4">
          <h3 className="mb-2 font-semibold text-[#212121]">URL Inspection (Homepage)</h3>
          {!urlInspection || urlInspection.status === 'Unavailable' ? (
            <p className="text-slate-400">
              URL Inspection unavailable{urlInspection?.error ? `: ${String(urlInspection.error)}` : '.'}
            </p>
          ) : (
            <div className="space-y-1 text-slate-600">
              <div><strong>Verdict:</strong> {String(urlInspection.verdict || '—')}</div>
              <div><strong>Coverage:</strong> {String(urlInspection.coverage_state || '—')}</div>
              <div><strong>Indexing:</strong> {String(urlInspection.indexing_state || '—')}</div>
              {Boolean(urlInspection.last_crawl_time) && (
                <div><strong>Last Crawl:</strong> {new Date(String(urlInspection.last_crawl_time)).toLocaleString()}</div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
