import { Calendar } from 'lucide-react';
import type { AnalyticsDatePreset } from '../../api/analyticsApi';

interface Props {
  preset: AnalyticsDatePreset;
  startDate: string;
  endDate: string;
  onPresetChange: (preset: AnalyticsDatePreset) => void;
  onCustomChange: (start: string, end: string) => void;
}

export function AnalyticsDateFilter({
  preset,
  startDate,
  endDate,
  onPresetChange,
  onCustomChange,
}: Props) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs">
        <Calendar className="h-4 w-4 text-[#2563eb]" />
        <select
          value={preset}
          onChange={(e) => onPresetChange(e.target.value as AnalyticsDatePreset)}
          className="bg-transparent font-medium text-[#212121] focus:outline-none"
          aria-label="Analytics date range"
        >
          <option value="today">Today</option>
          <option value="yesterday">Yesterday</option>
          <option value="7d">Last 7 Days</option>
          <option value="30d">Last 30 Days</option>
          <option value="90d">Last 90 Days</option>
          <option value="custom">Custom Date Range</option>
        </select>
      </div>
      {preset === 'custom' && (
        <div className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-2.5 py-1 text-xs">
          <input
            type="date"
            value={startDate}
            onChange={(e) => onCustomChange(e.target.value, endDate)}
            className="rounded border border-slate-200 px-1.5 py-0.5"
          />
          <span className="text-slate-400">to</span>
          <input
            type="date"
            value={endDate}
            onChange={(e) => onCustomChange(startDate, e.target.value)}
            className="rounded border border-slate-200 px-1.5 py-0.5"
          />
        </div>
      )}
    </div>
  );
}
