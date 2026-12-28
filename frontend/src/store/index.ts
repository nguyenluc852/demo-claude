import type { Middleware, UnknownAction } from '@reduxjs/toolkit'
import { combineReducers, configureStore, isPending, isFulfilled, isRejected } from '@reduxjs/toolkit'

import { SLICE } from '../constants'
import authReducer, { fetchMe, login, logout } from './slices/authSlice'
import buildingsReducer from './slices/buildingsSlice'
import contractsReducer from './slices/contractsSlice'
import dashboardReducer from './slices/dashboardSlice'
import householdReducer from './slices/householdSlice'
import healthReducer from './slices/healthSlice'
import invoicesReducer from './slices/invoicesSlice'
import leadsReducer from './slices/leadsSlice'
import moveOutReducer from './slices/moveOutSlice'
import moveOutNoticesReducer from './slices/moveOutNoticesSlice'
import metersReducer from './slices/metersSlice'
import publicReducer from './slices/publicSlice'
import roomsReducer from './slices/roomsSlice'
import servicesReducer from './slices/servicesSlice'
import tenantReducer from './slices/tenantSlice'
import usersReducer from './slices/usersSlice'

const reduce = combineReducers({
  [SLICE.health]: healthReducer,
  [SLICE.auth]: authReducer,
  [SLICE.rooms]: roomsReducer,
  [SLICE.contracts]: contractsReducer,
  [SLICE.meters]: metersReducer,
  [SLICE.invoices]: invoicesReducer,
  [SLICE.services]: servicesReducer,
  [SLICE.users]: usersReducer,
  [SLICE.leads]: leadsReducer,
  [SLICE.moveOut]: moveOutReducer,
  [SLICE.moveOutNotices]: moveOutNoticesReducer,
  [SLICE.dashboard]: dashboardReducer,
  [SLICE.publicSite]: publicReducer,
  [SLICE.tenant]: tenantReducer,
  [SLICE.household]: householdReducer,
  [SLICE.buildings]: buildingsReducer,
})

export type RootState = ReturnType<typeof reduce>

function resetScope(state: RootState, action: unknown) {
  if (logout.match(action) || login.fulfilled.match(action) || fetchMe.rejected.match(action)) {
    return true
  }
  if (!fetchMe.fulfilled.match(action)) return false
  const previous = state.auth.user
  const next = action.payload
  return (
    !previous || previous.id !== next.id || previous.role !== next.role ||
    JSON.stringify(previous.building_access) !== JSON.stringify(next.building_access)
  )
}

function reducer(state: RootState | undefined, action: UnknownAction): RootState {
  if (state && resetScope(state, action)) {
    // Preserve the current token for /me. All private lists and drafts start fresh.
    return reduce({ auth: state.auth }, action)
  }
  return reduce(state, action)
}

// A late response must never repopulate a cache cleared on a session change.
const isolateRequests: Middleware<object, RootState> = ({ getState }) => {
  const pending = new Set<string>()
  const stale = new Set<string>()
  return (next) => (action) => {
    if (isPending(action)) pending.add(action.meta.requestId)
    if (isFulfilled(action) || isRejected(action)) {
      pending.delete(action.meta.requestId)
      if (stale.delete(action.meta.requestId)) return action
    }
    if (resetScope(getState(), action)) {
      for (const id of pending) stale.add(id)
      pending.clear()
    }
    return next(action)
  }
}

export function createAppStore() {
  return configureStore({
    reducer,
    middleware: (defaults) => defaults().concat(isolateRequests),
  })
}

export const store = createAppStore()
export type AppDispatch = typeof store.dispatch
