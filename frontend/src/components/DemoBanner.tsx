import { Info } from 'lucide-react';
import { useTracker } from '../context/TrackerContext';

export function DemoBanner() {
  const { backendConnected } = useTracker();

  if (backendConnected) {
    return null;
  }

  return (
    <div className="mb-5 flex items-center gap-2.5 rounded-xl border border-blue-200 bg-blue-50/70 px-4 py-2.5 text-xs text-[#212121]">
      <Info className="h-4 w-4 shrink-0 text-[#2563eb]" />
      <span>
        <strong className="font-semibold text-[#0a1630]">Backend Offline:</strong>{' '}
        Start the Django/Daphne server on port 8000 to load live PostgreSQL data.
      </span>
    </div>
  );
}
