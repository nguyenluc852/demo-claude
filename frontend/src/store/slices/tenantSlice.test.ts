import { afterEach, describe, expect, it, vi } from 'vitest'

import { makeStore } from '../../test/utils'
import type { TenantService } from '../../types/models'
import { fetchTenantServices } from './tenantSlice'

afterEach(() => vi.unstubAllGlobals())

const SERVICES: TenantService[] = [
  { code: 'LAUNDRY', name: 'Máy giặt chung', unit_price: 20_000, unit: 'per_person', category: 'fixed' },
]

describe('tenantSlice services', () => {
  it('stores the price list the API returns', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(Response.json({ data: SERVICES, meta: { page: 1, size: 1, total: 1 } })),
      ),
    )
    const store = makeStore()

    await store.dispatch(fetchTenantServices())

    expect(store.getState().tenant.services).toEqual(SERVICES)
  })

  it('records the error when the request fails', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(Response.json({ error: { code: 'X', message: 'boom' } }, { status: 500 }))),
    )
    const store = makeStore()

    await store.dispatch(fetchTenantServices())

    expect(store.getState().tenant.error).toBeTruthy()
  })
})
