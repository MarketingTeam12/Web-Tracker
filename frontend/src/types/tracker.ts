export type WebsiteStatus = 'Live' | 'Down' | 'Checking' | 'Unknown';

export type UserRole = 'Developer' | 'Viewer';

export type DateRangePreset =
  | 'today'
  | 'yesterday'
  | '7d'
  | '30d'
  | '90d'
  | 'month'
  | 'custom';

export type LeadEventType =
  | 'Contact Form'
  | 'Enquiry Form'
  | 'Request a Quote'
  | 'Appointment Request'
  | 'Confirmed Lead'
  | 'Phone Click'
  | 'WhatsApp Click'
  | 'Email Click';

export const CONFIRMED_LEAD_TYPES: LeadEventType[] = [
  'Contact Form',
  'Enquiry Form',
  'Request a Quote',
  'Appointment Request',
  'Confirmed Lead',
];

export const INTENT_CLICK_TYPES: LeadEventType[] = [
  'Phone Click',
  'WhatsApp Click',
  'Email Click',
];

export interface TrackingConfig {
  public_tracking_id?: string;
  gtm_container_id: string;
  ga4_property_id: string;
  ga4_measurement_id: string;
  clarity_project_id: string;
  tracking_enabled: boolean;
  visitor_tracking_enabled?: boolean;
  lead_tracking_enabled?: boolean;
  chat_enabled?: boolean;
  email_notifications_enabled?: boolean;
  last_received_event_at?: string | null;
  connection_status: 'Connected' | 'Configured' | 'Partial' | 'Not Configured' | 'Ready';
}

export interface Website {
  id: number;
  name: string;
  domain: string;
  url: string;
  language: string;
  status: WebsiteStatus;
  http_status_code: number | null;
  response_time: number | null; // in ms
  last_checked: string;
  visitors: number;
  live_users: number;
  page_views: number;
  button_clicks: number;
  leads: number;
  intent_clicks: number;
  tracking: TrackingConfig;
}

export interface LeadEvent {
  id: number;
  website_id: number;
  website_name: string;
  domain: string;
  event_type: LeadEventType;
  is_confirmed_lead: boolean;
  landing_page: string;
  source: string;
  medium: string;
  created_at: string;
}

export interface ActivityLogItem {
  id: number;
  website_id?: number;
  website_name: string;
  action: string;
  category: 'Uptime' | 'Lead' | 'Tracking' | 'Website' | 'Settings';
  actor: string;
  details: string;
  created_at: string;
}

export interface TrackerUser {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  status: 'Active' | 'Inactive';
  last_active: string;
}

export interface DailyTrendPoint {
  label: string;
  visitors: number;
  previousVisitors: number;
  pageViews: number;
  buttonClicks: number;
  confirmedLeads: number;
  intentClicks: number;
}
