import type { WebsiteStatus } from '../types/tracker';

const STATUS_STYLES: Record<WebsiteStatus, { bg: string; text: string; dot: string }> = {
  Live: { bg: 'bg-emerald-50', text: 'text-emerald-700', dot: 'bg-emerald-500' },
  Down: { bg: 'bg-red-50', text: 'text-red-700', dot: 'bg-red-500' },
  Checking: { bg: 'bg-blue-50', text: 'text-blue-700', dot: 'bg-blue-500 animate-pulse' },
  Unknown: { bg: 'bg-slate-100', text: 'text-slate-600', dot: 'bg-slate-400' },
};

export function StatusBadge({ status }: { status: WebsiteStatus }) {
  const style = STATUS_STYLES[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${style.bg} ${style.text}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
      {status}
    </span>
  );
}
