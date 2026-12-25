import { afterEach, describe, expect, it, vi } from 'vitest'

import { ROOM_STATUS, ROOM_TYPE, SLICE, STATUS } from '../../constants'
import { makeStore } from '../../test/utils'
import type { LeadInput, PublicRoom } from '../../types/models'
import { fetchPublicRooms, fetchPublicServices, submitLead } from './publicSlice'

afterEach(() => vi.unstubAllGlobals())

const room: PublicRoom = {
  id: 'room-1',
  building_name: 'Toa A',
  room_number: '101',
  floor: 1,
  room_type: ROOM_TYPE.studio,
  area: 24,
  base_price: 3_500_000,
  amenities: ['Wifi'],
  images: ['/img/101.jpg'],
  description: null,
  status: ROOM_STATUS.available,
  available_from: null,
}

const lead: LeadInput = { name: 'Khach', phone: '0900000000' }

const CONFIRMATION = 'Đã nhận thông tin.'
const ERROR_MESSAGE = 'Số điện thoại không hợp lệ'
const ERROR_CODE = 'BAD_REQUEST'

describe('publicSlice', () => {
  it('stores the rooms the public listing returned', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json({ data: [room], meta: { page: 1, size: 20, total: 1 } }),
      ),
    )
    const store = makeStore()

    await store.dispatch(fetchPublicRooms())

    const state = store.getState()[SLICE.publicSite]
    expect(state.status).toBe(STATUS.succeeded)
    expect(state.rooms).toEqual([room])
    expect(state.error).toBeNull()
  })

  it('keeps a failed room listing out of the contact form', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    const store = makeStore()

    await store.dispatch(fetchPublicRooms())

    const state = store.getState()[SLICE.publicSite]
    expect(state.status).toBe(STATUS.failed)
    expect(state.error).not.toBeNull()
    expect(state.leadError).toBeNull()
  })

  it('stores the public service prices the API returned', async () => {
    const service = { name: 'Điện', unit_price: 3500, unit: 'kwh', category: 'metered' }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json({ data: [service], meta: { page: 1, size: 100, total: 1 } }),
      ),
    )
    const store = makeStore()

    await store.dispatch(fetchPublicServices())

    expect(store.getState()[SLICE.publicSite].services).toEqual([service])
  })

  it('keeps the confirmation copy returned for a submitted lead', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json({ data: { message: CONFIRMATION } }, { status: 201 }),
      ),
    )
    const store = makeStore()

    await store.dispatch(submitLead(lead))

    const state = store.getState()[SLICE.publicSite]
    expect(state.leadMessage).toBe(CONFIRMATION)
    expect(state.submitting).toBe(false)
    expect(state.leadError).toBeNull()
  })

  it('surfaces the error envelope when the lead is rejected', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json(
          { error: { code: ERROR_CODE, message: ERROR_MESSAGE } },
          { status: 400 },
        ),
      ),
    )
    const store = makeStore()

    await store.dispatch(submitLead(lead))

    const state = store.getState()[SLICE.publicSite]
    expect(state.leadError).toBe(ERROR_MESSAGE)
    expect(state.error).toBeNull()
    expect(state.leadMessage).toBeNull()
    expect(state.submitting).toBe(false)
  })
})
