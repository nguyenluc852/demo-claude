import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'

import { tenantApi } from '../../api/endpoints'
import { SLICE, STATUS, STRINGS } from '../../constants'
import type { RequestStatus } from '../../types/api'
import type { Invoice, TenantOverview, TenantService } from '../../types/models'

interface TenantState {
  overview: TenantOverview | null
  invoices: Invoice[]
  services: TenantService[]
  status: RequestStatus
  error: string | null
}

const initialState: TenantState = {
  overview: null,
  invoices: [],
  services: [],
  status: STATUS.idle,
  error: null,
}

export const fetchTenantOverview = createAsyncThunk(
  `${SLICE.tenant}/overview`,
  async () => (await tenantApi.overview()).data,
)

export const fetchTenantInvoices = createAsyncThunk(
  `${SLICE.tenant}/invoices`,
  async () => (await tenantApi.invoices()).data,
)

export const fetchTenantServices = createAsyncThunk(
  `${SLICE.tenant}/services`,
  async () => (await tenantApi.services()).data,
)

const tenantSlice = createSlice({
  name: SLICE.tenant,
  initialState,
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(fetchTenantOverview.pending, (state) => {
        state.status = STATUS.loading
        state.error = null
      })
      .addCase(fetchTenantOverview.fulfilled, (state, action) => {
        state.status = STATUS.succeeded
        state.overview = action.payload
      })
      .addCase(fetchTenantOverview.rejected, (state, action) => {
        state.status = STATUS.failed
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(fetchTenantInvoices.fulfilled, (state, action) => {
        state.invoices = action.payload
      })
      .addCase(fetchTenantServices.fulfilled, (state, action) => {
        state.services = action.payload
      })
      .addCase(fetchTenantServices.rejected, (state, action) => {
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(fetchTenantInvoices.rejected, (state, action) => {
        state.error = action.error.message ?? STRINGS.errors.generic
      })
  },
})

export default tenantSlice.reducer
