import { ExternalLink, Flame, MousePointerClick, ScrollText, Video } from 'lucide-react';
import type { HeatmapLinksData } from '../../api/analyticsApi';

export function HeatmapLinks({ heatmaps }: { heatmaps: HeatmapLinksData }) {
  if (!heatmaps.configured) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-slate-50 p-5 text-xs text-slate-600">
        {heatmaps.note}
      </div>
    );
  }

  const actions = [
    { label: 'View Click Heatmap', href: heatmaps.links.click_heatmap, icon: MousePointerClick },
    { label: 'View Scroll Heatmap', href: heatmaps.links.scroll_heatmap, icon: ScrollText },
    { label: 'View Area Heatmap', href: heatmaps.links.area_heatmap, icon: Flame },
    { label: 'Open Clarity Dashboard', href: heatmaps.links.dashboard, icon: ExternalLink },
    { label: 'Open Session Recordings', href: heatmaps.links.recordings, icon: Video },
  ];

  return (
    <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5">
      <div>
        <h3 className="text-sm font-semibold text-[#212121]">Microsoft Clarity Heatmaps &amp; Recordings</h3>
        <p className="mt-1 text-xs text-slate-500">
          Project ID: <strong>{heatmaps.project_id || 'Custom URL'}</strong> — {heatmaps.note}
        </p>
      </div>
      <div className="flex flex-wrap gap-3">
        {actions.map((act) => {
          if (!act.href) return null;
          const Icon = act.icon;
          return (
            <a
              key={act.label}
              href={act.href}
              target="_blank"
              rel="noreferrer"
              className="wt-gradient-btn inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold text-white shadow-xs"
            >
              <Icon className="h-4 w-4" />
              {act.label}
            </a>
          );
        })}
      </div>
    </div>
  );
}
