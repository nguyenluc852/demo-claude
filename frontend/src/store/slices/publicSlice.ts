import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'

import { publicApi } from '../../api/endpoints'
import { SLICE, STATUS, STRINGS } from '../../constants'
import type { RequestStatus } from '../../types/api'
import type { LeadInput, PublicRoom, PublicService } from '../../types/models'

interface PublicState {
  rooms: PublicRoom[]
  services: PublicService[]
  /** Separate from `status`: the price table loads independently of the rooms. */
  servicesStatus: RequestStatus
  status: RequestStatus
  submitting: boolean
  /** Confirmation copy returned by the API after a contact form submission. */
  leadMessage: string | null
  /** Why the contact form's last submission failed; only that submission sets it. */
  leadError: string | null
  /** Why the rooms failed to load. Kept apart from `leadError` so a listing failure never shows up inside the form. */
  error: string | null
}

const initialState: PublicState = {
  rooms: [],
  services: [],
  servicesStatus: STATUS.idle,
  status: STATUS.idle,
  submitting: false,
  leadMessage: null,
  leadError: null,
  error: null,
}

export const fetchPublicRooms = createAsyncThunk(
  `${SLICE.publicSite}/rooms`,
  async () => (await publicApi.rooms()).data,
)

export const fetchPublicServices = createAsyncThunk(
  `${SLICE.publicSite}/services`,
  async () => (await publicApi.services()).data,
)

export const submitLead =createAsyncThunk(
  `${SLICE.publicSite}/lead`,
  async (payload: LeadInput) => (await publicApi.submitLead(payload)).data.message,
)

const publicSlice = createSlice({
  name: SLICE.publicSite,
  initialState,
  reducers: {
    clearLeadMessage: (state) => {
      state.leadMessage = null
      state.leadError = null
    },
    clearError: (state) => {
      state.error = null
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchPublicRooms.pending, (state) => {
        state.status = STATUS.loading
        state.error = null
      })
      .addCase(fetchPublicRooms.fulfilled, (state, action) => {
        state.status = STATUS.succeeded
        state.rooms = action.payload
      })
      .addCase(fetchPublicRooms.rejected, (state, action) => {
        state.status = STATUS.failed
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(fetchPublicServices.pending, (state) => {
        state.servicesStatus = STATUS.loading
      })
      .addCase(fetchPublicServices.fulfilled, (state, action) => {
        state.servicesStatus = STATUS.succeeded
        state.services = action.payload
      })
      .addCase(fetchPublicServices.rejected, (state) => {
        // Prices are a bonus on the homepage; a failure shows the empty state
        // rather than the page-wide error banner the rooms use.
        state.servicesStatus = STATUS.failed
      })
      .addCase(submitLead.pending,(state) => {
        state.submitting = true
        state.leadError = null
        state.leadMessage = null
      })
      .addCase(submitLead.fulfilled, (state, action) => {
        state.submitting = false
        state.leadMessage = action.payload
      })
      .addCase(submitLead.rejected, (state, action) => {
        state.submitting = false
        state.leadError = action.error.message ?? STRINGS.errors.generic
      })
  },
})

export const { clearLeadMessage, clearError } = publicSlice.actions
export default publicSlice.reducer
