import { API_ROUTES, HTTP_HEADER, QUERY_PARAM } from '../constants'
import type { DataResponse, PageResponse } from '../types/api'
import type {
  ApiMessage,
  Building,
  BuildingInput,
  BuildingSettings,
  ChangePasswordInput,
  Contract,
  ContractIntake,
  ContractIntakeApproval,
  ContractIntakeLink,
  ContractIntakeStatus,
  ContractIntakeSubmissionRequest,
  PublicContractIntake,
  ContractInput,
  HouseholdScope,
  Resident,
  ResidentInput,
  Vehicle,
  VehicleInput,
  ContractUpdate,
  MoveOutInput,
  MoveOutNotice,
  FinalInvoiceInput,
  DashboardSummary,
  Health,
  Invoice,
  Lead,
  LeadInput,
  LoginRequest,
  MeterRow,
  MeterSave,
  PublicRoom,
  PublicService,
  ManagerCreate,
  RevenueSeries,
  Room,
  RoomGridItem,
  RoomInput,
  ServiceInput,
  ServicePrice,
  ServiceUpdate,
  TenantOverview,
  TenantService,
  TokenPayload,
  User,
  UserUpdate,
} from '../types/models'
import { apiClient } from './client'

/** Drops empty filters so the backend never receives `?status=`. */
function withQuery(path: string, params: Record<string, string | number | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') {
      query.set(key, String(value))
    }
  }
  const serialized = query.toString()
  return serialized ? `${path}?${serialized}` : path
}

export const healthApi = {
  get: () => apiClient.get<DataResponse<Health>>(API_ROUTES.health),
}

export const authApi = {
  login: (payload: LoginRequest) =>
    apiClient.post<DataResponse<TokenPayload>>(API_ROUTES.authLogin, payload),
  changePassword: (payload: ChangePasswordInput) =>
    apiClient.post<DataResponse<ApiMessage>>(API_ROUTES.authChangePassword, payload),
  me: () => apiClient.get<DataResponse<User>>(API_ROUTES.authMe),
  verify: (token: string) =>
    apiClient.post<DataResponse<ApiMessage>>(
      withQuery(API_ROUTES.authVerify, { [QUERY_PARAM.token]: token }),
    ),
  resendVerification: (email: string) =>
    apiClient.post<DataResponse<ApiMessage>>(API_ROUTES.authResendVerification, { email }),
}

export const usersApi = {
  createManager: (payload: ManagerCreate) =>
    apiClient.post<DataResponse<User>>(API_ROUTES.users, payload),
  list: (page?: number, signal?: AbortSignal) => apiClient.get<PageResponse<User>>(
    withQuery(API_ROUTES.users, { [QUERY_PARAM.page]: page }),
    { signal },
  ),
  update: (id: string, payload: UserUpdate) =>
    apiClient.patch<DataResponse<User>>(API_ROUTES.userDetail(id), payload),
  remove: (id: string) => apiClient.delete<void>(API_ROUTES.userDetail(id)),
}

export const buildingsApi = {
  list: () => apiClient.get<PageResponse<Building>>(API_ROUTES.buildings),
  create: (payload: BuildingInput) =>
    apiClient.post<DataResponse<Building>>(API_ROUTES.buildings, payload),
  update: (id: string, payload: Partial<BuildingInput>) =>
    apiClient.put<DataResponse<Building>>(API_ROUTES.buildingDetail(id), payload),
  getSettings: (id: string, signal: AbortSignal) =>
    apiClient.get<DataResponse<BuildingSettings>>(API_ROUTES.buildingSettings(id), { signal }),
  saveSettings: (id: string, payload: BuildingSettings) =>
    apiClient.put<DataResponse<BuildingSettings>>(API_ROUTES.buildingSettings(id), payload),
  remove: (id: string) => apiClient.delete<void>(API_ROUTES.buildingDetail(id)),
}

export const roomsApi = {
  list: (search?: string, status?: string, buildingId?: string, page?: number) =>
    apiClient.get<PageResponse<Room>>(
      withQuery(API_ROUTES.rooms, {
        [QUERY_PARAM.search]: search,
        [QUERY_PARAM.status]: status,
        [QUERY_PARAM.buildingId]: buildingId,
        [QUERY_PARAM.page]: page,
      }),
    ),
  grid: (buildingId?: string) =>
    apiClient.get<PageResponse<RoomGridItem>>(
      withQuery(API_ROUTES.roomsGrid, { [QUERY_PARAM.buildingId]: buildingId }),
    ),
  create: (payload: RoomInput) =>
    apiClient.post<DataResponse<Room>>(API_ROUTES.rooms, payload),
  update: (id: string, payload: Partial<RoomInput>) =>
    apiClient.patch<DataResponse<Room>>(API_ROUTES.roomDetail(id), payload),
  remove: (id: string) => apiClient.delete<void>(API_ROUTES.roomDetail(id)),
}

export const contractsApi = {
  list: (status?: string, buildingId?: string) =>
    apiClient.get<PageResponse<Contract>>(
      withQuery(API_ROUTES.contracts, {
        [QUERY_PARAM.status]: status,
        [QUERY_PARAM.buildingId]: buildingId,
      }),
    ),
  create: (payload: ContractInput) =>
    apiClient.post<DataResponse<Contract>>(API_ROUTES.contracts, payload),
  update: (id: string, payload: ContractUpdate) =>
    apiClient.patch<DataResponse<Contract>>(API_ROUTES.contractDetail(id), payload),
  remove: (id: string) => apiClient.delete<void>(API_ROUTES.contractDetail(id)),
  finalInvoice: (id: string, payload: FinalInvoiceInput) =>
    apiClient.post<DataResponse<Invoice>>(API_ROUTES.contractFinalInvoice(id), payload),
  /** The signed-contract `.docx`, filled from the template; bytes, not an envelope. */
  document: (id: string) => apiClient.blob(API_ROUTES.contractDocument(id)),
}

export const contractIntakesApi = {
  list: (status: ContractIntakeStatus | '', page: number, size: number, signal?: AbortSignal) =>
    apiClient.get<PageResponse<ContractIntake>>(withQuery(API_ROUTES.contractIntakes, {
      [QUERY_PARAM.status]: status,
      [QUERY_PARAM.page]: page,
      [QUERY_PARAM.size]: size,
    }), { signal }),
  detail: (id: string) =>
    apiClient.get<DataResponse<ContractIntake>>(API_ROUTES.contractIntakeDetail(id)),
  invite: (payload: { room_id: string; email: string }) =>
    apiClient.post<DataResponse<ContractIntakeLink>>(API_ROUTES.contractIntakes, payload),
  requestRevision: (id: string, payload: { revision: number; reason: string }) =>
    apiClient.post<DataResponse<ContractIntakeLink>>(API_ROUTES.contractIntakeRevision(id), payload),
  reissue: (id: string, revision: number) =>
    apiClient.post<DataResponse<ContractIntakeLink>>(API_ROUTES.contractIntakeReissue(id), { revision }),
  cancel: (id: string, revision: number) =>
    apiClient.post<DataResponse<ContractIntake>>(API_ROUTES.contractIntakeCancel(id), { revision }),
  approve: (id: string, payload: ContractIntakeApproval) =>
    apiClient.post<DataResponse<Contract>>(API_ROUTES.contractIntakeApprove(id), payload),
}

function publicIntakeOptions(token: string, signal?: AbortSignal) {
  return {
    headers: { [HTTP_HEADER.contractIntakeToken]: token },
    credentials: 'omit',
    cache: 'no-store',
    signal,
  } as const
}

export const publicContractIntakeApi = {
  get: (token: string, signal?: AbortSignal) =>
    apiClient.get<DataResponse<PublicContractIntake>>(
      API_ROUTES.publicContractIntake, publicIntakeOptions(token, signal),
    ),
  submit: (token: string, payload: ContractIntakeSubmissionRequest) =>
    apiClient.post<DataResponse<ApiMessage>>(
      API_ROUTES.publicContractIntake, payload, publicIntakeOptions(token),
    ),
}

export const householdApi = {
  listResidents: (scope: HouseholdScope) =>
    apiClient.get<PageResponse<Resident>>(
      scope.kind === 'staff'
        ? API_ROUTES.contractResidents(scope.contractId)
        : API_ROUTES.tenantResidents,
    ),
  addResident: (scope: HouseholdScope, payload: ResidentInput) =>
    apiClient.post<DataResponse<Resident>>(
      scope.kind === 'staff'
        ? API_ROUTES.contractResidents(scope.contractId)
        : API_ROUTES.tenantResidents,
      payload,
    ),
  updateResident: (scope: HouseholdScope, id: string, payload: Partial<ResidentInput>) =>
    apiClient.patch<DataResponse<Resident>>(
      scope.kind === 'staff'
        ? API_ROUTES.contractResidentDetail(scope.contractId, id)
        : API_ROUTES.tenantResidentDetail(id),
      payload,
    ),
  removeResident: (scope: HouseholdScope, id: string) =>
    apiClient.delete<void>(
      scope.kind === 'staff'
        ? API_ROUTES.contractResidentDetail(scope.contractId, id)
        : API_ROUTES.tenantResidentDetail(id),
    ),
  listVehicles: (scope: HouseholdScope) =>
    apiClient.get<PageResponse<Vehicle>>(
      scope.kind === 'staff'
        ? API_ROUTES.contractVehicles(scope.contractId)
        : API_ROUTES.tenantVehicles,
    ),
  addVehicle: (scope: HouseholdScope, payload: VehicleInput) =>
    apiClient.post<DataResponse<Vehicle>>(
      scope.kind === 'staff'
        ? API_ROUTES.contractVehicles(scope.contractId)
        : API_ROUTES.tenantVehicles,
      payload,
    ),
  updateVehicle: (scope: HouseholdScope, id: string, payload: Partial<VehicleInput>) =>
    apiClient.patch<DataResponse<Vehicle>>(
      scope.kind === 'staff'
        ? API_ROUTES.contractVehicleDetail(scope.contractId, id)
        : API_ROUTES.tenantVehicleDetail(id),
      payload,
    ),
  removeVehicle: (scope: HouseholdScope, id: string) =>
    apiClient.delete<void>(
      scope.kind === 'staff'
        ? API_ROUTES.contractVehicleDetail(scope.contractId, id)
        : API_ROUTES.tenantVehicleDetail(id),
    ),
}

export const metersApi = {
  grid: (period?: string, filter?: string, search?: string, buildingId?: string) =>
    apiClient.get<PageResponse<MeterRow>>(
      withQuery(API_ROUTES.meters, {
        [QUERY_PARAM.period]: period,
        [QUERY_PARAM.filter]: filter,
        [QUERY_PARAM.search]: search,
        [QUERY_PARAM.buildingId]: buildingId,
      }),
    ),
  save: (roomId: string, payload: MeterSave) =>
    apiClient.put<DataResponse<MeterRow>>(API_ROUTES.meterDetail(roomId), payload),
}

export const invoicesApi = {
  list: (status?: string, period?: string, buildingId?: string) =>
    apiClient.get<PageResponse<Invoice>>(
      withQuery(API_ROUTES.invoices, {
        [QUERY_PARAM.status]: status,
        [QUERY_PARAM.period]: period,
        [QUERY_PARAM.buildingId]: buildingId,
      }),
    ),
  send: (id: string) =>
    apiClient.post<DataResponse<Invoice>>(API_ROUTES.invoiceSend(id)),
  recordPayment: (id: string, paidAmount: number) =>
    apiClient.patch<DataResponse<Invoice>>(API_ROUTES.invoicePayment(id), {
      paid_amount: paidAmount,
    }),
  pdf: (id: string) => apiClient.blob(API_ROUTES.invoicePdf(id)),
}

export const servicesApi = {
  list: (buildingId?: string) =>
    apiClient.get<PageResponse<ServicePrice>>(
      withQuery(API_ROUTES.services, { [QUERY_PARAM.buildingId]: buildingId }),
    ),
  create: (payload: ServiceInput) =>
    apiClient.post<DataResponse<ServicePrice>>(API_ROUTES.services, payload),
  update: (id: string, payload: ServiceUpdate) =>
    apiClient.patch<DataResponse<ServicePrice>>(API_ROUTES.serviceDetail(id), payload),
  remove: (id: string) => apiClient.delete<void>(API_ROUTES.serviceDetail(id)),
}

export const moveOutApi = {
  get: () => apiClient.get<DataResponse<MoveOutNotice | null>>(API_ROUTES.tenantMoveOut),
  submit: (payload: MoveOutInput) =>
    apiClient.put<DataResponse<MoveOutNotice>>(API_ROUTES.tenantMoveOut, payload),
  withdraw: () => apiClient.delete<void>(API_ROUTES.tenantMoveOut),
  list: (buildingId?: string) =>
    apiClient.get<PageResponse<MoveOutNotice>>(
      withQuery(API_ROUTES.moveOutNotices, { [QUERY_PARAM.buildingId]: buildingId }),
    ),
  setStatus: (id: string, status: string) =>
    apiClient.patch<DataResponse<MoveOutNotice>>(API_ROUTES.moveOutNoticeDetail(id), { status }),
}

export const leadsApi = {
  list: (buildingId?: string) =>
    apiClient.get<PageResponse<Lead>>(
      withQuery(API_ROUTES.leads, { [QUERY_PARAM.buildingId]: buildingId }),
    ),
  update: (id: string, status: string) =>
    apiClient.patch<DataResponse<Lead>>(API_ROUTES.leadDetail(id), { status }),
  remove: (id: string) => apiClient.delete<void>(API_ROUTES.leadDetail(id)),
}

export const dashboardApi = {
  summary: (buildingId?: string) =>
    apiClient.get<DataResponse<DashboardSummary>>(
      withQuery(API_ROUTES.dashboardSummary, { [QUERY_PARAM.buildingId]: buildingId }),
    ),
  revenue: (months: number, buildingId?: string) =>
    apiClient.get<DataResponse<RevenueSeries>>(
      withQuery(API_ROUTES.dashboardRevenue, {
        [QUERY_PARAM.months]: months,
        [QUERY_PARAM.buildingId]: buildingId,
      }),
    ),
}

export const publicApi = {
  rooms: () => apiClient.get<PageResponse<PublicRoom>>(API_ROUTES.publicRooms),
  services: () => apiClient.get<PageResponse<PublicService>>(API_ROUTES.publicServices),
  submitLead: (payload: LeadInput) =>
    apiClient.post<DataResponse<ApiMessage>>(API_ROUTES.publicLeads, payload),
}

export const tenantApi = {
  overview: () => apiClient.get<DataResponse<TenantOverview>>(API_ROUTES.tenantMe),
  invoices: () => apiClient.get<PageResponse<Invoice>>(API_ROUTES.tenantInvoices),
  services: () => apiClient.get<PageResponse<TenantService>>(API_ROUTES.tenantServices),
}
