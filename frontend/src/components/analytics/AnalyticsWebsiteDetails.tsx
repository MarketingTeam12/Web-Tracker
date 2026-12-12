import { useState } from 'react';
import { ArrowLeft, RefreshCw } from 'lucide-react';
import type { AnalyticsWebsiteDetailData } from '../../api/analyticsApi';
import { ClarityDashboard } from './ClarityDashboard';
import { GA4Dashboard } from './GA4Dashboard';
import { GTMDashboard } from './GTMDashboard';
import { HeatmapLinks } from './HeatmapLinks';
import { IntegrationStatus } from './IntegrationStatus';

interface Props {
  detail: AnalyticsWebsiteDetailData;
  refreshing: boolean;
  onBack: () => void;
  onRefresh: () => void;
}

const TABS = ['Overview & Health', 'GA4 Analytics', 'GTM Configuration', 'Clarity Analytics', 'Heatmap Links'] as const;

export function AnalyticsWebsiteDetails({ detail, refreshing, onBack, onRefresh }: Props) {
  const [tab, setTab] = useState<(typeof TABS)[number]>('Overview & Health');
  const { website, ga4, gtm, clarity, heatmaps } = detail;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <button
            type="button"
            onClick={onBack}
            className="mb-1 inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-[#2563eb]"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to All 37 Websites
          </button>
          <h2 className="text-xl font-bold text-[#212121]">
            {website.website_name} ({website.domain})
          </h2>
        </div>

        <button
          type="button"
          disabled={refreshing}
          onClick={onRefresh}
          className="wt-gradient-btn inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? 'animate-spin' : ''}`} />
          {refreshing ? 'Refreshing...' : 'Refresh Website Data'}
        </button>
      </div>

      <div className="flex gap-1 overflow-x-auto border-b border-slate-200 pb-px">
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`whitespace-nowrap border-b-2 px-4 py-2 text-xs font-semibold transition ${
              tab === t ? 'border-[#2563eb] text-[#2563eb]' : 'border-transparent text-slate-500 hover:text-[#212121]'
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === 'Overview & Health' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3 text-xs">
            <div className="rounded-2xl border border-slate-200 p-4">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[#212121]">Google Analytics 4</span>
                <IntegrationStatus status={ga4.status} />
              </div>
              <p className="mt-2 text-slate-500">Property ID: {website.ga4_property_id || 'Not Configured'}</p>
              {ga4.error && <p className="mt-1 text-red-600">{ga4.error}</p>}
            </div>
            <div className="rounded-2xl border border-slate-200 p-4">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[#212121]">Google Tag Manager</span>
                <IntegrationStatus status={gtm.status} />
              </div>
              <p className="mt-2 text-slate-500">Container ID: {website.gtm_container_id || 'Not Configured'}</p>
              {gtm.error && <p className="mt-1 text-red-600">{gtm.error}</p>}
            </div>
            <div className="rounded-2xl border border-slate-200 p-4">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[#212121]">Microsoft Clarity</span>
                <IntegrationStatus status={clarity.status} />
              </div>
              <p className="mt-2 text-slate-500">Project ID: {website.clarity_project_id || 'Not Configured'}</p>
              {clarity.error && <p className="mt-1 text-red-600">{clarity.error}</p>}
            </div>
          </div>
          <HeatmapLinks heatmaps={heatmaps} />
        </div>
      )}

      {tab === 'GA4 Analytics' && <GA4Dashboard ga4={ga4} />}
      {tab === 'GTM Configuration' && <GTMDashboard gtm={gtm} />}
      {tab === 'Clarity Analytics' && <ClarityDashboard clarity={clarity} />}
      {tab === 'Heatmap Links' && <HeatmapLinks heatmaps={heatmaps} />}
    </div>
  );
}
