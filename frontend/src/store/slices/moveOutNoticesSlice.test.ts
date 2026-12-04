import { afterEach, describe, expect, it, vi } from 'vitest'

import { NOTICE_STATUS, QUERY_PARAM } from '../../constants'
import { makeStore, stubMemoryStorage } from '../../test/utils'
import { selectBuilding } from './buildingsSlice'
import { fetchMoveOutNotices } from './moveOutNoticesSlice'
import { submitMoveOut } from './moveOutSlice'

afterEach(() => vi.unstubAllGlobals())

function stubList() {
  const urls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string) => {
      urls.push(input)
      return Promise.resolve(Response.json({ data: [], meta: { page: 1, size: 0, total: 0 } }))
    }),
  )
  return urls
}

describe('moveOutNoticesSlice', () => {
  it('sends building_id when a building is selected and omits it for all buildings', async () => {
    stubMemoryStorage()
    const urls = stubList()
    const store = makeStore()

    await store.dispatch(fetchMoveOutNotices())
    expect(urls.at(-1)).not.toContain(QUERY_PARAM.buildingId)

    store.dispatch(selectBuilding('b1'))
    await store.dispatch(fetchMoveOutNotices())
    expect(urls.at(-1)).toContain(`${QUERY_PARAM.buildingId}=b1`)

    store.dispatch(selectBuilding(null))
    await store.dispatch(fetchMoveOutNotices())
    expect(urls.at(-1)).not.toContain(QUERY_PARAM.buildingId)
  })
})

describe('moveOutSlice', () => {
  it('keeps the notice the API echoes back once it is submitted', async () => {
    const notice = {
      id: 'notice-1',
      contract_id: 'c1',
      room_number: '301',
      building_id: 'b1',
      tenant_name: 'A',
      tenant_phone: '0900000000',
      move_out_date: '2099-01-15T00:00:00',
      reason: null,
      status: NOTICE_STATUS.new,
      short_notice: false,
      created_at: '2026-12-01T00:00:00',
      updated_at: '2026-12-01T00:00:00',
    }
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(Response.json({ data: notice }))))
    const store = makeStore()

    await store.dispatch(submitMoveOut({ move_out_date: '2099-01-15', reason: null }))

    expect(store.getState().moveOut.notice).toEqual(notice)
    expect(store.getState().moveOut.submitting).toBe(false)
  })
})
