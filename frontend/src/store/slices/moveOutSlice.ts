import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'

import { moveOutApi } from '../../api/endpoints'
import { SLICE, STATUS, STRINGS } from '../../constants'
import type { RequestStatus } from '../../types/api'
import type { MoveOutInput, MoveOutNotice } from '../../types/models'

interface MoveOutState {
  /** The tenant's single notice, or null when none is in force. */
  notice: MoveOutNotice | null
  status: RequestStatus
  /** Send and withdraw lock the panel as one block. */
  submitting: boolean
  error: string | null
}

const initialState: MoveOutState = {
  notice: null,
  status: STATUS.idle,
  submitting: false,
  error: null,
}

export const fetchMoveOut = createAsyncThunk(
  `${SLICE.moveOut}/fetch`,
  async () => (await moveOutApi.get()).data,
)

export const submitMoveOut = createAsyncThunk(
  `${SLICE.moveOut}/submit`,
  async (payload: MoveOutInput) => (await moveOutApi.submit(payload)).data,
)

export const withdrawMoveOut = createAsyncThunk(`${SLICE.moveOut}/withdraw`, async () => {
  await moveOutApi.withdraw()
})

const moveOutSlice = createSlice({
  name: SLICE.moveOut,
  initialState,
  reducers: {},
  extraReducers: (builder) => {
    builder
      .addCase(fetchMoveOut.pending, (state) => {
        state.status = STATUS.loading
        state.error = null
      })
      .addCase(fetchMoveOut.fulfilled, (state, action) => {
        state.status = STATUS.succeeded
        state.notice = action.payload
      })
      .addCase(fetchMoveOut.rejected, (state, action) => {
        state.status = STATUS.failed
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(submitMoveOut.fulfilled, (state, action) => {
        state.submitting = false
        state.notice = action.payload
      })
      .addCase(withdrawMoveOut.fulfilled, (state) => {
        state.submitting = false
        state.notice = null
      })

    for (const thunk of [submitMoveOut, withdrawMoveOut]) {
      builder
        .addCase(thunk.pending, (state) => {
          state.submitting = true
          state.error = null
        })
        .addCase(thunk.rejected, (state, action) => {
          state.submitting = false
          state.error = action.error.message ?? STRINGS.errors.generic
        })
    }
  },
})

export default moveOutSlice.reducer
