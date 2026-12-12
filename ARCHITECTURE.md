# Website Tracker — Beginner-Friendly Architecture & File Guide

This guide explains **what every folder and file does**, **why it exists**, and **how all parts connect** in plain English.

---

## 1. How the Whole System Connects

```mermaid
flowchart LR
  Visitor["Visitor Browser (on a tracked website)"] -->|Loads| Script["/tracker.js (tracker_script.py)"]
  Script -->|POST /api/website-traker/collect/| Collect["collect_views.py"]
  Collect -->|Saves Session, Event, Lead| PG[("PostgreSQL (web_tracker)")]
  Collect -->|Broadcasts live update| Channels["Django Channels (consumers.py)"]
  Channels -->|WebSocket ws://...| ReactRT["RealtimeContext.tsx"]
  Google["GA4 / GTM / Search Console / Clarity"] -->|Background Sync| Snap["snapshot_service.py"]
  Snap -->|Saves ExternalAnalyticsSnapshot| PG
  PG -->|Reads aggregated data| Agg["aggregation_service.py"]
  Agg -->|REST JSON /api/analytics/...| ReactPages["React Dashboard, Reports & Connections"]
  ReactRT --> ReactPages
```

- **Backend (`backend/`)**: Python + Django + Daphne + PostgreSQL. Stores all 35 websites, receives live visitor events, syncs Google/Clarity APIs, and pushes real-time updates over WebSockets.
- **Frontend (`frontend/`)**: React + TypeScript + Tailwind CSS. Displays the dashboard, 35-website table, live visitors, leads, reports, and connection status.

---

## 2. Backend Folder Structure (`backend/`)

### `backend/config/` — Project Settings & Entrypoints
| File | Purpose | Connects To |
| :--- | :--- | :--- |
| `settings.py` | Main Django config (PostgreSQL, CORS, Channels, email, `.env` loading). | `.env`, all Django apps |
| `urls.py` | Root URL router (`/tracker.js`, `/api/website-traker/...`, `/api/analytics/...`). | `tracker/urls.py`, `analytics/urls.py` |
| `asgi.py` | Entrypoint used by **Daphne** to serve both HTTP APIs and WebSockets. | `tracker/routing.py` |
| `wsgi.py` | Standard HTTP-only entrypoint (not used for WebSockets). | `settings.py` |
| `analytics_websites.json` | Initial seed/backup list of websites (PostgreSQL is now the primary source). | `sync_websites_config.py` |

### `backend/tracker/` — Core Database, Uptime, Live Visitors, Leads & Chat
| File | Purpose | Connects To |
| :--- | :--- | :--- |
| `models.py` | Defines all PostgreSQL tables (`Website`, `TrackingConfiguration`, `VisitorSession`, `LiveVisitorState`, `VisitorEvent`, `Lead`, `SalesNotification`, `ChatConversation`, `ExternalAnalyticsSnapshot`, `GoogleOAuthCredential`). | PostgreSQL |
| `serializers.py` | Converts PostgreSQL models into clean JSON for React (hiding secrets). | `views.py` |
| `urls.py` | API routes under `/api/website-traker/...`. | `views.py`, `collect_views.py`, `realtime_views.py` |
| `views.py` | Website CRUD, uptime check triggers, and first-party dashboard/report endpoints. | `models.py`, `services.py` |
| `services.py` | HTTP uptime checker (`check_website_uptime`) + activity logging. | `models.py` |
| `tracker_script.py` | Serves `/tracker.js` (JavaScript installed on websites) and `/test-visitor/` (local test page). | `collect_views.py` |
| `collect_views.py` | Receives events from `/tracker.js`, validates domain & tracking ID, saves to PostgreSQL, and broadcasts WebSocket alerts. | `models.py`, `analytics_sync.py`, `consumers.py` |
| `analytics_sync.py` | Updates daily counters in `AnalyticsDaily`. | `collect_views.py` |
| `realtime_views.py` | APIs for live visitors, visitor events, sales notifications, CRM leads, and agent chat. | `models.py`, `consumers.py` |
| `routing.py` | WebSocket URL routes (`/ws/website-traker/notifications/`, `/live-visitors/`, `/chat/<id>/`). | `consumers.py` |
| `consumers.py` | Handles live WebSocket connections and pushes updates to React. | `RealtimeContext.tsx` |
| `cors_signals.py` | Enables cross-origin requests on `/api/website-traker/collect/` so external websites can send events. | `settings.py` |
| `email_service.py` | Sends email alerts when a confirmed form lead is submitted. | `collect_views.py` |
| `permissions.py` | Role guard (`Developer` vs `Viewer` header check). | `views.py`, `analytics_views.py` |
| `management/commands/` | CLI commands: `seed_websites`, `check_uptime`, `sync_websites_config`, `discover_google_properties`, `sync_analytics_snapshots`. | PostgreSQL & Google APIs |

### `backend/analytics/` — Google (GA4, GTM, GSC) & Microsoft Clarity Integrations
| File | Purpose | Connects To |
| :--- | :--- | :--- |
| `urls.py` | API routes under `/api/analytics/...` (dashboard, connections, refresh, OAuth). | `views/analytics_views.py`, `views/oauth_views.py` |
| `views/analytics_views.py` | Serves dashboard aggregates, 35-site connection matrix, and per-site refresh endpoints. | `services/*` |
| `views/oauth_views.py` | Google OAuth 2.0 login flow (`/google/oauth/start/`, `/callback/`, `/discover/`). | `utils/authentication.py` |
| `utils/authentication.py` | Loads/decrypts Google OAuth tokens and per-site Clarity tokens from `.env` / PostgreSQL. | `.env`, `GoogleOAuthCredential` |
| `services/ga4_service.py` | Fetches GA4 traffic, users, sessions, devices, and countries. | Google Analytics Data API |
| `services/gtm_service.py` | Fetches GTM container, workspace, tags, and published status. | Google Tag Manager API |
| `services/gsc_service.py` | Fetches Search Console clicks, impressions, CTR, queries, and pages. | Google Search Console API |
| `services/clarity_service.py` | Fetches Microsoft Clarity engagement, scroll depth, rage/dead clicks. | Clarity Data Export API |
| `services/google_discovery_service.py` | Auto-discovers GA4/GTM/GSC IDs across your Google account and matches exact domains. | `TrackingConfiguration` |
| `services/snapshot_service.py` | Saves API responses into PostgreSQL `ExternalAnalyticsSnapshot` with retry & rate-limit protection. | `models.py` |
| `services/aggregation_service.py` | Aggregates GA4 & GSC totals strictly from PostgreSQL snapshots (no live API calls on page load). | `analytics_views.py` |
| `services/website_config_service.py` | Reads the 35 website configs from PostgreSQL as the single source of truth. | `models.py` |

*(Legacy files kept for backward compatibility: `tracker/ga4_service.py`, `analytics/urls_tracking.py`, `analytics/views/tracking_views.py`, `analytics/services/live_tracking_service.py`, `analytics/static/tracker/website-tracker.js`.)*

---

## 3. Frontend Folder Structure (`frontend/src/`)

| Folder / File | Purpose | Connects To |
| :--- | :--- | :--- |
| `main.tsx` | Mounts React into `index.html`. | `App.tsx` |
| `App.tsx` | Sets up React Query, Context Providers, and page routes (`/website-traker/*`). | `pages/*`, `context/*` |
| `api/wsUrl.ts` | Builds HTTP and WebSocket (`ws://` / `wss://`) base URLs. | `client.ts`, `RealtimeContext.tsx` |
| `api/client.ts` | Axios clients for `/api/website-traker` and `/api/tracking`. | `TrackerContext.tsx`, pages |
| `api/analyticsApi.ts` | Axios client & TypeScript types for `/api/analytics` (GA4, GTM, GSC, Clarity, Connections). | `DashboardPage.tsx`, `ReportsPage.tsx`, `ConnectionsMappingPanel.tsx` |
| `context/TrackerContext.tsx` | Global state for the 35 websites, leads, activity logs, date filters, and role (`Developer`/`Viewer`). | All pages |
| `context/RealtimeContext.tsx` | Maintains live WebSocket connections for Live Visitors and Sales Notifications. | `LiveVisitorsPage.tsx`, `Layout.tsx` |
| `components/Layout.tsx` | Sidebar navigation, top search bar, notification bell, and role switcher. | All pages |
| `components/analytics/*` | Reusable panels for GA4, GTM, GSC, Clarity, Heatmaps, and `ConnectionsMappingPanel.tsx` (35-site mapping table). | `WebsitesPage.tsx`, `WebsiteDetailsPage.tsx` |
| `pages/DashboardPage.tsx` | Main overview: uptime summary, PostgreSQL GA4/GSC/GTM/Clarity snapshots, trends, and top sites. | `TrackerContext`, `analyticsApi` |
| `pages/WebsitesPage.tsx` | Two tabs: **Websites & Uptime (35)** and **Google & Clarity Connections**. | `ConnectionsMappingPanel.tsx` |
| `pages/WebsiteDetailsPage.tsx` | Detailed 7-tab view for a single website (Overview, GA4/GTM, GSC, Page Views, Clicks, Leads, Heatmaps). | `analyticsApi`, `apiClient` |
| `pages/LiveVisitorsPage.tsx` | Real-time active visitors table and live Activity Feed via WebSockets. | `RealtimeContext` |
| `pages/ReportsPage.tsx` | Cross-website GA4, GSC, tracker, lead, and uptime comparison + real CSV export. | `analyticsApi`, `TrackerContext` |
| `pages/LeadsPage.tsx`, `NotificationsPage.tsx`, `ActivityLogPage.tsx`, `DevicesPage.tsx`, `UsersPage.tsx` | CRM leads, sales alerts, audit log, device breakdown, and user role views. | `apiClient`, `RealtimeContext` |

---

## 4. Common Local Commands (VS Code Terminal)

```powershell
# 1. Start Backend (Daphne ASGI for HTTP + WebSockets)
cd backend
.\.venv\Scripts\daphne.exe -b 127.0.0.1 -p 8000 config.asgi:application

# 2. Start Frontend (Vite dev server)
cd frontend
npm run dev

# 3. Sync Google/Clarity snapshots into PostgreSQL
cd backend
.\.venv\Scripts\python.exe manage.py sync_analytics_snapshots

# 4. Run uptime check across all 35 websites
cd backend
.\.venv\Scripts\python.exe manage.py check_uptime
```
