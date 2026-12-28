import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'

import { authApi, contractsApi, roomsApi } from '../../api/endpoints'
import { DOWNLOAD_FILENAME, PAGINATION, ROOM_STATUS, SLICE, STATUS, STRINGS } from '../../constants'
import type { RequestStatus } from '../../types/api'
import { saveBlob } from '../../utils/download'
import { selectedBuildingId } from './buildingsSlice'
import type {
  Contract,
  ContractInput,
  ContractUpdate,
  FinalInvoiceInput,
  Invoice,
  Room,
} from '../../types/models'

interface ContractsState {
  entities: Contract[]
  status: RequestStatus
  submitting: boolean
  /** One id per row in flight: resending for one contract must not lock the grid. */
  resendingIds: string[]
  /** Contracts whose `.docx` is being downloaded, one id per row. */
  printingIds: string[]
  notice: string | null
  error: string | null
  /** The final-invoice dialog locks as one block, so it has its own flag. */
  finalSubmitting: boolean
  finalInvoice: Invoice | null
  finalError: string | null
  availableRooms: Room[]
  roomsStatus: RequestStatus
  roomsRequestId: string | null
  roomsError: string | null
}

const initialState: ContractsState = {
  entities: [],
  status: STATUS.idle,
  submitting: false,
  resendingIds: [],
  printingIds: [],
  notice: null,
  error: null,
  finalSubmitting: false,
  finalInvoice: null,
  finalError: null,
  availableRooms: [],
  roomsStatus: STATUS.idle,
  roomsRequestId: null,
  roomsError: null,
}

export const fetchContracts = createAsyncThunk(
  `${SLICE.contracts}/fetch`,
  async (_: void, { getState }) =>
    (await contractsApi.list(undefined, selectedBuildingId(getState))).data,
)

export const fetchContractRooms = createAsyncThunk(
  `${SLICE.contracts}/rooms`,
  async (buildingId: string | null, { signal }) => {
    const rooms = new Map<string, Room>()
    let page: number = PAGINATION.defaultPage
    while (!signal.aborted) {
      const { data, meta } = await roomsApi.list(undefined, ROOM_STATUS.available, buildingId ?? undefined, page)
      for (const room of data) rooms.set(room.id, room)
      if (meta.page * meta.size >= meta.total || data.length === 0) break
      page++
    }
    return [...rooms.values()]
  },
)

export const createContract = createAsyncThunk(
  `${SLICE.contracts}/create`,
  async (payload: ContractInput) => (await contractsApi.create(payload)).data,
)

export const updateContract = createAsyncThunk(
  `${SLICE.contracts}/update`,
  async ({ id, payload }: { id: string; payload: ContractUpdate }) =>
    (await contractsApi.update(id, payload)).data,
)

export const deleteContract = createAsyncThunk(
  `${SLICE.contracts}/delete`,
  async (id: string) => {
    await contractsApi.remove(id)
    return id
  },
)

/** Sends the verification link again — the only way back when the provider
 *  refused it at signing time. */
export const resendVerification = createAsyncThunk(
  `${SLICE.contracts}/resendVerification`,
  async ({ id, email }: { id: string; email: string }) => {
    await authApi.resendVerification(email)
    return id
  },
)

/**
 * Downloads the contract `.docx` the backend fills from the landlord's template.
 * The blob is saved here and never enters the store: it is not serializable.
 */
export const printContract = createAsyncThunk<
  string,
  { id: string; roomNumber: string | null },
  { state: { [SLICE.contracts]: ContractsState } }
>(
  `${SLICE.contracts}/print`,
  async ({ id, roomNumber }) => {
    const blob = await contractsApi.document(id)
    saveBlob(blob, DOWNLOAD_FILENAME.contractDocument(roomNumber ?? id))
    return id
  },
  {
    // A second click on a row already downloading starts nothing.
    condition: ({ id }, { getState }) => !getState()[SLICE.contracts].printingIds.includes(id),
  },
)

/** Issues the move-out invoice; the backend does the day-count, we only show it. */
export const issueFinalInvoice = createAsyncThunk(
  `${SLICE.contracts}/finalInvoice`,
  async ({ contractId, payload }: { contractId: string; payload: FinalInvoiceInput }) =>
    (await contractsApi.finalInvoice(contractId, payload)).data,
)

const contractsSlice = createSlice({
  name: SLICE.contracts,
  initialState,
  reducers: {
    clearError: (state) => {
      state.error = null
    },
    clearNotice: (state) => {
      state.notice = null
    },
    resetFinalInvoice: (state) => {
      state.finalInvoice = null
      state.finalError = null
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchContracts.pending, (state) => {
        state.status = STATUS.loading
        state.error = null
      })
      .addCase(fetchContracts.fulfilled, (state, action) => {
        state.status = STATUS.succeeded
        state.entities = action.payload
      })
      .addCase(fetchContracts.rejected, (state, action) => {
        state.status = STATUS.failed
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(fetchContractRooms.pending, (state, action) => {
        state.roomsRequestId = action.meta.requestId
        state.roomsStatus = STATUS.loading
        state.availableRooms = []
        state.roomsError = null
      })
      .addCase(fetchContractRooms.fulfilled, (state, action) => {
        if (state.roomsRequestId !== action.meta.requestId) return
        state.roomsStatus = STATUS.succeeded
        state.availableRooms = action.payload
      })
      .addCase(fetchContractRooms.rejected, (state, action) => {
        if (state.roomsRequestId !== action.meta.requestId) return
        state.roomsStatus = STATUS.failed
        state.roomsError = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(createContract.fulfilled, (state, action) => {
        state.submitting = false
        state.entities.unshift(action.payload)
        state.availableRooms = state.availableRooms.filter((room) => room.id !== action.payload.room_id)
      })
      .addCase(updateContract.fulfilled, (state, action) => {
        state.submitting = false
        state.entities = state.entities.map((contract) =>
          contract.id === action.payload.id ? action.payload : contract,
        )
      })
      .addCase(deleteContract.fulfilled, (state, action) => {
        state.submitting = false
        state.entities = state.entities.filter((contract) => contract.id !== action.payload)
      })
      // Resending is tracked per row, not by `submitting`: it belongs to one
      // contract and must leave the rest of the grid usable.
      .addCase(resendVerification.pending, (state, action) => {
        state.resendingIds.push(action.meta.arg.id)
        state.error = null
        state.notice = null
      })
      .addCase(resendVerification.fulfilled, (state, action) => {
        state.resendingIds = state.resendingIds.filter((id) => id !== action.payload)
        state.notice = STRINGS.contract.verificationResent
      })
      .addCase(resendVerification.rejected, (state, action) => {
        state.resendingIds = state.resendingIds.filter((id) => id !== action.meta.arg.id)
        state.error = action.error.message ?? STRINGS.errors.generic
      })

      // Per row, like resending: one contract downloading leaves the rest usable.
      .addCase(printContract.pending, (state, action) => {
        state.printingIds.push(action.meta.arg.id)
        state.error = null
      })
      .addCase(printContract.fulfilled, (state, action) => {
        state.printingIds = state.printingIds.filter((id) => id !== action.payload)
      })
      .addCase(printContract.rejected, (state, action) => {
        state.printingIds = state.printingIds.filter((id) => id !== action.meta.arg.id)
        state.error = action.error.message ?? STRINGS.errors.generic
      })

      .addCase(issueFinalInvoice.pending, (state) => {
        state.finalSubmitting = true
        state.finalError = null
        state.finalInvoice = null
      })
      .addCase(issueFinalInvoice.fulfilled, (state, action) => {
        state.finalSubmitting = false
        state.finalInvoice = action.payload
      })
      .addCase(issueFinalInvoice.rejected, (state, action) => {
        state.finalSubmitting = false
        state.finalError = action.error.message ?? STRINGS.errors.generic
      })

    for (const thunk of [createContract, updateContract, deleteContract]) {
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

export const { clearError, clearNotice, resetFinalInvoice } = contractsSlice.actions
export default contractsSlice.reducer
