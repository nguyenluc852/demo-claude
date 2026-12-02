import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'

import { householdApi } from '../../api/endpoints'
import { SLICE, STRINGS } from '../../constants'
import type {
  HouseholdScope,
  Resident,
  ResidentInput,
  Vehicle,
  VehicleInput,
} from '../../types/models'

interface HouseholdState {
  residents: Resident[]
  vehicles: Vehicle[]
  /** True while an add or edit is in flight: the form locks as one block. */
  submitting: boolean
  /** One id per row being deleted, so one delete never locks the other rows. */
  pendingIds: string[]
  error: string | null
  /** The load that owns the lists right now; any other response is stale. */
  loadId: string | null
}

const initialState: HouseholdState = {
  residents: [],
  vehicles: [],
  submitting: false,
  pendingIds: [],
  error: null,
  loadId: null,
}

type Scoped<T> = { scope: HouseholdScope } & T

export const fetchHousehold = createAsyncThunk(
  `${SLICE.household}/fetch`,
  async (scope: HouseholdScope) => {
    const [residents, vehicles] = await Promise.all([
      householdApi.listResidents(scope),
      householdApi.listVehicles(scope),
    ])
    return { residents: residents.data, vehicles: vehicles.data }
  },
)

export const addResident = createAsyncThunk(
  `${SLICE.household}/addResident`,
  async ({ scope, payload }: Scoped<{ payload: ResidentInput }>) =>
    (await householdApi.addResident(scope, payload)).data,
)

export const updateResident = createAsyncThunk(
  `${SLICE.household}/updateResident`,
  async ({ scope, id, payload }: Scoped<{ id: string; payload: Partial<ResidentInput> }>) =>
    (await householdApi.updateResident(scope, id, payload)).data,
)

export const deleteResident = createAsyncThunk(
  `${SLICE.household}/deleteResident`,
  async ({ scope, id }: Scoped<{ id: string }>) => {
    await householdApi.removeResident(scope, id)
    return id
  },
)

export const addVehicle = createAsyncThunk(
  `${SLICE.household}/addVehicle`,
  async ({ scope, payload }: Scoped<{ payload: VehicleInput }>) =>
    (await householdApi.addVehicle(scope, payload)).data,
)

export const updateVehicle = createAsyncThunk(
  `${SLICE.household}/updateVehicle`,
  async ({ scope, id, payload }: Scoped<{ id: string; payload: Partial<VehicleInput> }>) =>
    (await householdApi.updateVehicle(scope, id, payload)).data,
)

export const deleteVehicle = createAsyncThunk(
  `${SLICE.household}/deleteVehicle`,
  async ({ scope, id }: Scoped<{ id: string }>) => {
    await householdApi.removeVehicle(scope, id)
    return id
  },
)

const householdSlice = createSlice({
  name: SLICE.household,
  initialState,
  reducers: {
    clearError: (state) => {
      state.error = null
    },
  },
  extraReducers: (builder) => {
    builder
      // Opening another contract must not show the last one's people under its
      // title, and a slow answer for the old contract must not land on the new.
      .addCase(fetchHousehold.pending, (state, action) => {
        state.error = null
        state.residents = []
        state.vehicles = []
        state.loadId = action.meta.requestId
      })
      .addCase(fetchHousehold.fulfilled, (state, action) => {
        if (state.loadId !== action.meta.requestId) {
          return
        }
        state.residents = action.payload.residents
        state.vehicles = action.payload.vehicles
      })
      .addCase(fetchHousehold.rejected, (state, action) => {
        if (state.loadId !== action.meta.requestId) {
          return
        }
        state.error = action.error.message || STRINGS.errors.generic
      })
      .addCase(addResident.fulfilled, (state, action) => {
        state.submitting = false
        state.residents.push(action.payload)
      })
      .addCase(updateResident.fulfilled, (state, action) => {
        state.submitting = false
        state.residents = state.residents.map((row) =>
          row.id === action.payload.id ? action.payload : row,
        )
      })
      .addCase(addVehicle.fulfilled, (state, action) => {
        state.submitting = false
        state.vehicles.push(action.payload)
      })
      .addCase(updateVehicle.fulfilled, (state, action) => {
        state.submitting = false
        state.vehicles = state.vehicles.map((row) =>
          row.id === action.payload.id ? action.payload : row,
        )
      })
      // Deleting a resident can be refused (they own a vehicle) and the list must
      // stay as it was, so removal happens only on fulfilled.
      .addCase(deleteResident.pending, (state, action) => {
        state.pendingIds.push(action.meta.arg.id)
        state.error = null
      })
      .addCase(deleteResident.fulfilled, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.payload)
        state.residents = state.residents.filter((row) => row.id !== action.payload)
      })
      .addCase(deleteResident.rejected, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg.id)
        state.error = action.error.message || STRINGS.errors.generic
      })
      .addCase(deleteVehicle.pending, (state, action) => {
        state.pendingIds.push(action.meta.arg.id)
        state.error = null
      })
      .addCase(deleteVehicle.fulfilled, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.payload)
        state.vehicles = state.vehicles.filter((row) => row.id !== action.payload)
      })
      .addCase(deleteVehicle.rejected, (state, action) => {
        state.pendingIds = state.pendingIds.filter((id) => id !== action.meta.arg.id)
        state.error = action.error.message || STRINGS.errors.generic
      })

    for (const thunk of [addResident, updateResident, addVehicle, updateVehicle]) {
      builder
        .addCase(thunk.pending, (state) => {
          state.submitting = true
          state.error = null
        })
        .addCase(thunk.rejected, (state, action) => {
          state.submitting = false
          state.error = action.error.message || STRINGS.errors.generic
        })
    }
  },
})

export const { clearError } = householdSlice.actions
export default householdSlice.reducer
