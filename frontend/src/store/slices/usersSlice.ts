import { createAsyncThunk, createSlice, miniSerializeError } from '@reduxjs/toolkit'

import { ApiError } from '../../api/client'
import { usersApi } from '../../api/endpoints'
import { ACCESS_DENIED_STATUSES, PAGINATION, SLICE, STATUS, STRINGS } from '../../constants'
import type { PageMeta, RequestStatus } from '../../types/api'
import type { ManagerCreate, User, UserUpdate } from '../../types/models'

interface UsersState {
  submitting: boolean
  entities: User[]
  status: RequestStatus
  pendingIds: string[]
  error: string | null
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

const serializeUserMutationError = (error: unknown) => ({
  ...miniSerializeError(error),
  accessDenied: error instanceof ApiError && ACCESS_DENIED_STATUSES.includes(error.status),
})
const userMutation = createAsyncThunk.withTypes<{
  serializedErrorType: ReturnType<typeof serializeUserMutationError>
}>()

export const updateUser = userMutation(
  `${SLICE.users}/update`,
  async ({ id, payload }: { id: string; payload: UserUpdate }) =>
    (await usersApi.update(id, payload)).data,
  { serializeError: serializeUserMutationError },
)

export const deleteUser = userMutation(`${SLICE.users}/delete`, async (id: string) => {
  await usersApi.remove(id)
  return id
}, { serializeError: serializeUserMutationError })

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
      })
      .addCase(createManager.fulfilled, (state) => {
        state.submitting = false
      })
      .addCase(createManager.rejected, (state) => {
        state.submitting = false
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
