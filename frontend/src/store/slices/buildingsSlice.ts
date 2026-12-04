import { createAsyncThunk, createSlice } from '@reduxjs/toolkit'
import type { PayloadAction, ThunkAction, UnknownAction } from '@reduxjs/toolkit'

import { buildingsApi } from '../../api/endpoints'
import { SLICE, STATUS, STORAGE_KEY, STRINGS } from '../../constants'
import type { RequestStatus } from '../../types/api'
import type { Building, BuildingInput } from '../../types/models'

export interface BuildingsState {
  entities: Building[]
  /** `null` means every building: the CMS then sends no `building_id` filter. */
  selectedId: string | null
  status: RequestStatus
  /** One flag: the building form locks as a block while a write is in flight. */
  submitting: boolean
  error: string | null
}

/**
 * The remembered choice survives a reload, but storage can be absent or throw
 * (private window, blocked site data), so every access is guarded and a failure
 * just means "all buildings".
 */
export function loadSelectedId(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY.building) || null
  } catch {
    return null
  }
}

function saveSelectedId(id: string | null): void {
  try {
    if (id) {
      localStorage.setItem(STORAGE_KEY.building, id)
    } else {
      localStorage.removeItem(STORAGE_KEY.building)
    }
  } catch {
    // The choice just won't outlive this tab; nothing else depends on it.
  }
}

const initialState: BuildingsState = {
  entities: [],
  selectedId: loadSelectedId(),
  status: STATUS.idle,
  submitting: false,
  error: null,
}

/**
 * Other slices' thunks call this to scope their request. Typed against the
 * slice's own shape so those slices need not import the store (a cycle).
 */
export function selectedBuildingId(getState: () => unknown): string | undefined {
  const state = getState() as Record<typeof SLICE.buildings, BuildingsState>
  return state[SLICE.buildings].selectedId ?? undefined
}

export const fetchBuildings = createAsyncThunk(
  `${SLICE.buildings}/fetch`,
  async () => (await buildingsApi.list()).data,
)

export const createBuilding = createAsyncThunk(
  `${SLICE.buildings}/create`,
  async (payload: BuildingInput) => (await buildingsApi.create(payload)).data,
)

export const updateBuilding = createAsyncThunk(
  `${SLICE.buildings}/update`,
  async ({ id, payload }: { id: string; payload: BuildingInput }) =>
    (await buildingsApi.update(id, payload)).data,
)

export const deleteBuilding = createAsyncThunk(
  `${SLICE.buildings}/delete`,
  async (id: string) => {
    await buildingsApi.remove(id)
    return id
  },
)

const buildingsSlice = createSlice({
  name: SLICE.buildings,
  initialState,
  reducers: {
    buildingSelected: (state, action: PayloadAction<string | null>) => {
      state.selectedId = action.payload
    },
    clearError: (state) => {
      state.error = null
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchBuildings.pending, (state) => {
        state.status = STATUS.loading
        state.error = null
      })
      .addCase(fetchBuildings.fulfilled, (state, action) => {
        state.status = STATUS.succeeded
        state.entities = action.payload
        // A remembered id can outlive its building (deleted elsewhere): fall
        // back to "all" rather than filter every list by a ghost.
        if (state.selectedId && !action.payload.some((b) => b.id === state.selectedId)) {
          state.selectedId = null
          saveSelectedId(null)
        }
      })
      .addCase(fetchBuildings.rejected, (state, action) => {
        state.status = STATUS.failed
        state.error = action.error.message ?? STRINGS.errors.generic
      })
      .addCase(createBuilding.fulfilled, (state, action) => {
        state.submitting = false
        state.entities.push(action.payload)
      })
      .addCase(updateBuilding.fulfilled, (state, action) => {
        state.submitting = false
        state.entities = state.entities.map((b) =>
          b.id === action.payload.id ? action.payload : b,
        )
      })
      .addCase(deleteBuilding.fulfilled, (state, action) => {
        state.submitting = false
        state.entities = state.entities.filter((b) => b.id !== action.payload)
        if (state.selectedId === action.payload) {
          state.selectedId = null
          saveSelectedId(null)
        }
      })

    for (const thunk of [createBuilding, updateBuilding, deleteBuilding]) {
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

const { buildingSelected } = buildingsSlice.actions
export const { clearError } = buildingsSlice.actions

/** Picks a building (or `null` for all) and remembers it across reloads. */
export const selectBuilding =
  (id: string | null): ThunkAction<void, unknown, undefined, UnknownAction> =>
  (dispatch) => {
    saveSelectedId(id)
    dispatch(buildingSelected(id))
  }

export default buildingsSlice.reducer
