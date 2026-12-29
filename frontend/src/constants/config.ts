/** Non-string configuration values. No magic numbers elsewhere. */
export const PAGINATION = {
  defaultPage: 1,
  defaultSize: 20,
  gridSize: 200,
} as const

export const HEALTH_STATUS_OK = 'ok' as const

/** Redux slice names, also used as action-type prefixes. */
export const SLICE = {
  health: 'health',
  auth: 'auth',
  rooms: 'rooms',
  contracts: 'contracts',
  meters: 'meters',
  invoices: 'invoices',
  services: 'services',
  users: 'users',
  leads: 'leads',
  dashboard: 'dashboard',
  publicSite: 'publicSite',
  tenant: 'tenant',
  household: 'household',
  buildings: 'buildings',
  moveOut: 'moveOut',
  moveOutNotices: 'moveOutNotices',
} as const

/** Async thunk request states. */
export const STATUS = {
  idle: 'idle',
  loading: 'loading',
  succeeded: 'succeeded',
  failed: 'failed',
} as const

/** Domain enums. Mirrors the same names in backend app/core/constants.py. */
export const USER_ROLE = {
  admin: 'admin',
  manager: 'manager',
  tenant: 'tenant',
} as const

export const CONTRACT_TEMPLATE = {
  roomRental: 'room-rental-v1',
  anCuHome: 'an-cu-home-v1',
} as const

export const VIETQR_BIN_PATTERN = '[0-9]{6}'
export const BUILDING_SETTINGS_FIELD = {
  nonBlank: '.*\\S.*',
  textMax: 2000,
  phone: String.raw`\+?[0-9][0-9 .\(\)\-]{5,23}`,
  idNumber: '[0-9]{9,12}',
  accountNumber: '[0-9]{1,19}',
} as const

export const ROOM_STATUS = {
  available: 'available',
  occupied: 'occupied',
  maintenance: 'maintenance',
  overdue: 'overdue',
} as const

/** The homepage lists vacant rooms and rooms freeing up soon; this is the second filter value. */
export const ROOM_FILTER_SOON = 'soon'

export const ROOM_TYPE = {
  studio: 'studio',
  oneBedroom: '1pn',
  twoBedroom: '2pn',
} as const

export const CONTRACT_STATUS = {
  active: 'active',
  expiring: 'expiring',
  terminated: 'terminated',
  overdue: 'overdue',
} as const

export const CONTRACT_INTAKE_STATUS = {
  invited: 'invited',
  submitted: 'submitted',
  needsRevision: 'needs_revision',
  approving: 'approving',
  approved: 'approved',
  cancelled: 'cancelled',
} as const

export const PASSWORD_MIN = 6
export const PASSWORD_MAX_BYTES = 72

export const PAYMENT_CYCLE = {
  monthly: 'monthly',
  quarterly: 'quarterly',
} as const

export const INVOICE_STATUS = {
  draft: 'draft',
  sent: 'sent',
  unpaid: 'unpaid',
  partiallyPaid: 'partially_paid',
  paid: 'paid',
} as const

export const LEAD_STATUS = {
  new: 'new',
  contacted: 'contacted',
  closed: 'closed',
} as const

export const NOTICE_STATUS = {
  new: 'new',
  seen: 'seen',
} as const

/** Notice shorter than this many days is flagged. Mirrors Limits.SHORT_NOTICE_DAYS. */
export const SHORT_NOTICE_DAYS = 30

export const SERVICE_CATEGORY = {
  metered: 'metered',
  fixed: 'fixed',
} as const

/** Mirrors `ServiceCode` in `app/core/constants.py`: the codes the invoice
 *  formula reads directly, so a meter reading can be found on an invoice line
 *  by code instead of by position. */
export const SERVICE_CODE = {
  electricity: 'electricity',
  water: 'water',
} as const

export const SERVICE_UNIT = {
  perKwh: 'kwh',
  perCubicMeter: 'm3',
  perRoom: 'room',
  perPerson: 'person',
  perMonth: 'month',
  perEv: 'ev',
} as const

/** Most electric vehicles one contract may declare; mirrors Limits.EV_MAX in the backend. */
export const EV_MAX = 20 as const

export const METER_FILTER = {
  all: 'all',
  missingElectric: 'missing_electric',
  missingWater: 'missing_water',
  complete: 'complete',
} as const

/** Revenue chart windows offered by the dashboard filter. */
export const REVENUE_RANGE = {
  month: 1,
  quarter: 3,
  year: 12,
} as const

/** Where the JWT is kept so a reload does not sign the user out. */
export const STORAGE_KEY = {
  token: 'motel.token',
  building: 'motel.building',
  buildingOwner: 'motel.building.owner',
} as const

export const ROUTE_PATH = {
  home: '/',
  login: '/login',
  verifyEmail: '/verify-email',
  contractIntake: '/contract-intake',
  admin: '/admin',
  adminRooms: '/admin/rooms',
  adminContracts: '/admin/contracts',
  adminMeters: '/admin/meters',
  adminInvoices: '/admin/invoices',
  adminServices: '/admin/services',
  adminUsers: '/admin/users',
  adminBuildings: '/admin/buildings',
  adminLeads: '/admin/leads',
  adminMoveOut: '/admin/move-out',
  tenant: '/tenant',
  tenantProfile: '/tenant/profile',
} as const

/** Locale used for every currency and number format in the UI. */
export const LOCALE = 'vi-VN' as const
export const CURRENCY = 'VND' as const

/**
 * Advisor's Zalo, in international form without the leading 0 or '+': Zalo's
 * link takes the number exactly like this.
 */
export const ZALO_PHONE = '0839930808' as const
export const ZALO_URL = `https://zalo.me/${ZALO_PHONE}` as const
export const CONTACT_TEL = `tel:+84${ZALO_PHONE.slice(1)}` as const

export const CONTACT_FORM_ANCHOR = 'contact-form' as const
export const ROOMS_ANCHOR = 'rooms' as const
export const AMENITIES_ANCHOR = 'amenities' as const
export const PROCESS_ANCHOR = 'process' as const
export const FAQ_ANCHOR = 'faq' as const
export const PRICING_ANCHOR = 'pricing' as const

/** Key-less Google Maps endpoints; the encoded address is appended. */
export const MAPS_EMBED_BASE = 'https://www.google.com/maps?output=embed&q=' as const
export const MAPS_SEARCH_BASE = 'https://www.google.com/maps/search/?api=1&query=' as const

/** Opening window for room viewings; mirrors Limits.VISIT_TIME_* in the backend. */
export const VISIT_TIME_MIN = '08:00' as const
export const VISIT_TIME_MAX = '20:00' as const

/**
 * Photography the homepage leans on. Remote like the seeded room images, so the
 * repo stays free of stock photos; the drawn icons live in src/assets instead.
 */
export const HOME_MEDIA = {
  building: 'https://images.unsplash.com/photo-1545324418-cc1a3fa10c00?w=1600&q=80',
  hero: 'https://images.unsplash.com/photo-1522708323590-d24dbb6b0267?w=1400&q=80',
} as const

/**
 * Names of the files the CMS saves from a binary response. A blob URL carries
 * no `Content-Disposition`, so the name is set on the download link here.
 */
export const DOWNLOAD_FILENAME = {
  contractDocument: (room: string) => `hop-dong-${room}.docx`,
} as const

/** How long the stat counters take to run up to their real value. */
export const COUNT_UP_MS = 900 as const

/** Stagger between cards in a revealing grid. */
export const STAGGER_MS = 70 as const

export const BUILDING_ACCESS = { view: 'view', edit: 'edit' } as const
export const MANAGER_SWITCHER_MIN = 3
export const ACCESS_DENIED_EVENT = 'cms-access-denied'
export const ACCESS_DENIED_STATUSES = [403, 404]
