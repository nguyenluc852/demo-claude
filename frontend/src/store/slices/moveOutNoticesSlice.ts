import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'

import { moveOutApi } from '../../api/endpoints'
import { NOTICE_STATUS, SLICE, STATUS, STRINGS } from '../../constants'
import type { RequestStatus } from '../../types/api'
import type { MoveOutNotice } from '../../types/models'
import { selectedBuildingId } from './buildingsSlice'

interface MoveOutNoticesState {
  entities: MoveOutNotice[]
  status: RequestStatus
  /** One id per row in flight, so marking one notice never locks the others. */
  pendingIds: string[]
  error: string | null
}

const initialState: MoveOutNoticesState = {
  entities: [],
  status: STATUS.idle,
  pendingIds: [],
  error: null,
}

export const fetchMoveOutNotices = createAsyncThunk(
  `${SLICE.moveOutNotices}/fetch`,
  async (_: void, { getState }) =>
    (await moveOutApi.list(selectedBuildingId(getState))).data,
)

export const markNoticeSeen = createAsyncThunk(
  `${SLICE.moveOutNotices}/markSeen`,
  async (id: string) => (await moveOutApi.setStatus(id, NOTICE_STATUS.seen)).data,
)

const moveOutNoticesSlice = createSlice({
  name: SLICE.moveOutNotices,
  initialState,
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(fetchMoveOutNotices.pending, (state) => {
        state.status = STATUS.loading
        state.error = null
      })
      .addCase(fetchMoveOutNotices.fulfilled, (state, action) => {
        state.status = STATUS.succeeded
        state.entities = action.payload
      })
      .addCase(fetchMoveOutNotices.rejected, (state, action) => {
        state.status = STATUS.failed
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(markNoticeSeen.pending, (state, action) => {
        state.pendingIds.push(action.meta.arg)
        state.error = null
      })
      .addCase(markNoticeSeen.fulfilled, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg)
        state.entities = state.entities.map((notice) =>
          notice.id === action.payload.id ? action.payload : notice,
        )
      })
      .addCase(markNoticeSeen.rejected, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg)
        state.error = action.error.message ?? STRINGS.errors.generic
      })
  },
})

export default moveOutNoticesSlice.reducer
