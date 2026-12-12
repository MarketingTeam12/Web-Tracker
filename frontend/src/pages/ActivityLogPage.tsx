import { useState } from 'react';
import { Activity } from 'lucide-react';
import { useTracker } from '../context/TrackerContext';
import type { ActivityLogItem } from '../types/tracker';

const CATEGORIES: ('All' | ActivityLogItem['category'])[] = [
  'All',
  'Uptime',
  'Lead',
  'Tracking',
  'Website',
];

export function ActivityLogPage() {
  const { activityLogs } = useTracker();
  const [category, setCategory] = useState<'All' | ActivityLogItem['category']>('All');

  const filtered = activityLogs.filter(
    (log) => log.category !== 'Settings' && (category === 'All' || log.category === category)
  );

  return (
    <div className="space-y-6">
      <div>
        
        <h1 className="text-2xl font-bold text-[#212121]">Activity Log</h1>
        <p className="text-sm text-slate-500">
          Audit trail of uptime checks, lead events, tracking updates, and website changes
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {CATEGORIES.map((cat) => (
          <button
            key={cat}
            type="button"
            onClick={() => setCategory(cat)}
            className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition ${
              category === cat
                ? 'bg-[#2563eb] text-white'
                : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
            }`}
          >
            {cat}
          </button>
        ))}
      </div>

      <div className="space-y-3">
        {filtered.map((log) => (
          <div
            key={log.id}
            className="flex flex-col justify-between gap-2 rounded-2xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-center"
          >
            <div className="flex items-start gap-3">
              <div className="mt-0.5 rounded-xl bg-blue-50 p-2 text-[#2563eb]">
                <Activity className="h-4 w-4" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold text-[#212121]">{log.action}</span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    {log.category}
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-slate-600">
                  <strong>{log.website_name}</strong> — {log.details}
                </p>
              </div>
            </div>
            <div className="text-right text-xs text-slate-400">
              <div>{log.actor}</div>
              <div>{log.created_at}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
