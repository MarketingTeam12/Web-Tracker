import React, { createContext, useContext, useEffect, useState } from 'react';
import { apiClient } from '../api/client';
import type {
  ActivityLogItem,
  DateRangePreset,
  LeadEvent,
  TrackingConfig,
  TrackerUser,
  UserRole,
  Website,
} from '../types/tracker';

interface TrackerContextValue {
  backendConnected: boolean;
  websites: Website[];
  leadEvents: LeadEvent[];
  activityLogs: ActivityLogItem[];
  users: TrackerUser[];
  currentRole: UserRole;
  setCurrentRole: (role: UserRole) => void;
  dateRange: DateRangePreset;
  setDateRange: (range: DateRangePreset) => void;
  customStartDate: string;
  customEndDate: string;
  setCustomDates: (start: string, end: string) => void;
  globalSearch: string;
  setGlobalSearch: (q: string) => void;
  addWebsite: (input: { name: string; domain: string; url: string; language: string }) => void;
  updateWebsite: (
    id: number,
    input: Partial<Pick<Website, 'name' | 'domain' | 'url' | 'language'>>
  ) => void;
  deleteWebsite: (id: number) => void;
  checkWebsiteStatus: (id: number) => void;
  checkAllWebsitesStatus: () => Promise<void>;
  updateTrackingConfig: (id: number, tracking: TrackingConfig) => void;
  addLeadEvent: (input: {
    website_id: number;
    event_type: LeadEvent['event_type'];
    landing_page: string;
    source: string;
    medium: string;
  }) => Promise<void>;
  updateUserRole: (userId: number, role: UserRole) => void;
}

const TrackerContext = createContext<TrackerContextValue | null>(null);

export function TrackerProvider({ children }: { children: React.ReactNode }) {
  const [backendConnected, setBackendConnected] = useState(false);
  const [websites, setWebsites] = useState<Website[]>([]);
  const [leadEvents, setLeadEvents] = useState<LeadEvent[]>([]);
  const [activityLogs, setActivityLogs] = useState<ActivityLogItem[]>([]);
  const [users, setUsers] = useState<TrackerUser[]>([]);
  const [currentRole, setCurrentRole] = useState<UserRole>('Developer');
  const [dateRange, setDateRange] = useState<DateRangePreset>('30d');
  const [customStartDate, setCustomStartDate] = useState('2026-11-04');
  const [customEndDate, setCustomEndDate] = useState('2026-12-04');
  const [globalSearch, setGlobalSearch] = useState('');

  useEffect(() => {
    let active = true;
    async function loadFromBackend() {
      try {
        const [sitesRes, logsRes, leadsRes] = await Promise.all([
          apiClient.get<Website[]>('/websites/'),
          apiClient.get<ActivityLogItem[]>('/activity/'),
          apiClient.get<LeadEvent[]>('/leads/'),
        ]);
        if (!active) return;
        if (Array.isArray(sitesRes.data) && sitesRes.data.length > 0) {
          setWebsites(
            sitesRes.data.map((s) => ({
              ...s,
              last_checked: s.last_checked
                ? new Date(s.last_checked).toLocaleString()
                : 'Not checked yet',
            }))
          );
          setBackendConnected(true);
        }
        if (Array.isArray(logsRes.data) && logsRes.data.length > 0) {
          setActivityLogs(
            logsRes.data.map((l) => ({
              ...l,
              created_at: new Date(l.created_at).toLocaleString(),
            }))
          );
        }
        if (Array.isArray(leadsRes.data) && leadsRes.data.length > 0) {
          setLeadEvents(
            leadsRes.data.map((ev) => ({
              ...ev,
              created_at: new Date(ev.created_at).toLocaleString(),
            }))
          );
        }
      } catch {
        // Backend not running yet; keep demo data
      }
    }
    loadFromBackend();
    return () => {
      active = false;
    };
  }, []);

  const addLog = (entry: Omit<ActivityLogItem, 'id' | 'created_at'>) => {
    setActivityLogs((prev) => [
      {
        ...entry,
        id: prev.length > 0 ? Math.max(...prev.map((l) => l.id)) + 1 : 1,
        created_at: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
      ...prev,
    ]);
  };

  const addWebsite = async (input: { name: string; domain: string; url: string; language: string }) => {
    const cleanDomain = input.domain.trim().toLowerCase();
    if (websites.some((w) => w.domain.toLowerCase() === cleanDomain)) return;

    if (backendConnected) {
      try {
        const res = await apiClient.post<Website>(
          '/websites/',
          {
            name: input.name.trim(),
            domain: cleanDomain,
            url: input.url.trim() || `https://${cleanDomain}`,
            language: input.language.trim() || 'English',
          },
          { headers: { 'X-User-Role': currentRole } }
        );
        setWebsites((prev) => [
          { ...res.data, last_checked: 'Not checked yet' },
          ...prev,
        ]);
        return;
      } catch {
        return;
      }
    }

    const nextId = websites.length > 0 ? Math.max(...websites.map((w) => w.id)) + 1 : 1;
    const newSite: Website = {
      id: nextId,
      name: input.name.trim(),
      domain: cleanDomain,
      url: input.url.trim() || `https://${cleanDomain}`,
      language: input.language.trim() || 'English',
      status: 'Unknown',
      http_status_code: null,
      response_time: null,
      last_checked: 'Not checked yet',
      visitors: 0,
      live_users: 0,
      page_views: 0,
      button_clicks: 0,
      leads: 0,
      intent_clicks: 0,
      tracking: {
        gtm_container_id: '',
        ga4_property_id: '',
        ga4_measurement_id: '',
        clarity_project_id: '',
        tracking_enabled: false,
        connection_status: 'Not Configured',
      },
    };
    setWebsites((prev) => [newSite, ...prev]);
    addLog({
      website_id: nextId,
      website_name: newSite.name,
      action: 'Website Added',
      category: 'Website',
      actor: currentRole,
      details: `Added ${newSite.domain} (${newSite.language}).`,
    });
  };

  const updateWebsite = async (
    id: number,
    input: Partial<Pick<Website, 'name' | 'domain' | 'url' | 'language'>>
  ) => {
    if (backendConnected) {
      try {
        await apiClient.patch(`/websites/${id}/`, input, {
          headers: { 'X-User-Role': currentRole },
        });
      } catch {
        return;
      }
    }
    setWebsites((prev) =>
      prev.map((w) => (w.id === id ? { ...w, ...input } : w))
    );
    const target = websites.find((w) => w.id === id);
    if (target) {
      addLog({
        website_id: id,
        website_name: input.name || target.name,
        action: 'Website Updated',
        category: 'Website',
        actor: currentRole,
        details: `Updated details for ${input.domain || target.domain}.`,
      });
    }
  };

  const deleteWebsite = async (id: number) => {
    if (backendConnected) {
      try {
        await apiClient.delete(`/websites/${id}/`, {
          headers: { 'X-User-Role': currentRole },
        });
      } catch {
        return;
      }
    }
    const target = websites.find((w) => w.id === id);
    setWebsites((prev) => prev.filter((w) => w.id !== id));
    if (target) {
      addLog({
        website_name: target.name,
        action: 'Website Deleted',
        category: 'Website',
        actor: currentRole,
        details: `Removed ${target.domain} from monitoring.`,
      });
    }
  };

  const checkWebsiteStatus = async (id: number) => {
    setWebsites((prev) =>
      prev.map((w) => (w.id === id ? { ...w, status: 'Checking' } : w))
    );
    if (backendConnected) {
      try {
        const res = await apiClient.post<Website>(
          `/websites/${id}/check-status/`,
          {},
          { headers: { 'X-User-Role': currentRole } }
        );
        setWebsites((prev) =>
          prev.map((w) =>
            w.id === id
              ? {
                  ...res.data,
                  last_checked: res.data.last_checked
                    ? new Date(res.data.last_checked).toLocaleString()
                    : 'Just now',
                }
              : w
          )
        );
        return;
      } catch {
        // fallback below
      }
    }
    setTimeout(() => {
      setWebsites((prev) =>
        prev.map((w) => {
          if (w.id !== id) return w;
          const isLive = w.status !== 'Down' || Math.random() > 0.3;
          return {
            ...w,
            status: isLive ? 'Live' : 'Down',
            http_status_code: isLive ? 200 : 503,
            response_time: isLive ? 120 + Math.floor(Math.random() * 240) : null,
            last_checked: new Date().toLocaleTimeString([], {
              hour: '2-digit',
              minute: '2-digit',
            }),
          };
        })
      );
      const target = websites.find((w) => w.id === id);
      if (target) {
        addLog({
          website_id: id,
          website_name: target.name,
          action: 'Manual Status Check Completed',
          category: 'Uptime',
          actor: currentRole,
          details: 'Frontend demo check completed (connect Django backend for real HTTP checks).',
        });
      }
    }, 650);
  };

  const checkAllWebsitesStatus = async () => {
    setWebsites((prev) => prev.map((w) => ({ ...w, status: 'Checking' })));
    if (backendConnected) {
      try {
        const res = await apiClient.post<Website[]>(
          '/websites/check-all/',
          {},
          { headers: { 'X-User-Role': currentRole }, timeout: 30000 }
        );
        setWebsites(
          res.data.map((s) => ({
            ...s,
            last_checked: s.last_checked
              ? new Date(s.last_checked).toLocaleString()
              : 'Just now',
          }))
        );
        return;
      } catch {
        // fallback below
      }
    }
    setTimeout(() => {
      setWebsites((prev) =>
        prev.map((w) => ({
          ...w,
          status: 'Live',
          http_status_code: 200,
          response_time: w.response_time ?? 185,
          last_checked: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        }))
      );
    }, 800);
  };

  const addLeadEvent = async (input: {
    website_id: number;
    event_type: LeadEvent['event_type'];
    landing_page: string;
    source: string;
    medium: string;
  }) => {
    const confirmedSet = new Set([
      'Contact Form',
      'Enquiry Form',
      'Request a Quote',
      'Appointment Request',
      'Confirmed Lead',
    ]);
    const site = websites.find((w) => w.id === input.website_id);
    if (backendConnected) {
      try {
        const res = await apiClient.post<LeadEvent>(
          '/leads/',
          {
            website: input.website_id,
            event_type: input.event_type,
            landing_page: input.landing_page,
            source: input.source,
            medium: input.medium,
          },
          { headers: { 'X-User-Role': currentRole } }
        );
        setLeadEvents((prev) => [
          {
            ...res.data,
            created_at: new Date(res.data.created_at).toLocaleString(),
          },
          ...prev,
        ]);
        return;
      } catch {
        return;
      }
    }
    if (!site) return;
    setLeadEvents((prev) => [
      {
        id: prev.length > 0 ? Math.max(...prev.map((e) => e.id)) + 1 : 1,
        website_id: site.id,
        website_name: site.name,
        domain: site.domain,
        event_type: input.event_type,
        is_confirmed_lead: confirmedSet.has(input.event_type),
        landing_page: input.landing_page,
        source: input.source,
        medium: input.medium,
        created_at: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      },
      ...prev,
    ]);
  };

  const updateTrackingConfig = async (id: number, tracking: TrackingConfig) => {
    if (backendConnected) {
      try {
        const res = await apiClient.patch<TrackingConfig>(
          `/websites/${id}/tracking/`,
          tracking,
          { headers: { 'X-User-Role': currentRole } }
        );
        setWebsites((prev) =>
          prev.map((w) => (w.id === id ? { ...w, tracking: res.data } : w))
        );
        return;
      } catch {
        return;
      }
    }
    const hasAny =
      Boolean(tracking.gtm_container_id) ||
      Boolean(tracking.ga4_property_id) ||
      Boolean(tracking.ga4_measurement_id) ||
      Boolean(tracking.clarity_project_id);
    const hasAllCore =
      Boolean(tracking.gtm_container_id) &&
      Boolean(tracking.ga4_property_id) &&
      Boolean(tracking.ga4_measurement_id);

    const connection_status: TrackingConfig['connection_status'] = hasAllCore
      ? 'Configured'
      : hasAny
      ? 'Partial'
      : 'Not Configured';

    setWebsites((prev) =>
      prev.map((w) =>
        w.id === id ? { ...w, tracking: { ...tracking, connection_status } } : w
      )
    );
    const target = websites.find((w) => w.id === id);
    if (target) {
      addLog({
        website_id: id,
        website_name: target.name,
        action: 'Tracking Configuration Saved',
        category: 'Tracking',
        actor: currentRole,
        details: `Tracking status: ${connection_status}.`,
      });
    }
  };

  const updateUserRole = (userId: number, role: UserRole) => {
    setUsers((prev) => prev.map((u) => (u.id === userId ? { ...u, role } : u)));
  };

  return (
    <TrackerContext.Provider
      value={{
        backendConnected,
        websites,
        leadEvents,
        activityLogs,
        users,
        currentRole,
        setCurrentRole,
        dateRange,
        setDateRange,
        customStartDate,
        customEndDate,
        setCustomDates: (start, end) => {
          setCustomStartDate(start);
          setCustomEndDate(end);
        },
        globalSearch,
        setGlobalSearch,
        addWebsite,
        updateWebsite,
        deleteWebsite,
        checkWebsiteStatus,
        checkAllWebsitesStatus,
        updateTrackingConfig,
        addLeadEvent,
        updateUserRole,
      }}
    >
      {children}
    </TrackerContext.Provider>
  );
}

export function useTracker() {
  const ctx = useContext(TrackerContext);
  if (!ctx) throw new Error('useTracker must be used inside TrackerProvider');
  return ctx;
}
