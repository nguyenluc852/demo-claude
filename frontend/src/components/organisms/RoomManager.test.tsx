import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { API_ROUTES, BUILDING_ACCESS, USER_ROLE, ROOM_STATUS, ROOM_TYPE, STRINGS } from '../../constants'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { admin, staffStore, renderWithStore } from '../../test/utils'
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
    const store = staffStore()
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

it('labels duplicate room numbers and restricts both row actions and creation targets', async () => {
  const rooms = BUILDINGS.map(({ id }) => ({
    building_id: id, id, room_number: '101', images: [], amenities: [],
    room_type: ROOM_TYPE.studio, status: ROOM_STATUS.available, base_price: 100,
  }))
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({ data: rooms })))
  const store = staffStore({
    ...admin, role: USER_ROLE.manager, building_access: [
      { building_id: 'b1', access: BUILDING_ACCESS.view },
      { building_id: 'b2', access: BUILDING_ACCESS.edit },
    ],
  })
  store.dispatch(fetchBuildings.fulfilled(BUILDINGS, ''))
  renderWithStore(<RoomManager />, store)
  const viewer = (await screen.findByText(BUILDINGS[0].name)).closest('tr')!
  const editor = screen.getByText(BUILDINGS[1].name).closest('tr')!
  expect(within(viewer).queryByRole('button')).toBeNull()
  await userEvent.click(within(editor).getByRole('button', { name: STRINGS.common.edit }))
  expect(screen.getByLabelText(STRINGS.buildings.columnLabel)).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: STRINGS.common.cancel }))
  await userEvent.click(screen.getByRole('button', { name: STRINGS.room.addAction }))
  expect(screen.queryByRole('option', { name: BUILDINGS[0].name })).toBeNull()
  expect(screen.getByLabelText(STRINGS.buildings.columnLabel)).toHaveValue('b2')
})
