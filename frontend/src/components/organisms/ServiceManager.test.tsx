import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  API_ROUTES,
  BUILDING_ACCESS,
  USER_ROLE,
  HTTP_METHOD,
  SERVICE_CATEGORY,
  SERVICE_UNIT,
  STRINGS,
} from '../../constants'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { admin, renderWithStore, staffStore } from '../../test/utils'
import type { ServicePrice } from '../../types/models'
import { ServiceManager } from './ServiceManager'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const active: ServicePrice = {
  id: 'service-1',
  building_id: 'building-1',
  code: 'internet',
  name: 'Internet',
  unit_price: 100_000,
  unit: SERVICE_UNIT.perRoom,
  category: SERVICE_CATEGORY.fixed,
  active: true,
  created_at: '2026-01-01T00:00:00',
}

const paused: ServicePrice = {
  ...active,
  id: 'service-2',
  code: 'parking',
  name: 'Parking',
  active: false,
}

function stubApi(services: ServicePrice[]) {
  const deletes: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      if (init?.method === HTTP_METHOD.delete) {
        deletes.push(input)
        return Promise.resolve(new Response(null, { status: 204 }))
      }
      if (input.includes(API_ROUTES.services)) {
        return Promise.resolve(
          Response.json({
            data: services,
            meta: { page: 1, size: services.length, total: services.length },
          }),
        )
      }
      return Promise.resolve(Response.json({ data: [], meta: { page: 1, size: 1, total: 0 } }))
    }),
  )
  return deletes
}

async function deleteButton(service: ServicePrice) {
  const cell = await screen.findByText(service.code)
  return within(cell.closest('tr') as HTMLElement).getByRole('button', {
    name: STRINGS.common.delete,
  })
}

describe('ServiceManager delete', () => {
  it('locks the delete button of a price in use and says why', async () => {
    const deletes = stubApi([active, paused])
    renderWithStore(<ServiceManager />, staffStore())

    const button = await deleteButton(active)
    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('title', STRINGS.service.deleteBlockedHint)

    await userEvent.click(button)
    expect(deletes).toHaveLength(0)
  })

  it('deletes a paused price once confirmed', async () => {
    const deletes = stubApi([active, paused])
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    renderWithStore(<ServiceManager />, staffStore())

    const button = await deleteButton(paused)
    expect(button).toBeEnabled()
    expect(button).not.toHaveAttribute('title')

    await userEvent.click(button)
    await waitFor(() => expect(deletes).toHaveLength(1))
    expect(deletes[0]).toContain(API_ROUTES.serviceDetail(paused.id))
  })
})

it('offers only editable destinations when adding prices in a two-building view', async () => {
  stubApi([active])
  const store = staffStore({
    ...admin,
    role: USER_ROLE.manager,
    building_access: [
      { building_id: active.building_id, access: BUILDING_ACCESS.view },
      { building_id: 'b2', access: BUILDING_ACCESS.edit },
    ],
  })
  store.dispatch(fetchBuildings.fulfilled([
    { id: active.building_id, name: 'A', address: null, created_at: active.created_at },
    { id: 'b2', name: 'B', address: null, created_at: active.created_at },
  ], ''))
  renderWithStore(<ServiceManager />, store)
  await screen.findByText(active.code)
  expect(screen.queryByRole('button', { name: STRINGS.common.edit })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: STRINGS.service.addAction }))
  expect(screen.queryByRole('option', { name: 'A' })).toBeNull()
  expect(screen.getByLabelText(STRINGS.buildings.columnLabel)).toHaveValue('b2')
})
