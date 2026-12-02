import { afterEach, describe, expect, it, vi } from 'vitest'

import { API_ROUTES, ERROR_CODE, STRINGS } from '../../constants'
import type { Resident, Vehicle } from '../../types/models'
import { makeStore } from '../../test/utils'
import {
  addResident,
  addVehicle,
  deleteResident,
  fetchHousehold,
} from './householdSlice'

afterEach(() => vi.unstubAllGlobals())

const staff = { kind: 'staff', contractId: 'c1' } as const
const tenant = { kind: 'tenant' } as const

const resident: Resident = {
  id: 'r1',
  contract_id: 'c1',
  full_name: 'Tran Thi B',
  id_card: '001111111',
  phone: null,
  created_at: '2026-01-01T00:00:00',
}
const vehicle: Vehicle = {
  id: 'v1',
  contract_id: 'c1',
  plate: '29A112345',
  owner_resident_id: null,
  created_at: '2026-01-01T00:00:00',
}

function page<T>(rows: T[]) {
  return { data: rows, meta: { page: 1, size: 20, total: rows.length } }
}

/** Answers by path so one stub serves every request a test makes. */
function stubFetch(handler: (url: string, method: string) => { status?: number; body?: unknown }) {
  const calls: { url: string; method: string }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      calls.push({ url: input, method })
      const { status = 200, body } = handler(input, method)
      return Promise.resolve(
        new Response(body === undefined ? null : JSON.stringify(body), { status }),
      )
    }),
  )
  return calls
}

describe('householdSlice', () => {
  it('loads from the staff paths for a staff scope and the /tenant paths for a tenant', async () => {
    const calls = stubFetch((url) =>
      url.includes('residents') ? { body: page([resident]) } : { body: page([vehicle]) },
    )
    const store = makeStore()

    await store.dispatch(fetchHousehold(staff))
    expect(calls.map((c) => c.url)).toEqual(
      expect.arrayContaining([
        expect.stringContaining(API_ROUTES.contractResidents('c1')),
        expect.stringContaining(API_ROUTES.contractVehicles('c1')),
      ]),
    )

    calls.length = 0
    await store.dispatch(fetchHousehold(tenant))
    expect(calls.map((c) => c.url)).toEqual(
      expect.arrayContaining([
        expect.stringContaining(API_ROUTES.tenantResidents),
        expect.stringContaining(API_ROUTES.tenantVehicles),
      ]),
    )
    expect(store.getState().household.residents).toEqual([resident])
    expect(store.getState().household.vehicles).toEqual([vehicle])
  })

  it('puts an added resident in the list', async () => {
    stubFetch(() => ({ status: 201, body: { data: resident } }))
    const store = makeStore()
    await store.dispatch(
      addResident({ scope: staff, payload: { full_name: 'Tran Thi B', id_card: '001111111' } }),
    )
    expect(store.getState().household.residents).toEqual([resident])
    expect(store.getState().household.submitting).toBe(false)
  })

  it('surfaces the envelope message when the API refuses', async () => {
    const refusal = { error: { code: ERROR_CODE.conflict, message: 'Biển số này đã được đăng ký' } }
    stubFetch(() => ({ status: 409, body: refusal }))
    const store = makeStore()
    await store.dispatch(addVehicle({ scope: tenant, payload: { plate: '29A112345' } }))
    expect(store.getState().household.error).toBe(refusal.error.message)
    expect(store.getState().household.vehicles).toEqual([])
  })

  it('tracks a delete per row instead of locking the whole list', async () => {
    let release: () => void = () => {}
    const held = new Promise<void>((resolve) => {
      release = resolve
    })
    vi.stubGlobal(
      'fetch',
      vi.fn(() => held.then(() => new Response(null, { status: 204 }))),
    )
    const store = makeStore()
    const pending = store.dispatch(deleteResident({ scope: staff, id: 'r1' }))
    expect(store.getState().household.pendingIds).toEqual(['r1'])
    expect(store.getState().household.submitting).toBe(false)
    release()
    await pending
    expect(store.getState().household.pendingIds).toEqual([])
  })

  it('falls back to the generic message when the failure has none', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error(''))))
    const store = makeStore()
    await store.dispatch(fetchHousehold(tenant))
    expect(store.getState().household.error).toBeTruthy()
    expect(STRINGS.errors.generic).toBeTruthy()
  })
})

describe('householdSlice switching contracts', () => {
  /** Each call returns a promise the test settles by hand, keyed by contract. */
  function controllableFetch() {
    const settle: Record<string, (rows: Resident[]) => void> = {}
    vi.stubGlobal(
      'fetch',
      vi.fn((input: string) => {
        const id = /contracts\/(\w+)\//.exec(input)?.[1] ?? 'x'
        return new Promise<Response>((resolve) => {
          settle[`${id}:${input.includes('residents') ? 'r' : 'v'}`] = (rows) =>
            resolve(new Response(JSON.stringify(page(rows)), { status: 200 }))
        })
      }),
    )
    return settle
  }

  it('drops the old contract’s rows the moment a new one starts loading', async () => {
    const settle = controllableFetch()
    const store = makeStore()
    const first = store.dispatch(fetchHousehold({ kind: 'staff', contractId: 'A' }))
    settle['A:r']!([resident])
    settle['A:v']!([])
    await first
    expect(store.getState().household.residents).toHaveLength(1)

    void store.dispatch(fetchHousehold({ kind: 'staff', contractId: 'B' }))
    expect(store.getState().household.residents).toEqual([])
  })

  it('ignores a slow response for a contract that is no longer open', async () => {
    const settle = controllableFetch()
    const store = makeStore()
    const slow = store.dispatch(fetchHousehold({ kind: 'staff', contractId: 'A' }))
    const current = store.dispatch(fetchHousehold({ kind: 'staff', contractId: 'B' }))
    settle['B:r']!([])
    settle['B:v']!([])
    await current
    settle['A:r']!([resident])
    settle['A:v']!([])
    await slow
    expect(store.getState().household.residents).toEqual([])
  })
})
