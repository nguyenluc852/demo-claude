import { createAsyncThunk, createSlice, miniSerializeError } from '@reduxjs/toolkit'

import { selectedBuildingId } from './buildingsSlice'
import { ApiError } from '../../api/client'
import { leadsApi } from '../../api/endpoints'
import { ACCESS_DENIED_STATUSES, SLICE, STATUS, STRINGS } from '../../constants'
import type { RequestStatus } from '../../types/api'
import type { Lead } from '../../types/models'

interface LeadsState {
  entities: Lead[]
  status: RequestStatus
  pendingIds: string[]
  error: string | null
  requestId: string | null
  revision: number
}

const initialState: LeadsState = {
  entities: [],
  status: STATUS.idle,
  pendingIds: [],
  error: null,
  requestId: null,
  revision: 0,
}

const serializeLeadError = (error: unknown) => ({
  ...miniSerializeError(error),
  accessDenied: error instanceof ApiError && ACCESS_DENIED_STATUSES.includes(error.status),
})
const leadMutation = createAsyncThunk.withTypes<{
  serializedErrorType: ReturnType<typeof serializeLeadError>
}>()

export const fetchLeads = createAsyncThunk(
  `${SLICE.leads}/fetch`,
  async (_: void, { getState }) => (await leadsApi.list(selectedBuildingId(getState))).data,
)

export const updateLeadStatus = leadMutation(
  `${SLICE.leads}/update`,
  async ({ id, status }: { id: string; status: string }) =>
    (await leadsApi.update(id, status)).data,
  { serializeError: serializeLeadError },
)

export const deleteLead = leadMutation(
  `${SLICE.leads}/delete`,
  async (id: string) => {
    await leadsApi.remove(id)
    return id
  },
  { serializeError: serializeLeadError },
)

function invalidateLeads(state: LeadsState) {
  state.entities = []
  state.requestId = null
  state.revision++
}

const leadsSlice = createSlice({
  name: SLICE.leads,
  initialState,
  reducers: {
    clearError: (state) => {
      state.error = null
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchLeads.pending, (state, action) => {
        state.requestId = action.meta.requestId
        state.status = STATUS.loading
        state.entities = []
        state.error = null
      })
      .addCase(fetchLeads.fulfilled, (state, action) => {
        if (state.requestId !== action.meta.requestId) return
        state.status = STATUS.succeeded
        state.entities = action.payload
      })
      .addCase(fetchLeads.rejected, (state, action) => {
        if (state.requestId !== action.meta.requestId) return
        state.status = STATUS.failed
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(updateLeadStatus.pending, (state, action) => {
        state.pendingIds.push(action.meta.arg.id)
      })
      .addCase(updateLeadStatus.fulfilled, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg.id)
        state.entities = state.entities.map((lead) =>
          lead.id === action.payload.id ? action.payload : lead,
        )
      })
      .addCase(updateLeadStatus.rejected, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg.id)
        state.error = action.error.message ?? STRINGS.errors.generic
        if (action.error.accessDenied) invalidateLeads(state)
      })
      .addCase(deleteLead.pending, (state, action) => {
        state.pendingIds.push(action.meta.arg)
      })
      .addCase(deleteLead.fulfilled, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.payload)
        state.entities = state.entities.filter((lead) => lead.id !== action.payload)
      })
      .addCase(deleteLead.rejected, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg)
        state.error = action.error.message ?? STRINGS.errors.generic
        if (action.error.accessDenied) invalidateLeads(state)
      })
  },
})

export const { clearError } = leadsSlice.actions
export default leadsSlice.reducer
