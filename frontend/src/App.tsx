/**
 * Root Application Component (App.tsx)
 * -------------------------------------
 * Sets up:
 * 1. React Query (API caching)
 * 2. TrackerProvider (websites, uptime, leads, activity logs, date filters)
 * 3. RealtimeProvider (WebSocket connections for live visitors & notifications)
 * 4. React Router routes under /website-traker/*
 */
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Layout } from './components/Layout';
import { RealtimeProvider } from './context/RealtimeContext';
import { TrackerProvider } from './context/TrackerContext';
import { ActivityLogPage } from './pages/ActivityLogPage';
import { DashboardPage } from './pages/DashboardPage';
import { DevicesPage } from './pages/DevicesPage';
import { IntegrationMonitoringPage } from './pages/IntegrationMonitoringPage';
import { LeadsPage } from './pages/LeadsPage';
import { LiveVisitorsPage } from './pages/LiveVisitorsPage';
import { NotificationsPage } from './pages/NotificationsPage';
import { ReportsPage } from './pages/ReportsPage';
import { UsersPage } from './pages/UsersPage';
import { WebsiteDetailsPage } from './pages/WebsiteDetailsPage';
import { WebsitesPage } from './pages/WebsitesPage';

const queryClient = new QueryClient();

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TrackerProvider>
        <RealtimeProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/" element={<Navigate to="/website-traker" replace />} />
              <Route path="/website-traker" element={<Layout />}>
                <Route index element={<DashboardPage />} />
                <Route path="live-visitors" element={<LiveVisitorsPage />} />
                <Route path="notifications" element={<NotificationsPage />} />
                <Route path="leads" element={<LeadsPage />} />
                <Route path="websites" element={<WebsitesPage />} />
                <Route path="websites/:id" element={<WebsiteDetailsPage />} />
                <Route path="integrations" element={<IntegrationMonitoringPage />} />
                <Route path="devices" element={<DevicesPage />} />
                <Route path="reports" element={<ReportsPage />} />
                <Route path="activity" element={<ActivityLogPage />} />
                <Route path="users" element={<UsersPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/website-traker" replace />} />
            </Routes>
          </BrowserRouter>
        </RealtimeProvider>
      </TrackerProvider>
    </QueryClientProvider>
  );
}

export default App;
