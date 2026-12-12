import { Calendar } from 'lucide-react';
import { useTracker } from '../context/TrackerContext';
import type { DateRangePreset } from '../types/tracker';

const PRESETS: { value: DateRangePreset; label: string }[] = [
  { value: 'today', label: 'Today' },
  { value: 'yesterday', label: 'Yesterday' },
  { value: '7d', label: 'Last 7 Days' },
  { value: '30d', label: 'Last 30 Days' },
  { value: '90d', label: 'Last 90 Days' },
  { value: 'month', label: 'This Month' },
  { value: 'custom', label: 'Custom Range' },
];

export function DateFilterBar() {
  const {
    dateRange,
    setDateRange,
    customStartDate,
    customEndDate,
    setCustomDates,
  } = useTracker();

  return (
    <div className="flex flex-wrap items-center gap-2">
      <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm shadow-xs">
        <Calendar className="h-4 w-4 text-[#2563eb]" />
        <select
          value={dateRange}
          onChange={(e) => setDateRange(e.target.value as DateRangePreset)}
          className="bg-transparent text-sm font-medium text-[#212121] focus:outline-none"
          aria-label="Date range filter"
        >
          {PRESETS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </select>
      </div>

      {dateRange === 'custom' && (
        <div className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs">
          <input
            type="date"
            value={customStartDate}
            onChange={(e) => setCustomDates(e.target.value, customEndDate)}
            className="rounded border border-slate-200 px-1.5 py-0.5 text-[#212121]"
          />
          <span className="text-slate-400">to</span>
          <input
            type="date"
            value={customEndDate}
            onChange={(e) => setCustomDates(customStartDate, e.target.value)}
            className="rounded border border-slate-200 px-1.5 py-0.5 text-[#212121]"
          />
        </div>
      )}
    </div>
  );
}
