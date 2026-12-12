export function IntegrationStatus({ status }: { status: string }) {
  const styles: Record<string, string> = {
    Connected: 'bg-emerald-50 text-emerald-700',
    Error: 'bg-red-50 text-red-700',
    'Configured (Pending Sync)': 'bg-amber-50 text-amber-700',
    'Not Configured': 'bg-slate-100 text-slate-600',
    Disabled: 'bg-slate-100 text-slate-400',
  };
  return (
    <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${styles[status] || styles['Not Configured']}`}>
      {status}
    </span>
  );
}
