import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { USER_ROLE, BUILDING_ACCESS, QUERY_PARAM, STATUS, STORAGE_KEY } from '../../constants'
import { admin, staffStore, makeStore, stubMemoryStorage } from '../../test/utils'
import type { Building } from '../../types/models'
import reducer, {
  fetchBuildings,
  loadSelectedId,
  selectBuilding,
  selectedBuildingId,
} from './buildingsSlice'
import { fetchMe, logout } from './authSlice'
import { fetchUsers } from './usersSlice'
import { fetchRooms } from './roomsSlice'

const BUILDINGS: Building[] = [
  { id: 'b1', name: 'Toa A', address: null, created_at: '2026-01-01T00:00:00' },
  { id: 'b2', name: 'Toa B', address: 'Dia chi', created_at: '2026-01-01T00:00:00' },
]

function initial() {
  return reducer(undefined, { type: '@@init' })
}

beforeEach(() => {
  stubMemoryStorage()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('buildingsSlice', () => {
  it('stores the list returned by the API', () => {
    const state = reducer(initial(), {
      type: fetchBuildings.fulfilled.type,
      payload: BUILDINGS,
    })

    expect(state.status).toBe(STATUS.succeeded)
    expect(state.entities).toEqual(BUILDINGS)
  })

  it('selects a building, and null means all of them', () => {
    const store = makeStore()

    store.dispatch(selectBuilding('b1'))
    expect(store.getState().buildings.selectedId).toBe('b1')

    store.dispatch(selectBuilding(null))
    expect(store.getState().buildings.selectedId).toBeNull()
  })

  it('remembers the choice in the browser and reads it back', () => {
    const store = makeStore()

    store.dispatch(selectBuilding('b2'))

    expect(localStorage.getItem(STORAGE_KEY.building)).toBe('b2')
    expect(loadSelectedId()).toBe('b2')
  })

  it('falls back to all buildings when the remembered one no longer exists', () => {
    const store = makeStore()
    store.dispatch(selectBuilding('gone'))

    store.dispatch({ type: fetchBuildings.fulfilled.type, payload: BUILDINGS })

    expect(store.getState().buildings.selectedId).toBeNull()
    expect(localStorage.getItem(STORAGE_KEY.building)).toBeNull()
  })

  it('still starts with all buildings when storage throws', () => {
    vi.stubGlobal('localStorage', {
      getItem: () => {
        throw new Error('blocked')
      },
    })

    expect(loadSelectedId()).toBeNull()
  })

  it('still selects when storage cannot be written', () => {
    vi.stubGlobal('localStorage', {
      setItem: () => {
        throw new Error('quota')
      },
      removeItem: () => {
        throw new Error('quota')
      },
    })
    const store = makeStore()

    expect(() => store.dispatch(selectBuilding('b1'))).not.toThrow()
    expect(store.getState().buildings.selectedId).toBe('b1')
  })

  it('reads the selection through the helper other slices use', () => {
    const store = makeStore()
    expect(selectedBuildingId(store.getState)).toBeUndefined()

    store.dispatch(selectBuilding('b1'))
    expect(selectedBuildingId(store.getState)).toBe('b1')
  })
})

describe('data thunks scope themselves to the selected building', () => {
  function stubFetch() {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => ({ data: [], meta: { page: 1, size: 20, total: 0 } }),
    }))
    vi.stubGlobal('fetch', fetchMock)
    return fetchMock
  }

  function lastUrl(fetchMock: ReturnType<typeof stubFetch>): string {
    const calls = fetchMock.mock.calls as unknown as [string][]
    return calls[calls.length - 1][0]
  }

  it('sends building_id when a building is selected', async () => {
    const fetchMock = stubFetch()
    const store = makeStore()
    store.dispatch(selectBuilding('b1'))

    await store.dispatch(fetchRooms(undefined))

    expect(lastUrl(fetchMock)).toContain(`${QUERY_PARAM.buildingId}=b1`)
  })

  it('sends no building_id for all buildings', async () => {
    const fetchMock = stubFetch()
    const store = makeStore()

    await store.dispatch(fetchRooms(undefined))

    expect(lastUrl(fetchMock)).not.toContain(QUERY_PARAM.buildingId)
  })
})

describe('session boundaries', () => {
  const all = [...BUILDINGS, { ...BUILDINGS[0], id: 'b3' }, { ...BUILDINGS[0], id: 'b4' }]
  const manager = {
    ...admin,
    role: USER_ROLE.manager,
    building_access: all.map(({ id }) => ({ building_id: id, access: BUILDING_ACCESS.view })),
  }

  it('keeps a valid choice only for its owner and drops revoked grants', () => {
    const store = staffStore(manager)
    store.dispatch(fetchBuildings.fulfilled(all, ''))
    store.dispatch(selectBuilding('b1'))
    store.dispatch(fetchMe.fulfilled(manager, '', undefined))
    store.dispatch(fetchBuildings.fulfilled(all, ''))
    expect(store.getState().buildings.selectedId).toBe('b1')

    const other = { ...manager, id: 'other' }
    store.dispatch(fetchMe.fulfilled(other, '', undefined))
    store.dispatch(fetchBuildings.fulfilled(all, ''))
    expect(store.getState().buildings.selectedId).toBeNull()

    store.dispatch(selectBuilding('b1'))
    store.dispatch(fetchMe.fulfilled({
      ...other, building_access: other.building_access.slice(1),
    }, '', undefined))
    store.dispatch(fetchBuildings.fulfilled(all, ''))
    expect(store.getState().buildings.selectedId).toBeNull()
    expect(store.getState().buildings.entities).toEqual(all.slice(1))
  })

  it('drops cached private records and ignores late responses from a former session', () => {
    const store = staffStore()
    const users = { data: [admin], meta: { page: 1, size: 20, total: 1 } }
    store.dispatch(fetchUsers.pending('initial', undefined))
    store.dispatch(fetchUsers.fulfilled(users, 'initial', undefined))
    expect(store.getState().users.entities).toEqual([admin])
    store.dispatch(fetchUsers.pending('late', undefined))
    store.dispatch(logout())
    store.dispatch(fetchMe.fulfilled(manager, '', undefined))
    store.dispatch(fetchUsers.fulfilled(users, 'late', undefined))
    expect(store.getState().users.entities).toEqual([])
    expect(store.getState().users.status).toBe(STATUS.idle)
  })
})
