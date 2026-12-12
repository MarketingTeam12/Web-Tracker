import { Users } from 'lucide-react';
import { useTracker } from '../context/TrackerContext';

export function UsersPage() {
  const { users } = useTracker();

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#212121]">User Management</h1>
          <p className="text-sm text-slate-500">
            Team members using Honey Website Tracker
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-xl bg-blue-50 px-3.5 py-2 text-xs font-semibold text-[#2563eb]">
          <Users className="h-4 w-4" />
          {users.length} Team Members
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Email</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Last Active</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.map((u) => (
              <tr key={u.id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-medium text-[#212121]">{u.name}</td>
                <td className="px-4 py-3 text-slate-600">{u.email}</td>
                <td className="px-4 py-3">
                  <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
                    {u.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-xs text-slate-500">{u.last_active}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
