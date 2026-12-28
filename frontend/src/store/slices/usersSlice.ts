import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'

import { usersApi } from '../../api/endpoints'
import { PAGINATION, SLICE, STATUS, STRINGS } from '../../constants'
import type { PageMeta, RequestStatus } from '../../types/api'
import type { ManagerCreate, User, UserUpdate } from '../../types/models'

interface UsersState {
  submitting: boolean
  entities: User[]
  status: RequestStatus
  pendingIds: string[]
  error: string | null
  creationError: string | null
  meta: PageMeta | null
  requestedPage: number
  requestId: string | null
}

const initialState: UsersState = {
  submitting: false,
  entities: [],
  status: STATUS.idle,
  pendingIds: [],
  error: null,
  creationError: null,
  meta: null,
  requestedPage: PAGINATION.defaultPage,
  requestId: null,
}

export const createManager = createAsyncThunk(
  `${SLICE.users}/createManager`,
  async (payload: ManagerCreate) => (await usersApi.createManager(payload)).data,
)

export const fetchUsers = createAsyncThunk(
  `${SLICE.users}/fetch`,
  async (page?: number) => usersApi.list(page),
)

export const updateUser = createAsyncThunk(
  `${SLICE.users}/update`,
  async ({ id, payload }: { id: string; payload: UserUpdate }) =>
    (await usersApi.update(id, payload)).data,
)

export const deleteUser = createAsyncThunk(`${SLICE.users}/delete`, async (id: string) => {
  await usersApi.remove(id)
  return id
})

const usersSlice = createSlice({
  name: SLICE.users,
  initialState,
  reducers: {
    clearError: (state) => {
      state.error = null
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(createManager.pending, (state) => {
        state.submitting = true
        state.creationError = null
      })
      .addCase(createManager.fulfilled, (state) => {
        state.submitting = false
      })
      .addCase(createManager.rejected, (state, action) => {
        state.submitting = false
        state.creationError = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(fetchUsers.pending, (state, action) => {
        state.status = STATUS.loading
        state.requestId = action.meta.requestId
        state.requestedPage = action.meta.arg ?? PAGINATION.defaultPage
        state.entities = []
        state.error = null
      })
      .addCase(fetchUsers.fulfilled, (state, action) => {
        if (state.requestId !== action.meta.requestId) return
        state.status = STATUS.succeeded
        state.entities = action.payload.data
        state.meta = action.payload.meta
      })
      .addCase(fetchUsers.rejected, (state, action) => {
        if (state.requestId !== action.meta.requestId) return
        state.status = STATUS.failed
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(updateUser.pending, (state, action) => {
        state.error = null
        state.pendingIds.push(action.meta.arg.id)
      })
      .addCase(updateUser.fulfilled, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg.id)
        state.entities = state.entities.map((user) =>
          user.id === action.payload.id ? action.payload : user,
        )
      })
      .addCase(updateUser.rejected, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg.id)
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(deleteUser.pending, (state, action) => {
        state.pendingIds.push(action.meta.arg)
      })
      .addCase(deleteUser.fulfilled, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.payload)
        state.entities = state.entities.filter((user) => user.id !== action.payload)
      })
      .addCase(deleteUser.rejected, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg)
        state.error = action.error.message ?? STRINGS.errors.generic
      })
  },
})

export const { clearError } = usersSlice.actions
export default usersSlice.reducer
