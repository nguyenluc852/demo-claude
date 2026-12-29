"""Every literal value used for routing, paging, storage, and headers lives here.

Nothing else in the codebase may contain a bare string or magic number for these.
`src/constants/api.ts` on the frontend mirrors the route table — change both together.
"""

from enum import StrEnum
from typing import Final


class ApiPrefix:
    ROOT: Final = "/api"
    V1: Final = "/v1"


class Route:
    HEALTH: Final = "/health"
    ITEMS: Final = "/items"
    ITEM_DETAIL: Final = "/items/{item_id}"

    # Auth
    AUTH_LOGIN: Final = "/auth/login"
    AUTH_CHANGE_PASSWORD: Final = "/auth/change-password"
    AUTH_ME: Final = "/auth/me"
    AUTH_VERIFY: Final = "/auth/verify"
    AUTH_RESEND_VERIFICATION: Final = "/auth/resend-verification"

    # Users
    USERS: Final = "/users"
    USER_DETAIL: Final = "/users/{user_id}"

    # Rooms
    ROOMS: Final = "/rooms"
    ROOMS_GRID: Final = "/rooms/grid"
    ROOM_DETAIL: Final = "/rooms/{room_id}"

    # Contracts
    CONTRACTS: Final = "/contracts"
    CONTRACT_DETAIL: Final = "/contracts/{contract_id}"
    CONTRACT_RESIDENTS: Final = "/contracts/{contract_id}/residents"
    CONTRACT_RESIDENT_DETAIL: Final = "/contracts/{contract_id}/residents/{resident_id}"
    CONTRACT_VEHICLES: Final = "/contracts/{contract_id}/vehicles"
    CONTRACT_VEHICLE_DETAIL: Final = "/contracts/{contract_id}/vehicles/{vehicle_id}"
    CONTRACT_FINAL_INVOICE: Final = "/contracts/{contract_id}/final-invoice"
    CONTRACT_DOCUMENT: Final = "/contracts/{contract_id}/document"

    CONTRACT_INTAKES: Final = "/contract-intakes"
    CONTRACT_INTAKE_DETAIL: Final = "/contract-intakes/{intake_id}"
    CONTRACT_INTAKE_REQUEST_REVISION: Final = "/contract-intakes/{intake_id}/request-revision"
    CONTRACT_INTAKE_REISSUE: Final = "/contract-intakes/{intake_id}/reissue"
    CONTRACT_INTAKE_CANCEL: Final = "/contract-intakes/{intake_id}/cancel"
    CONTRACT_INTAKE_APPROVE: Final = "/contract-intakes/{intake_id}/approve"
    PUBLIC_CONTRACT_INTAKE: Final = "/public/contract-intake"
    CONTRACT_INTAKE_FORM: Final = "/contract-intake"

    # Meter readings
    METERS: Final = "/meters"
    METER_DETAIL: Final = "/meters/{room_id}"

    # Invoices
    INVOICES: Final = "/invoices"
    INVOICE_DETAIL: Final = "/invoices/{invoice_id}"
    INVOICE_SEND: Final = "/invoices/{invoice_id}/send"
    INVOICE_PAYMENT: Final = "/invoices/{invoice_id}/payment"
    INVOICE_PDF: Final = "/invoices/{invoice_id}/pdf"
    INVOICE_DISPATCH: Final = "/invoices/dispatch"

    # Master data — service prices
    SERVICES: Final = "/services"
    SERVICE_DETAIL: Final = "/services/{service_id}"

    # Leads (homepage contact form)
    LEADS: Final = "/leads"
    LEAD_DETAIL: Final = "/leads/{lead_id}"

    # Dashboard
    DASHBOARD_SUMMARY: Final = "/dashboard/summary"
    DASHBOARD_REVENUE: Final = "/dashboard/revenue"

    # Buildings
    BUILDINGS: Final = "/buildings"
    BUILDING_DETAIL: Final = "/buildings/{building_id}"
    BUILDING_SETTINGS: Final = "/buildings/{building_id}/settings"

    # Public (unauthenticated) surface for the homepage
    PUBLIC_ROOMS: Final = "/public/rooms"
    PUBLIC_LEADS: Final = "/public/leads"
    PUBLIC_SERVICES: Final = "/public/services"
    PUBLIC_PAYMENT_QR: Final = "/public/payment-qr.png"
    PUBLIC_INVOICE_QR: Final = "/public/invoices/{invoice_id}/payment-qr/{token}.png"

    # Tenant self-service portal
    TENANT_ME: Final = "/tenant/me"
    TENANT_INVOICES: Final = "/tenant/invoices"
    TENANT_RESIDENTS: Final = "/tenant/residents"
    TENANT_RESIDENT_DETAIL: Final = "/tenant/residents/{resident_id}"
    TENANT_VEHICLES: Final = "/tenant/vehicles"
    TENANT_VEHICLE_DETAIL: Final = "/tenant/vehicles/{vehicle_id}"
    TENANT_MOVE_OUT: Final = "/tenant/move-out"
    # The price list that applies to the signed-in tenant's contract.
    TENANT_SERVICES: Final = "/tenant/services"

    # Move-out notices, as staff see them
    MOVE_OUT_NOTICES: Final = "/move-out-notices"
    MOVE_OUT_NOTICE_DETAIL: Final = "/move-out-notices/{notice_id}"


class Tag:
    HEALTH: Final = "health"
    ITEMS: Final = "items"
    AUTH: Final = "auth"
    USERS: Final = "users"
    ROOMS: Final = "rooms"
    CONTRACTS: Final = "contracts"
    CONTRACT_INTAKES: Final = "contract-intakes"
    METERS: Final = "meters"
    INVOICES: Final = "invoices"
    SERVICES: Final = "services"
    LEADS: Final = "leads"
    DASHBOARD: Final = "dashboard"
    PUBLIC: Final = "public"
    TENANT: Final = "tenant"
    BUILDINGS: Final = "buildings"
    MOVE_OUT: Final = "move-out"


class Collection:
    """MongoDB collection names."""

    USERS: Final = "users"
    ROOMS: Final = "rooms"
    CONTRACTS: Final = "contracts"
    CONTRACT_INTAKES: Final = "contract_intakes"
    METER_READINGS: Final = "meter_readings"
    INVOICES: Final = "invoices"
    SERVICES: Final = "services"
    LEADS: Final = "leads"
    RESIDENTS: Final = "residents"
    VEHICLES: Final = "vehicles"
    BUILDINGS: Final = "buildings"
    MOVE_OUT_NOTICES: Final = "move_out_notices"


class Field:
    """Document field names used in queries, sorts, and index definitions."""

    BUILDING_SETTINGS: Final = "settings"
    CONTRACT_SETTINGS_SNAPSHOT: Final = "contract_settings_snapshot"
    PAYMENT_SNAPSHOT: Final = "payment_snapshot"
    INVOICE_WRITE_CLAIM: Final = "write_claim"
    CLAIM_TOKEN: Final = "token"
    QR_TOKEN: Final = "qr_token"
    QR_PAYLOAD: Final = "qr_payload"
    SENT_AT: Final = "sent_at"
    BUILDING_ACCESS: Final = "building_access"
    UNVERIFIED_BUILDING_ID: Final = "unverified_building_id"
    ID: Final = "_id"
    EMAIL: Final = "email"
    USERNAME: Final = "username"
    PASSWORD_HASH: Final = "password_hash"
    AUTH_VERSION: Final = "auth_version"
    ROLE: Final = "role"
    ROOM_ID: Final = "room_id"
    ROOM_NUMBER: Final = "room_number"
    CONTRACT_ID: Final = "contract_id"
    STATUS: Final = "status"
    PERIOD: Final = "period"
    CODE: Final = "code"
    CREATED_AT: Final = "created_at"
    FLOOR: Final = "floor"
    AREA: Final = "area"
    BASE_PRICE: Final = "base_price"
    UNIT_PRICE: Final = "unit_price"
    UNIT: Final = "unit"
    VERIFICATION_TOKEN: Final = "verification_token"
    TOTAL: Final = "total"
    PAID_AMOUNT: Final = "paid_amount"
    DUE_DATE: Final = "due_date"
    OCCUPANTS: Final = "occupants"
    RESIDENT_COUNT: Final = "resident_count"
    OWNER_RESIDENT_ID: Final = "owner_resident_id"
    PLATE: Final = "plate"
    VISIT_DATE: Final = "visit_date"
    VISIT_TIME: Final = "visit_time"
    NAME: Final = "name"
    ACTIVE: Final = "active"
    CATEGORY: Final = "category"
    BUILDING_ID: Final = "building_id"
    ADDRESS: Final = "address"
    ELECTRIC_VEHICLES: Final = "electric_vehicles"
    # Ticked on a contract to bill the shared washing machine; absent reads false.
    USES_LAUNDRY: Final = "uses_laundry"
    START_DATE: Final = "start_date"
    # A final invoice bills part of its period; both stay null on a full month.
    DAYS_STAYED: Final = "days_stayed"
    DAYS_IN_PERIOD: Final = "days_in_period"
    MOVE_OUT_DATE: Final = "move_out_date"
    REASON: Final = "reason"
    UPDATED_AT: Final = "updated_at"
    TENANT_NAME: Final = "tenant_name"
    TENANT_PHONE: Final = "tenant_phone"
    TENANT_EMAIL: Final = "tenant_email"
    TENANT_BINDING_PENDING: Final = "tenant_binding_pending"
    REVISION: Final = "revision"
    TOKEN_DIGEST: Final = "token_digest"
    EXPIRES_AT: Final = "expires_at"
    SUBMISSION: Final = "submission"
    CONTRACT_CREATION_PENDING: Final = "contract_creation_pending"
    APPROVAL_STARTED_AT: Final = "approval_started_at"
    APPROVAL_REVISION: Final = "approval_revision"
    LEAD_WRITE_PENDING: Final = "lead_write_pending"


class UserRole:
    ADMIN: Final = "admin"
    MANAGER: Final = "manager"
    TENANT: Final = "tenant"
    ALL: Final = (ADMIN, MANAGER, TENANT)
    STAFF: Final = (ADMIN, MANAGER)


class RoomStatus:
    AVAILABLE: Final = "available"
    OCCUPIED: Final = "occupied"
    MAINTENANCE: Final = "maintenance"
    OVERDUE: Final = "overdue"
    ALL: Final = (AVAILABLE, OCCUPIED, MAINTENANCE, OVERDUE)


class RoomType:
    STUDIO: Final = "studio"
    ONE_BEDROOM: Final = "1pn"
    TWO_BEDROOM: Final = "2pn"
    ALL: Final = (STUDIO, ONE_BEDROOM, TWO_BEDROOM)


class ContractStatus:
    ACTIVE: Final = "active"
    EXPIRING: Final = "expiring"
    TERMINATED: Final = "terminated"
    OVERDUE: Final = "overdue"
    ALL: Final = (ACTIVE, EXPIRING, TERMINATED, OVERDUE)
    # Stored statuses under which the lease still runs.
    LIVE: Final = (ACTIVE, EXPIRING, OVERDUE)
    LIVE_ROOM_INDEX: Final = "live_contract_room"


class IntakeStatus:
    INVITED: Final = "invited"
    SUBMITTED: Final = "submitted"
    NEEDS_REVISION: Final = "needs_revision"
    APPROVING: Final = "approving"
    APPROVED: Final = "approved"
    CANCELLED: Final = "cancelled"
    ALL: Final = (INVITED, SUBMITTED, NEEDS_REVISION, APPROVING, APPROVED, CANCELLED)
    OPEN: Final = (INVITED, NEEDS_REVISION)
    CANCELLABLE: Final = (INVITED, SUBMITTED, NEEDS_REVISION)


class PaymentCycle:
    MONTHLY: Final = "monthly"
    QUARTERLY: Final = "quarterly"
    ALL: Final = (MONTHLY, QUARTERLY)


class InvoiceStatus:
    DRAFT: Final = "draft"
    SENT: Final = "sent"
    UNPAID: Final = "unpaid"
    PARTIALLY_PAID: Final = "partially_paid"
    PAID: Final = "paid"
    ALL: Final = (DRAFT, SENT, UNPAID, PARTIALLY_PAID, PAID)
    # Statuses whose payment state a resend must not overwrite.
    PAYMENT_LOCKED: Final = (PARTIALLY_PAID, PAID, UNPAID)
    # What the tenant portal may show. A draft is not issued yet: staff can still
    # recalculate it by re-saving the period's meters, so showing it would quote the
    # tenant an amount that is allowed to change underneath them.
    TENANT_VISIBLE: Final = (SENT, UNPAID, PARTIALLY_PAID, PAID)
    # Issued but not settled. A partially paid invoice belongs here: the balance
    # left on it is still owed, which is exactly what a resend must not reset.
    OUTSTANDING: Final = (SENT, UNPAID, PARTIALLY_PAID)


class LeadStatus:
    NEW: Final = "new"
    CONTACTED: Final = "contacted"
    CLOSED: Final = "closed"
    ALL: Final = (NEW, CONTACTED, CLOSED)


class NoticeStatus:
    """Whether staff have read a move-out notice. Editing it makes it new again."""

    NEW: Final = "new"
    SEEN: Final = "seen"
    ALL: Final = (NEW, SEEN)


class ServiceCategory:
    METERED: Final = "metered"
    FIXED: Final = "fixed"
    ALL: Final = (METERED, FIXED)


class ServiceCode:
    """Reserved codes the invoice formula reads directly."""

    ELECTRICITY: Final = "electricity"
    WATER: Final = "water"
    EV_CHARGING: Final = "ev_charging"
    # Shared washing machine: billed only to contracts with `uses_laundry`.
    LAUNDRY: Final = "laundry"
    # Read by the printed contract's "Wifi/Internet" line.
    INTERNET: Final = "internet"
    # Read by the printed contract's "Phí dịch vụ chung" line (cleaning, rubbish).
    SANITATION: Final = "sanitation"


class ServiceUnit:
    PER_KWH: Final = "kwh"
    PER_CUBIC_METER: Final = "m3"
    PER_ROOM: Final = "room"
    PER_PERSON: Final = "person"
    PER_MONTH: Final = "month"
    # Per electric vehicle per month; the quantity is the contract's EV count.
    PER_EV: Final = "ev"
    ALL: Final = (PER_KWH, PER_CUBIC_METER, PER_ROOM, PER_PERSON, PER_MONTH, PER_EV)


class MeterFilter:
    """Tabs on the meter-reading screen."""

    ALL: Final = "all"
    MISSING_ELECTRIC: Final = "missing_electric"
    MISSING_WATER: Final = "missing_water"
    COMPLETE: Final = "complete"
    OPTIONS: Final = (ALL, MISSING_ELECTRIC, MISSING_WATER, COMPLETE)


class Pagination:
    DEFAULT_PAGE: Final = 1
    DEFAULT_SIZE: Final = 20
    MIN_SIZE: Final = 1
    MAX_SIZE: Final = 100
    # The meter grid and room grid load a whole property at once.
    GRID_SIZE: Final = 200


class Limits:
    NAME_MIN: Final = 1
    NAME_MAX: Final = 120
    TEXT_MAX: Final = 2000
    PHONE_MAX: Final = 20
    ID_CARD_MAX: Final = 20
    PASSWORD_MIN: Final = 6
    PASSWORD_MAX: Final = 128
    BCRYPT_PASSWORD_MAX_BYTES: Final = 72
    USERNAME_MIN: Final = 3
    USERNAME_MAX: Final = 50
    ROOM_NUMBER_MAX: Final = 20
    IMAGE_URL_MAX: Final = 500
    MAX_IMAGES: Final = 20
    MAX_AMENITIES: Final = 30
    MONEY_MAX: Final = 1_000_000_000
    METER_MAX: Final = 10_000_000
    AREA_MAX: Final = 1000
    FLOOR_MIN: Final = 0
    FLOOR_MAX: Final = 100
    PLATE_MIN: Final = 4
    PLATE_MAX: Final = 15
    EV_MAX: Final = 20
    # Notice shorter than this is flagged to staff, never refused.
    SHORT_NOTICE_DAYS: Final = 30
    # Viewing hours shown on the homepage; both ends are inclusive. Compared as
    # zero-padded "HH:MM" strings, which order the same way as the times do.
    VISIT_TIME_MIN: Final = "08:00"
    VISIT_TIME_MAX: Final = "20:00"


class Business:
    INVOICE_CLAIM_SECONDS: Final = 300
    """Domain rules with a numeric threshold."""

    EXPIRING_WINDOW_DAYS: Final = 30
    PAYMENT_DUE_DAYS: Final = 10
    REVENUE_MONTHS: Final = 12
    QUARTER_MONTHS: Final = 3
    MONTHS_IN_YEAR: Final = 12
    # VND has no minor unit — every money value is rounded to a whole dong.
    MONEY_ROUNDING: Final = 0
    VERIFICATION_TOKEN_BYTES: Final = 32
    INTAKE_TOKEN_BYTES: Final = 32
    INTAKE_TOKEN_DAYS: Final = 7
    INTAKE_INITIAL_REVISION: Final = 0
    PERIOD_FORMAT: Final = "%Y-%m"
    # A calendar day as the API exchanges it (`YYYY-MM-DD`).
    DATE_FORMAT: Final = "%Y-%m-%d"
    VISIT_DATE_FORMAT: Final = DATE_FORMAT
    VISIT_TIME_FORMAT: Final = "%H:%M"
    # The building every pre-existing record is adopted into on first start.
    DEFAULT_BUILDING_NAME: Final = "Tòa 1"
    LEGACY_BUILDING_ADDRESS: Final = "Số nhà 1 ngách 75/8 Phú Đô, Từ Liêm, Hà Nội"


class Brevo:
    """The mail provider's HTTP API.

    Mail leaves over HTTPS rather than SMTP because the hosting plan blocks
    outbound 25/465/587 at the network layer — a TLS setting cannot get around
    that, but port 443 is never blocked.
    """

    API_URL: Final = "https://api.brevo.com/v3/smtp/email"
    TIMEOUT_SECONDS: Final = 15.0
    # Payload keys the API defines; structural, like the Mongo field names.
    FIELD_SENDER: Final = "sender"
    FIELD_EMAIL: Final = "email"
    FIELD_TO: Final = "to"
    FIELD_SUBJECT: Final = "subject"
    FIELD_HTML: Final = "htmlContent"


class Email:
    """Assets the outbound mail points at.

    The QR is a static file under `app/templates/`, served by this API at
    `Route.PUBLIC_PAYMENT_QR`. Mail clients strip base64 images embedded in HTML,
    so the email can only reference it by public URL: `PUBLIC_BASE_URL` plus this
    path. It goes through the API, not the frontend's `public/` folder, so the
    image is live the moment the backend is, whatever state the frontend deploy
    is in; the frontend's `/api` proxy carries it from the same origin.
    """

    PAYMENT_QR_FILE: Final = "payment-qr.png"
    PAYMENT_QR_VERSION: Final = "20261229"
    # Width of the QR column beside the bank details, in pixels.
    PAYMENT_QR_WIDTH: Final = 170
    # Mail clients and their image proxies cache; the QR changes at most yearly.
    PAYMENT_QR_MAX_AGE: Final = 86400


class Header:
    CACHE_CONTROL: Final = "Cache-Control"
    REQUEST_ID: Final = "X-Request-ID"
    AUTHORIZATION: Final = "Authorization"
    API_KEY: Final = "api-key"
    CRON_SECRET: Final = "X-Cron-Secret"
    CONTRACT_INTAKE_TOKEN: Final = "X-Contract-Intake-Token"
    NO_STORE: Final = "no-store"
    CONTENT_DISPOSITION: Final = "Content-Disposition"
    ATTACHMENT_TEMPLATE: Final = 'attachment; filename="{name}"'


class AuthScheme:
    BEARER: Final = "Bearer"
    JWT_ALGORITHM: Final = "HS256"
    SUBJECT_CLAIM: Final = "sub"
    ROLE_CLAIM: Final = "role"
    EXPIRY_CLAIM: Final = "exp"
    VERSION_CLAIM: Final = Field.AUTH_VERSION
    INITIAL_VERSION: Final = 0


class AppMeta:
    VERSION: Final = "0.1.0"
    DOCS_URL: Final = "/docs"
    OPENAPI_URL: Final = "/openapi.json"


class MediaType:
    PDF: Final = "application/pdf"
    HTML: Final = "text/html"
    DOCX: Final = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    PNG: Final = "image/png"


class BuildingTemplateId(StrEnum):
    ROOM_RENTAL = "room-rental-v1"
    AN_CU_HOME = "an-cu-home-v1"


class VietQr:
    # NAPAS participating bank BINs supported for account transfers.
    BANK_BINS: Final = frozenset((
        "970405", "970406", "970407", "970408", "970409", "970410", "970412",
        "970414", "970415", "970416", "970418", "970419", "970421", "970422",
        "970423", "970424", "970425", "970426", "970427", "970428", "970429",
        "970430", "970431", "970432", "970433", "970434", "970436", "970437",
        "970438", "970439", "970440", "970441", "970442", "970443", "970444",
        "970446", "970448", "970449", "970452", "970454", "970456", "970457",
        "970458", "970460", "970462", "970466", "970467",
    ))
    ACCOUNT_PATTERN: Final = r"^[0-9]{1,19}$"
    ID_PATTERN: Final = r"^[0-9]{9,12}$"
    PHONE_PATTERN: Final = r"^\+?[0-9][0-9 .()-]{5,23}$"
    TOKEN_PATTERN: Final = r"^[A-Za-z0-9_-]{32}$"
    LEGACY_BANK_BIN: Final = "970406"
    GUID: Final = "A000000727"
    ACCOUNT_TRANSFER: Final = "QRIBFTTA"
    COUNTRY: Final = "VN"
    CURRENCY: Final = "704"
    QR_SIZE: Final = 300
    TOKEN_BYTES: Final = 24


class ContractDocument:
    """The printed rental contract, filled from the owner's Word template."""

    # Versioned template assets under `app/`. Keep these files stable for signed leases.
    TEMPLATE_DIR: Final = "templates"
    TEMPLATE_FILE: Final = "contract_room_rental_v1.docx"
    LEGACY_TEMPLATE_FILE: Final = "contract_template.docx"
    AN_CU_HOME_FILE: Final = "contract_an_cu_home_v1.docx"
    # The template has four "Họ tên" lines for people living with the tenant.
    RESIDENT_LINES: Final = 4
    # Contract length in months is the day span over an average month, at least 1.
    DAYS_PER_MONTH: Final = 30.44
    MIN_MONTHS: Final = 1


class DocxField:
    """Labels in the contract template that a filled blank follows.

    These are data matched against the owner's file, not copy: if the template
    rewords a label, change it here. A space before a colon is optional, so
    "Số xe máy:" also matches "Số xe máy :".
    """

    SIGNED_ON: Final = "Hôm nay, ngày"
    PARTY_A_SECTION: Final = "1. BÊN CHO THUÊ (BÊN A)"
    PREMISES_ADDRESS: Final = "căn phòng tại địa chỉ"
    HANDOVER_ADDRESS: Final = "Địa điểm:"
    RULES_ADDRESS: Final = "phòng cho thuê tại địa chỉ"
    PARTY_A_NAME: Final = "Đại diện:"
    PARTY_A_ADDRESS: Final = "Địa chỉ trụ sở chính:"
    PARTY_A_ID: Final = "CCCD số:"
    PARTY_A_CONTACT: Final = "Số điện thoại/Zalo:"
    PARTY_A_ACCOUNT: Final = "Số tài khoản ngân hàng:"
    AN_CU_HOME_EV_FEE: Final = "● Phí xe điện thông thường:"
    AN_CU_HOME_LAST_FEE: Final = "● Phí xe điện dịch vụ:"
    # Bên B's block: its lines are filled only between these two paragraphs, so
    # the same labels typed into Bên A stay blank.
    TENANT_SECTION_START: Final = "2. BÊN THUÊ (BÊN B)"
    TENANT_SECTION_END: Final = "Hai Bên thống nhất giao kết"
    TENANT_NAME: Final = "Họ và tên:"
    # One line holds three blanks: number, issue date, issue place.
    TENANT_ID_CARD: Final = "CMND/CCCD số:"
    TENANT_BIRTH_DATE: Final = "Ngày sinh:"
    TENANT_OCCUPATION: Final = "Nghề nghiệp:"
    TENANT_ADDRESS: Final = "Địa chỉ thường trú:"
    # Bên B's line; Bên A's is "Số điện thoại/Zalo:", and matching is case-sensitive.
    TENANT_PHONE: Final = "Điện thoại/Zalo:"
    MOTORBIKES: Final = "Số xe máy:"
    PLATES: Final = "Biển số xe:"
    OCCUPANTS: Final = "Số người ở:"
    RESIDENT: Final = "Họ tên:"
    # "số phòng ……, tầng ……": room number, then floor.
    ROOM_AND_FLOOR: Final = "số phòng"
    AREA: Final = "diện tích sử dụng"
    TERM: Final = "3.1. Thời hạn thuê:"
    RENT: Final = "4.1. Giá thuê:"
    RENT_IN_WORDS: Final = "Bằng chữ:"
    DEPOSIT: Final = "4.2. Tiền đặt cọc:"
    ELECTRICITY: Final = "● Điện:"
    WATER: Final = "● Nước:"
    INTERNET: Final = "● Wifi/Internet:"
    # The unit the template prints after the wifi price; reworded for a per-room price.
    INTERNET_PERSON_UNIT: Final = "Người"
    EV_FEE: Final = "● Phí xe điện:"
    COMMON_FEE: Final = "● Phí dịch vụ chung:"
    # The unit the template prints after the common fee; reworded for a per-room price.
    COMMON_FEE_PERSON_UNIT: Final = "người"


class FillMode:
    """How a blank in the contract template is shaped (see `common/docx_fill.py`)."""

    # A run of dots: `……`, `.....`, a lone `…`.
    DOTS: Final = "dots"
    # A run of spaces (or nothing) right after the label, as on the "Họ tên" lines.
    BLANK: Final = "blank"


class QueryParam:
    STATUS: Final = "status"
    PERIOD: Final = "period"
    SEARCH: Final = "search"
    FILTER: Final = "filter"
    MONTHS: Final = "months"
    TOKEN: Final = "token"
    ROOM_ID: Final = "room_id"
    BUILDING_ID: Final = "building_id"
