import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { apiClient } from '../api/client';
import { buildWsUrl } from '../api/wsUrl';

export interface LiveVisitor {
  session_id: string;
  website_id: number;
  website_name: string;
  domain: string;
  current_page: string;
  landing_page: string;
  referrer: string;
  country: string;
  device_type: string;
  browser: string;
  os: string;
  source: string;
  medium: string;
  status: 'Active' | 'Idle' | 'Offline';
  first_seen: string;
  last_heartbeat: string;
  duration_seconds: number;
}

export interface SalesNotificationItem {
  id: number;
  website_id: number;
  website_name: string;
  domain: string;
  event_type: string;
  title: string;
  message: string;
  page_url: string;
  session_id: string;
  visitor_source: string;
  is_read: boolean;
  created_at: string;
  conversation_id?: string;
}

export interface LiveActivityItem {
  id: string;
  domain: string;
  event_type: string;
  message: string;
  page_url: string;
  timestamp: string;
}

interface RealtimeContextValue {
  wsConnected: boolean;
  liveVisitors: LiveVisitor[];
  liveActivities: LiveActivityItem[];
  notifications: SalesNotificationItem[];
  unreadCount: number;
  soundEnabled: boolean;
  toggleSound: () => void;
  browserNotifEnabled: boolean;
  requestBrowserNotif: () => Promise<void>;
  refreshNotifications: () => Promise<void>;
  refreshLiveVisitors: () => Promise<void>;
  markAsRead: (id: number) => Promise<void>;
  markAllAsRead: () => Promise<void>;
}

const RealtimeContext = createContext<RealtimeContextValue | null>(null);

function playChime() {
  try {
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(880, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(1174, ctx.currentTime + 0.12);
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.28);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.3);
  } catch {
    // Browser blocked autoplay before user interaction
  }
}

export function RealtimeProvider({ children }: { children: React.ReactNode }) {
  const [wsConnected, setWsConnected] = useState(false);
  const [liveVisitors, setLiveVisitors] = useState<LiveVisitor[]>([]);
  const [liveActivities, setLiveActivities] = useState<LiveActivityItem[]>([]);
  const [notifications, setNotifications] = useState<SalesNotificationItem[]>([]);
  const soundEnabled = true;
  const [browserNotifEnabled, setBrowserNotifEnabled] = useState<boolean>(() => {
    return typeof Notification !== 'undefined' && Notification.permission === 'granted';
  });

  const soundRef = useRef(soundEnabled);
  soundRef.current = soundEnabled;
  const browserNotifRef = useRef(browserNotifEnabled);
  browserNotifRef.current = browserNotifEnabled;

  // Unlock Web Audio on first user interaction so notification chime always plays
  useEffect(() => {
    const unlock = () => {
      try {
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (AudioCtx) {
          const ctx = new AudioCtx();
          if (ctx.state === 'suspended') ctx.resume();
        }
      } catch {
        // ignore
      }
      window.removeEventListener('pointerdown', unlock);
    };
    window.addEventListener('pointerdown', unlock);
    return () => window.removeEventListener('pointerdown', unlock);
  }, []);

  const refreshNotifications = useCallback(async () => {
    try {
      const res = await apiClient.get<SalesNotificationItem[]>('/notifications/');
      if (Array.isArray(res.data)) {
        setNotifications(res.data);
      }
    } catch {
      // ignore when backend offline
    }
  }, []);

  const refreshLiveVisitors = useCallback(async () => {
    try {
      const res = await apiClient.get<LiveVisitor[]>('/live-visitors/');
      if (Array.isArray(res.data)) {
        setLiveVisitors(res.data);
      }
    } catch {
      // ignore when backend offline
    }
  }, []);

  useEffect(() => {
    refreshNotifications();
    refreshLiveVisitors();

    let notifWs: WebSocket | null = null;
    let visitorWs: WebSocket | null = null;
    let notifReconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let visitorReconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let closedByUnmount = false;
    let notifConnectedOnce = false;
    let visitorConnectedOnce = false;

    const connectNotifications = () => {
      if (closedByUnmount) return;
      notifWs = new WebSocket(buildWsUrl('/ws/website-traker/notifications/'));
      notifWs.onopen = () => {
        setWsConnected(true);
        if (notifConnectedOnce) {
          refreshNotifications();
        }
        notifConnectedOnce = true;
      };
      notifWs.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.type === 'sales.notification') {
            const item: SalesNotificationItem = {
              id: data.id,
              website_id: data.website_id,
              website_name: data.website_name,
              domain: data.domain,
              event_type: data.event_type,
              title: data.title,
              message: data.message,
              page_url: data.page_url || '/',
              session_id: data.session_id || '',
              visitor_source: data.visitor_source || '',
              is_read: false,
              created_at: data.created_at,
              conversation_id: data.conversation_id,
            };
            setNotifications((prev) => [item, ...prev.filter((n) => n.id !== item.id)]);
            if (soundRef.current) playChime();
            if (browserNotifRef.current && typeof Notification !== 'undefined' && Notification.permission === 'granted') {
              new Notification(item.title, { body: item.message });
            }
          }
        } catch {
          // ignore malformed payload
        }
      };
      notifWs.onerror = () => {
        if (notifWs && notifWs.readyState === WebSocket.OPEN) {
          notifWs.close();
        }
      };
      notifWs.onclose = () => {
        setWsConnected(false);
        if (!closedByUnmount) {
          notifReconnectTimer = setTimeout(connectNotifications, 3000);
        }
      };
    };

    const connectVisitors = () => {
      if (closedByUnmount) return;
      visitorWs = new WebSocket(buildWsUrl('/ws/website-traker/live-visitors/'));
      visitorWs.onopen = () => {
        if (visitorConnectedOnce) {
          refreshLiveVisitors();
        }
        visitorConnectedOnce = true;
      };
      visitorWs.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.type === 'visitor.update') {
            setLiveVisitors((prev) => {
              if (data.status === 'Offline') {
                return prev.filter((v) => v.session_id !== data.session_id);
              }
              const idx = prev.findIndex((v) => v.session_id === data.session_id);
              const updated: LiveVisitor = {
                session_id: data.session_id,
                website_id: data.website_id,
                website_name: data.website_name,
                domain: data.domain,
                current_page: data.current_page,
                landing_page: data.landing_page,
                referrer: '',
                country: '',
                device_type: data.device_type,
                browser: data.browser,
                os: data.os,
                source: data.source,
                medium: data.medium,
                status: data.status,
                first_seen: data.last_heartbeat,
                last_heartbeat: data.last_heartbeat,
                duration_seconds: idx >= 0 ? prev[idx].duration_seconds : 0,
              };
              if (idx >= 0) {
                const copy = [...prev];
                copy[idx] = updated;
                return copy;
              }
              return [updated, ...prev];
            });
          } else if (data.type === 'tracking.live_visitor' && data.visitor) {
            const v = data.visitor;
            setLiveVisitors((prev) => {
              if (v.status === 'Offline') {
                return prev.filter((item) => item.session_id !== v.session_id);
              }
              const idx = prev.findIndex((item) => item.session_id === v.session_id);
              const updated: LiveVisitor = {
                session_id: v.session_id,
                website_id: Number(v.website_id) || 0,
                website_name: v.website_name || v.domain || '',
                domain: v.domain || '',
                current_page: v.current_page || '/',
                landing_page: v.landing_page || '/',
                referrer: '',
                country: '',
                device_type: v.device_type || 'Desktop',
                browser: v.browser || 'Browser',
                os: '',
                source: '',
                medium: '',
                status: v.status === 'Online' ? 'Active' : v.status || 'Active',
                first_seen: v.entry_time || v.last_activity,
                last_heartbeat: v.last_activity,
                duration_seconds: idx >= 0 ? prev[idx].duration_seconds : 0,
              };
              if (idx >= 0) {
                const copy = [...prev];
                copy[idx] = updated;
                return copy;
              }
              return [updated, ...prev];
            });
          } else if (data.type === 'tracking.activity' && data.activity) {
            const act = data.activity as LiveActivityItem;
            setLiveActivities((prev) => [act, ...prev.filter((a) => a.id !== act.id)].slice(0, 50));
          }
        } catch {
          // ignore
        }
      };
      visitorWs.onerror = () => {
        if (visitorWs && visitorWs.readyState === WebSocket.OPEN) {
          visitorWs.close();
        }
      };
      visitorWs.onclose = () => {
        if (!closedByUnmount) {
          visitorReconnectTimer = setTimeout(connectVisitors, 3000);
        }
      };
    };

    connectNotifications();
    connectVisitors();
    const expiryTimer = setInterval(() => {
      refreshLiveVisitors();
    }, 15000);

    return () => {
      closedByUnmount = true;
      clearInterval(expiryTimer);
      if (notifReconnectTimer) clearTimeout(notifReconnectTimer);
      if (visitorReconnectTimer) clearTimeout(visitorReconnectTimer);
      if (notifWs) {
        notifWs.onopen = null;
        notifWs.onmessage = null;
        notifWs.onerror = null;
        notifWs.onclose = null;
        notifWs.close();
      }
      if (visitorWs) {
        visitorWs.onopen = null;
        visitorWs.onmessage = null;
        visitorWs.onerror = null;
        visitorWs.onclose = null;
        visitorWs.close();
      }
    };
  }, [refreshNotifications, refreshLiveVisitors]);

  const toggleSound = () => {
    playChime();
  };

  const requestBrowserNotif = async () => {
    if (typeof Notification === 'undefined') return;
    const perm = await Notification.requestPermission();
    setBrowserNotifEnabled(perm === 'granted');
  };

  const markAsRead = async (id: number) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
    try {
      await apiClient.post(`/notifications/${id}/read/`);
    } catch {
      // ignore
    }
  };

  const markAllAsRead = async () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    try {
      await apiClient.post('/notifications/read-all/');
    } catch {
      // ignore
    }
  };

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  return (
    <RealtimeContext.Provider
      value={{
        wsConnected,
        liveVisitors,
        liveActivities,
        notifications,
        unreadCount,
        soundEnabled,
        toggleSound,
        browserNotifEnabled,
        requestBrowserNotif,
        refreshNotifications,
        refreshLiveVisitors,
        markAsRead,
        markAllAsRead,
      }}
    >
      {children}
    </RealtimeContext.Provider>
  );
}

export function useRealtime() {
  const ctx = useContext(RealtimeContext);
  if (!ctx) throw new Error('useRealtime must be used inside RealtimeProvider');
  return ctx;
}
