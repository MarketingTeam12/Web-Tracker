import type {
  ActivityLogItem,
  DailyTrendPoint,
  LeadEvent,
  LeadEventType,
  TrackerUser,
  Website,
} from '../types/tracker';
import { CONFIRMED_LEAD_TYPES } from '../types/tracker';

const DOMAINS_35: string[] = [
  'honeytranslations.com',
  'honeytranslations.in',
  'honeytranslation.in',
  'honeytranslations.co.in',
  'honeytranslations.ae',
  'honeyuniversal.com',
  'hanioo.cn',
  'hanioo.co.uk',
  'hanioo.us',
  'hanioo.ch',
  'hanioo.de',
  'hanioo.nl',
  'hanioo.co.za',
  'hanioo.cz',
  'hanioo.at',
  'hanioo.ad',
  'hanioo.cv',
  'hanioo.bz',
  'hanioo.com',
  'hanioo.in',
  'hanioo.pw',
  'hanioo.cc',
  'hanioo.co.nz',
  'hanioo.li',
  'honeyautomations.com',
  'honeytranslation.com',
  'honeytranslation.co.in',
  'honeystudyabroad.com',
  'honeyattestation.com',
  'hanioo.me',
  'hanioo.co.in',
  'hanioo.pl',
  'hanioo.app',
  'hanioo.org',
  'hanioo.tw',
];

function formatSiteName(domain: string): string {
  const base = domain.split('.')[0];
  const tld = domain.slice(base.length + 1).toUpperCase();
  const prettyBase = base
    .replace('honeytranslations', 'Honey Translations')
    .replace('honeytranslation', 'Honey Translation')
    .replace('honeyuniversal', 'Honey Universal')
    .replace('honeyautomations', 'Honey Automations')
    .replace('honeystudyabroad', 'Honey Study Abroad')
    .replace('honeyattestation', 'Honey Attestation')
    .replace('hanioo', 'Hanioo');
  return `${prettyBase} (${tld})`;
}

function inferLanguage(domain: string): string {
  if (domain === 'hanioo.in') return 'English';
  if (domain.endsWith('.cn') || domain.endsWith('.tw')) return 'Chinese';
  if (domain.endsWith('.de') || domain.endsWith('.at') || domain.endsWith('.ch')) return 'German';
  if (domain.endsWith('.nl')) return 'Dutch';
  if (domain.endsWith('.cz')) return 'Czech';
  if (domain.endsWith('.pl')) return 'Polish';
  if (domain.endsWith('.ae')) return 'Arabic / English';
  return 'English';
}

export const INITIAL_WEBSITES: Website[] = DOMAINS_35.map((domain, index) => {
  const id = index + 1;
  const isDown = index === 15 || index === 20; // demo 2 down sites
  const isUnknown = index === 33;
  const status = isDown ? 'Down' : isUnknown ? 'Unknown' : 'Live';
  const visitors = isDown ? 0 : 1200 + ((index * 733) % 14500);
  const page_views = isDown ? 0 : Math.round(visitors * (2.4 + (index % 3) * 0.4));
  const button_clicks = isDown ? 0 : Math.round(visitors * 0.22);
  const leads = isDown ? 0 : 8 + ((index * 7) % 64);
  const intent_clicks = isDown ? 0 : leads + 12 + ((index * 5) % 40);
  const hasIds = index < 12;

  return {
    id,
    name: formatSiteName(domain),
    domain,
    url: `https://${domain}`,
    language: inferLanguage(domain),
    status,
    http_status_code: isDown ? 503 : isUnknown ? null : 200,
    response_time: isDown ? null : isUnknown ? null : 140 + ((index * 37) % 380),
    last_checked: '2026-12-04 10:20 AM',
    visitors,
    live_users: isDown ? 0 : 4 + ((index * 9) % 52),
    page_views,
    button_clicks,
    leads,
    intent_clicks,
    tracking: {
      gtm_container_id: hasIds ? `GTM-${1000 + id}WT` : '',
      ga4_property_id: hasIds ? `${390000000 + id}` : '',
      ga4_measurement_id: hasIds ? `G-${id}WT8X90` : '',
      clarity_project_id: index < 8 ? `clr_${domain.replace(/\./g, '_')}` : '',
      tracking_enabled: hasIds,
      connection_status: hasIds ? 'Configured' : index < 20 ? 'Partial' : 'Not Configured',
    },
  };
});

export const DEMO_TREND_7D: DailyTrendPoint[] = [
  { label: 'Mon', visitors: 52100, previousVisitors: 44800, pageViews: 132400, buttonClicks: 18200, confirmedLeads: 142, intentClicks: 280 },
  { label: 'Tue', visitors: 58400, previousVisitors: 49200, pageViews: 149100, buttonClicks: 21400, confirmedLeads: 168, intentClicks: 310 },
  { label: 'Wed', visitors: 67200, previousVisitors: 54100, pageViews: 171800, buttonClicks: 24900, confirmedLeads: 195, intentClicks: 342 },
  { label: 'Thu', visitors: 64900, previousVisitors: 55800, pageViews: 166200, buttonClicks: 23100, confirmedLeads: 184, intentClicks: 325 },
  { label: 'Fri', visitors: 74300, previousVisitors: 61200, pageViews: 189400, buttonClicks: 27800, confirmedLeads: 221, intentClicks: 390 },
  { label: 'Sat', visitors: 71800, previousVisitors: 59400, pageViews: 181000, buttonClicks: 25600, confirmedLeads: 204, intentClicks: 360 },
  { label: 'Sun', visitors: 81500, previousVisitors: 66900, pageViews: 204300, buttonClicks: 29400, confirmedLeads: 238, intentClicks: 412 },
];

const EVENT_TYPES: LeadEventType[] = [
  'Contact Form',
  'Enquiry Form',
  'Request a Quote',
  'Appointment Request',
  'Confirmed Lead',
  'Phone Click',
  'WhatsApp Click',
  'Email Click',
];

const LANDING_PAGES = [
  '/contact-us',
  '/request-quote',
  '/services/certified-translation',
  '/attestation-services',
  '/study-abroad-consultation',
  '/pricing',
];

const SOURCES = ['google', 'direct', 'linkedin', 'bing', 'facebook'];
const MEDIUMS = ['organic', 'cpc', '(none)', 'referral', 'social'];

export const INITIAL_LEAD_EVENTS: LeadEvent[] = Array.from({ length: 24 }, (_, idx) => {
  const site = INITIAL_WEBSITES[idx % 12];
  const eventType = EVENT_TYPES[idx % EVENT_TYPES.length];
  return {
    id: idx + 1,
    website_id: site.id,
    website_name: site.name,
    domain: site.domain,
    event_type: eventType,
    is_confirmed_lead: CONFIRMED_LEAD_TYPES.includes(eventType),
    landing_page: LANDING_PAGES[idx % LANDING_PAGES.length],
    source: SOURCES[idx % SOURCES.length],
    medium: MEDIUMS[idx % MEDIUMS.length],
    created_at: `2026-12-04 ${String(10 - (idx % 9)).padStart(2, '0')}:${String((idx * 13) % 60).padStart(2, '0')} AM`,
  };
});

export const INITIAL_ACTIVITY_LOGS: ActivityLogItem[] = [
  {
    id: 1,
    website_id: 20,
    website_name: 'Hanioo (IN)',
    action: 'Status Checked — Live (200 OK)',
    category: 'Uptime',
    actor: 'System Monitor',
    details: 'Responded in 182 ms; language verified as English.',
    created_at: '2026-12-04 10:20 AM',
  },
  {
    id: 2,
    website_id: 1,
    website_name: 'Honey Translations (COM)',
    action: 'Confirmed Lead Captured',
    category: 'Lead',
    actor: 'Lead Tracker',
    details: 'Request a Quote submission on /request-quote (google / organic).',
    created_at: '2026-12-04 10:14 AM',
  },
  {
    id: 3,
    website_id: 16,
    website_name: 'Hanioo (AD)',
    action: 'Uptime Alert — Marked Down',
    category: 'Uptime',
    actor: 'System Monitor',
    details: 'HTTP 503 Service Unavailable after retry threshold.',
    created_at: '2026-12-04 09:58 AM',
  },
  {
    id: 4,
    website_id: 29,
    website_name: 'Honey Attestation (COM)',
    action: 'Lead-Intent Click Logged',
    category: 'Lead',
    actor: 'Lead Tracker',
    details: 'WhatsApp Click on /attestation-services (not counted as confirmed lead).',
    created_at: '2026-12-04 09:42 AM',
  },
  {
    id: 5,
    website_id: 2,
    website_name: 'Honey Translations (IN)',
    action: 'Tracking IDs Updated',
    category: 'Tracking',
    actor: 'Developer Admin',
    details: 'Saved GTM Container ID and GA4 Measurement ID.',
    created_at: '2026-12-04 09:15 AM',
  },
];

export const INITIAL_USERS: TrackerUser[] = [
  {
    id: 1,
    name: 'Aarav Sharma',
    email: 'aarav@honeytranslations.com',
    role: 'Developer',
    status: 'Active',
    last_active: 'Just now',
  },
  {
    id: 2,
    name: 'Priya Nair',
    email: 'priya@hanioo.in',
    role: 'Developer',
    status: 'Active',
    last_active: '18 mins ago',
  },
  {
    id: 3,
    name: 'Rohan Mehta',
    email: 'rohan@honeyuniversal.com',
    role: 'Viewer',
    status: 'Active',
    last_active: '1 hour ago',
  },
  {
    id: 4,
    name: 'Sneha Verma',
    email: 'sneha@honeyautomations.com',
    role: 'Viewer',
    status: 'Active',
    last_active: 'Yesterday',
  },
];
