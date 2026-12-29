import type { BUILDING_ACCESS, CONTRACT_INTAKE_STATUS, CONTRACT_TEMPLATE } from '../constants'

/** Mirrors the Pydantic schemas in backend/app/schemas/, field for field. */

export interface Health {
  status: string
  version: string
}

export interface BuildingGrant {
  building_id: string
  access: (typeof BUILDING_ACCESS)[keyof typeof BUILDING_ACCESS]
}

export interface User {
  building_id?: string | null
  building_access: BuildingGrant[]
  id: string
  username: string
  email: string
  role: string
  email_verified: boolean
  phone: string | null
  contract_id: string | null
  created_at: string
}

export interface UserUpdate {
  building_access?: BuildingGrant[]
  role?: string
  email_verified?: boolean
}

export interface ChangePasswordInput {
  current_password: string
  new_password: string
  confirm_password: string
}

export interface LoginRequest {
  email: string
  password: string
}

export interface ManagerCreate {
  username: string
  email: string
  password: string
}

export interface TokenPayload {
  access_token: string
  token_type: string
  user: User
}

export interface ApiMessage {
  message: string
}

export interface Building {
  id: string
  name: string
  address: string | null
  created_at: string
}

export interface BuildingInput {
  name: string
  address?: string | null
}

export type ContractTemplateId = (typeof CONTRACT_TEMPLATE)[keyof typeof CONTRACT_TEMPLATE]

export interface BuildingSettings {
  manager_id: string | null
  contact_phone: string | null
  zalo_phone: string | null
  contract_template_id: ContractTemplateId
  party_a: { name: string; address: string; id_number: string | null } | null
  payment: { bank_name: string; bank_bin: string; account_number: string; account_holder: string } | null
}

export interface Room {
  id: string
  building_id: string | null
  room_number: string
  floor: number
  room_type: string
  area: number
  base_price: number
  amenities: string[]
  images: string[]
  description: string | null
  status: string
  created_at: string
}

export interface RoomOccupancy {
  tenant_name: string | null
  contract_id: string | null
  contract_end: string | null
}

export interface RoomGridItem extends Room {
  occupancy: RoomOccupancy
}

/** One active service price, as the homepage may see it: no id, code or timestamps. */
export interface PublicService {
  building_name: string
  name: string
  unit_price: number
  unit: string
  category: string
}

export interface PublicRoom {
  id: string
  contact_phone?: string | null
  zalo_phone?: string | null
  building_name: string
  room_number: string
  floor: number
  room_type: string
  area: number
  base_price: number
  amenities: string[]
  images: string[]
  description: string | null
  status: string
  /** `YYYY-MM-DD`: set on a let room whose tenant leaves soon. */
  available_from: string | null
}

export interface RoomInput {
  building_id: string
  room_number: string
  floor: number
  room_type: string
  area: number
  base_price: number
  amenities: string[]
  images: string[]
  description?: string | null
  status?: string
}

export interface Contract {
  id: string
  building_id: string | null
  room_id: string
  room_number: string | null
  tenant_name: string
  tenant_id_card: string
  tenant_phone: string
  tenant_email: string
  tenant_birth_date: string | null
  tenant_occupation: string | null
  tenant_address: string | null
  tenant_id_card_date: string | null
  tenant_id_card_place: string | null
  start_date: string
  end_date: string
  deposit: number
  payment_cycle: string
  occupants: number
  electric_vehicles: number
  uses_laundry: boolean
  note: string | null
  status: string
  email_verified: boolean
  created_at: string
}

export interface ContractInput {
  room_id: string
  tenant_name: string
  tenant_id_card: string
  tenant_phone: string
  tenant_email: string
  tenant_birth_date?: string | null
  tenant_occupation?: string | null
  tenant_address?: string | null
  tenant_id_card_date?: string | null
  tenant_id_card_place?: string | null
  start_date: string
  end_date: string
  deposit: number
  payment_cycle: string
  occupants: number
  electric_vehicles: number
  uses_laundry?: boolean
  note?: string | null
}

export type ContractIntakeSubmission = Pick<ContractInput,
  | 'tenant_name' | 'tenant_id_card' | 'tenant_phone' | 'tenant_birth_date'
  | 'tenant_occupation' | 'tenant_address' | 'tenant_id_card_date' | 'tenant_id_card_place'
>

export interface IntakePolicy {
  version: string
  title: string
  paragraphs: string[]
  consent_label: string
}

export type ContractIntakeSubmissionRequest = ContractIntakeSubmission & {
  consent_accepted: true
  policy_version: string
}

export interface IntakeConsent {
  submission_revision: number
  tenant_name: string
  email: string
  accepted_at: string
  policy: IntakePolicy
}

export type ContractIntakeStatus =
  (typeof CONTRACT_INTAKE_STATUS)[keyof typeof CONTRACT_INTAKE_STATUS]

export interface ContractIntake {
  id: string
  room_id: string
  building_id: string | null
  email: string
  status: ContractIntakeStatus
  revision: number
  expires_at: string | null
  room_number: string | null
  submission: ContractIntakeSubmission | null
  consent_history?: IntakeConsent[]
  reason: string | null
  contract_id: string | null
  created_at: string
  updated_at: string
}

export interface PublicContractIntake {
  policy: IntakePolicy
  room_number: string | null
  reason: string | null
  expires_at: string
}

export interface ContractIntakeLink {
  intake: ContractIntake
  link: string
  email_sent: boolean
}

export type ContractIntakeApproval = Pick<ContractInput,
  | 'start_date' | 'end_date' | 'deposit' | 'payment_cycle' | 'occupants' | 'electric_vehicles'
> & {
  revision: number
  uses_laundry: boolean
  note: string | null
}

/** One line of the price list that applies to the tenant's own contract. */
export interface TenantService {
  code: string
  name: string
  unit_price: number
  unit: string
  category: string
}

export interface Resident {
  id: string
  contract_id: string
  full_name: string
  id_card: string
  phone: string | null
  created_at: string
}

export interface ResidentInput {
  full_name: string
  id_card: string
  phone?: string | null
}

export interface Vehicle {
  id: string
  contract_id: string
  plate: string
  /** null means the contract holder. */
  owner_resident_id: string | null
  created_at: string
}

export interface VehicleInput {
  plate: string
  owner_resident_id?: string | null
}

/** Whose household a request is about: staff pick a contract, a tenant has one. */
export type HouseholdScope = { kind: 'staff'; contractId: string } | { kind: 'tenant' }

export type ContractUpdate = Partial<Omit<ContractInput, 'room_id'>> & { status?: string }

export interface MeterRow {
  building_id: string | null
  room_id: string
  room_number: string
  floor: number
  contract_id: string | null
  tenant_name: string | null
  period: string
  electric_old: number
  electric_new: number | null
  water_old: number
  water_new: number | null
  invoice_id: string | null
}

export interface MeterSave {
  period: string
  electric_new: number | null
  water_new: number | null
}

export interface InvoiceLine {
  code: string
  name: string
  unit: string
  unit_price: number
  quantity: number
  amount: number
  meter_old: number | null
  meter_new: number | null
}

export interface Invoice {
  id: string
  building_id: string | null
  room_id: string
  room_number: string | null
  contract_id: string
  tenant_name: string | null
  tenant_email: string | null
  period: string
  room_charge: number
  lines: InvoiceLine[]
  total: number
  paid_amount: number
  status: string
  due_date: string
  sent_at: string | null
  /** Set only on a final invoice: days lived in the month, and days the month has. */
  days_stayed: number | null
  days_in_period: number | null
  created_at: string
}

export interface FinalInvoiceInput {
  move_out_date: string
  electric_new: number
  water_new: number
}

export interface ServicePrice {
  id: string
  building_id: string | null
  code: string
  name: string
  unit_price: number
  unit: string
  category: string
  active: boolean
  created_at: string
}

export interface ServiceInput {
  building_id: string
  code: string
  name: string
  unit_price: number
  unit: string
  category: string
  active: boolean
}

export type ServiceUpdate = Partial<Omit<ServiceInput, 'code' | 'building_id'>>

export interface MoveOutNotice {
  id: string
  contract_id: string
  room_number: string | null
  building_id: string | null
  tenant_name: string
  tenant_phone: string
  move_out_date: string
  reason: string | null
  status: string
  /** Given fewer than SHORT_NOTICE_DAYS ahead; a warning only, never a refusal. */
  short_notice: boolean
  created_at: string
  updated_at: string
}

export interface MoveOutInput {
  move_out_date: string
  reason: string | null
}

export interface Lead {
  building_id: string | null
  id: string
  name: string
  phone: string
  email: string | null
  message: string | null
  room_id: string | null
  room_number: string | null
  visit_date: string | null
  visit_time: string | null
  status: string
  created_at: string
}

export interface LeadInput {
  name: string
  phone: string
  email?: string | null
  message?: string | null
  room_id?: string | null
  visit_date?: string | null
  visit_time?: string | null
}

export interface DashboardSummary {
  total_rooms: number
  available_rooms: number
  occupied_rooms: number
  maintenance_rooms: number
  overdue_rooms: number
  active_contracts: number
  expiring_contracts: number
  unpaid_invoices: number
  outstanding_amount: number
  current_month_revenue: number
}

export interface RevenuePoint {
  period: string
  room_revenue: number
  service_revenue: number
  total_revenue: number
  collected: number
}

export interface RevenueSeries {
  points: RevenuePoint[]
  total_revenue: number
  total_collected: number
}

export interface TenantBalance {
  outstanding: number
  current_due: number
  previous_due: number
  current_period: string | null
  due_date: string | null
  unpaid_count: number
}

export interface TenantOverview {
  contract: Contract
  room: Room
  balance: TenantBalance
}
