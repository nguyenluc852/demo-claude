import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { API_ROUTES, STRINGS } from '../../constants'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { makeStore, renderWithStore } from '../../test/utils'
import type { Building } from '../../types/models'
import { RoomManager } from './RoomManager'

afterEach(() => vi.unstubAllGlobals())

const BUILDINGS: Building[] = [
  { id: 'b1', name: 'Toa A', address: null, created_at: '2026-01-01T00:00:00' },
  { id: 'b2', name: 'Toa B', address: null, created_at: '2026-01-01T00:00:00' },
]

function stubApi() {
  const posts: Record<string, unknown>[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>
        posts.push(body)
        return Promise.resolve(
          Response.json({ data: { id: 'room-1', created_at: '2026-01-01T00:00:00', ...body } }),
        )
      }
      if (input.includes(API_ROUTES.rooms)) {
        return Promise.resolve(Response.json({ data: [], meta: { page: 1, size: 20, total: 0 } }))
      }
      throw new Error(`Unexpected request: ${input}`)
    }),
  )
  return posts
}

describe('RoomManager building', () => {
  it('creates the room in the building chosen in the form', async () => {
    const posts = stubApi()
    const store = makeStore()
    store.dispatch(fetchBuildings.fulfilled(BUILDINGS, ''))
    renderWithStore(<RoomManager />, store)

    await userEvent.click(screen.getByRole('button', { name: STRINGS.room.addAction }))
    await userEvent.selectOptions(screen.getByLabelText(STRINGS.buildings.columnLabel), 'b2')
    await userEvent.type(screen.getByLabelText(STRINGS.room.numberLabel), '101')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toMatchObject({ building_id: 'b2', room_number: '101' })
  })
})
