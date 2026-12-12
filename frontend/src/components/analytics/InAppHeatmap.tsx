import { useEffect, useState } from 'react';
import { Flame, MousePointerClick, ScrollText } from 'lucide-react';
import { apiClient } from '../../api/client';

interface HeatmapPoint {
  x_pct: number;
  y_pct: number;
  page_url: string;
  label: string;
}

interface HeatmapResponse {
  website_id: number;
  domain: string;
  pages: string[];
  total_clicks: number;
  points: HeatmapPoint[];
  top_elements: Array<{ label: string; raw_label?: string; clicks: number }>;
  scroll_bands: Record<'25' | '50' | '75' | '100', number>;
}

interface InAppHeatmapProps {
  websiteId: number;
  dateRange?: string;
  customStartDate?: string;
  customEndDate?: string;
}

export function InAppHeatmap({ websiteId, dateRange = '30d', customStartDate = '', customEndDate = '' }: InAppHeatmapProps) {
  const [data, setData] = useState<HeatmapResponse | null>(null);
  const [selectedPage, setSelectedPage] = useState('');
  const [mode, setMode] = useState<'click' | 'scroll'>('click');

  useEffect(() => {
    apiClient
      .get<HeatmapResponse>(`/websites/${websiteId}/heatmap/`, {
        params: {
          ...(selectedPage ? { page_url: selectedPage } : {}),
          date_range: dateRange,
          ...(dateRange === 'custom' ? { start_date: customStartDate, end_date: customEndDate } : {}),
        },
      })
      .then((res) => setData(res.data))
      .catch(() => {});
  }, [websiteId, selectedPage, dateRange, customStartDate, customEndDate]);

  const points = data?.points || [];
  const topElements = data?.top_elements || [];
  const scrollBands = data?.scroll_bands || { '25': 0, '50': 0, '75': 0, '100': 0 };
  const maxScroll = Math.max(1, scrollBands['25'], scrollBands['50'], scrollBands['75'], scrollBands['100']);

  return (
    <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 text-base font-semibold text-[#212121]">
            <Flame className="h-4 w-4 text-[#2563eb]" /> In-App Click &amp; Scroll Heatmap
          </h3>
          <p className="text-xs text-slate-500">
            Live click coordinates and scroll depth captured inside Website Traker ({data?.total_clicks ?? 0} clicks recorded)
          </p>
        </div>

        <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">
          <select
            value={selectedPage}
            onChange={(e) => setSelectedPage(e.target.value)}
            className="w-full max-w-full truncate rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium sm:w-auto sm:max-w-[240px]"
            aria-label="Filter heatmap by page"
          >
            <option value="">All Pages</option>
            {(data?.pages || []).map((p) => (
              <option key={p} value={p} title={p}>
                {p.length > 42 ? `${p.slice(0, 39)}...` : p}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setMode('click')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold ${
              mode === 'click' ? 'bg-[#2563eb] text-white' : 'bg-slate-100 text-slate-600'
            }`}
          >
            <MousePointerClick className="h-3.5 w-3.5" /> Click Heatmap
          </button>
          <button
            type="button"
            onClick={() => setMode('scroll')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold ${
              mode === 'scroll' ? 'bg-[#2563eb] text-white' : 'bg-slate-100 text-slate-600'
            }`}
          >
            <ScrollText className="h-3.5 w-3.5" /> Scroll Depth
          </button>
        </div>
      </div>

      {mode === 'click' ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          <div className="relative h-80 overflow-hidden rounded-2xl border border-slate-200 bg-slate-950 lg:col-span-2">
            {/* Subtle page wireframe grid */}
            <div className="absolute inset-x-0 top-0 flex h-8 items-center gap-1.5 border-b border-white/10 bg-slate-900 px-3 text-[10px] text-slate-400">
              <span className="h-2 w-2 rounded-full bg-red-400" />
              <span className="h-2 w-2 rounded-full bg-amber-400" />
              <span className="h-2 w-2 rounded-full bg-emerald-400" />
              <span className="ml-2 truncate">{selectedPage || data?.domain || 'Viewport Heatmap'}</span>
            </div>

            {points.length === 0 ? (
              <div className="flex h-full items-center justify-center p-6 text-center text-xs text-slate-400">
                No click coordinates recorded yet. Click on your connected website (or <code>/test-visitor/</code>) to see live heat spots appear here.
              </div>
            ) : (
              points.map((pt, idx) => (
                <div
                  key={`${pt.x_pct}-${pt.y_pct}-${idx}`}
                  title={`${pt.label} (${pt.x_pct}%, ${pt.y_pct}%)`}
                  style={{
                    left: `${pt.x_pct}%`,
                    top: `calc(2rem + ${(pt.y_pct * 0.88).toFixed(1)}%)`,
                    background:
                      'radial-gradient(circle, rgba(239,68,68,0.85) 0%, rgba(245,158,11,0.55) 40%, rgba(37,99,235,0.2) 70%, transparent 100%)',
                  }}
                  className="pointer-events-auto absolute h-12 w-12 -translate-x-1/2 -translate-y-1/2 rounded-full"
                />
              ))
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 p-4 text-xs">
            <h4 className="mb-3 font-semibold text-[#212121]">Top Clicked Elements</h4>
            <div className="space-y-2">
              {topElements.map((el, idx) => (
                <div
                  key={`${el.label}-${idx}`}
                  title={el.raw_label ? `Technical element: ${el.raw_label}` : undefined}
                  className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2"
                >
                  <span className="truncate font-medium text-[#212121]">{el.label}</span>
                  <span className="font-bold text-[#2563eb]">{el.clicks}</span>
                </div>
              ))}
              {topElements.length === 0 && (
                <p className="text-slate-400">No element clicks recorded yet.</p>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          {(['25', '50', '75', '100'] as const).map((band) => {
            const count = scrollBands[band] || 0;
            const widthPct = Math.round((count / maxScroll) * 100);
            return (
              <div key={band} className="space-y-1 text-xs">
                <div className="flex justify-between font-medium text-[#212121]">
                  <span>Reached {band}% Page Depth</span>
                  <span>{count} visitors</span>
                </div>
                <div className="h-4 overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full transition-all"
                    style={{
                      width: `${count > 0 ? Math.max(widthPct, 6) : 0}%`,
                      background: 'linear-gradient(90deg, #2563eb 0%, #0a1630 100%)',
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
