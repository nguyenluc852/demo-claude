import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { BUILDING_ACCESS, QUERY_PARAM, STRINGS, USER_ROLE } from '../../constants'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { admin, renderWithStore, staffStore } from '../../test/utils'
import type { Lead } from '../../types/models'
import { LeadManager } from './LeadManager'

afterEach(() => vi.unstubAllGlobals())

function lead(id: string, visit_date: string | null, visit_time: string | null): Lead {
  return {
    building_id: null,
    id,
    name: `Khach ${id}`,
    phone: '0900000000',
    email: null,
    message: null,
    room_id: null,
    room_number: null,
    visit_date,
    visit_time,
    status: 'new',
    created_at: '2026-01-01T00:00:00',
  }
}

function stubLeads(rows: Lead[]) {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValue(
        Response.json({ data: rows, meta: { page: 1, size: 20, total: rows.length } }),
      ),
  )
}

describe('LeadManager', () => {
  it('shows the requested visit slot, and a dash for old leads without one', async () => {
    stubLeads([lead('1', '2026-12-20', '09:30'), lead('2', null, null)])
    renderWithStore(<LeadManager />, staffStore())

    await waitFor(() => expect(screen.getByText('Khach 1')).toBeInTheDocument())
    const rows = screen.getAllByRole('row').slice(1)
    const cell = (row: HTMLElement) =>
      row.querySelector(`td[data-label="${STRINGS.lead.visitLabel}"]`) as HTMLElement
    expect(cell(rows[0])).toHaveTextContent('2026-12-20')
    expect(cell(rows[0])).toHaveTextContent('09:30')
    expect(cell(rows[1])).toHaveTextContent(STRINGS.common.unknown)
  })

  it('labels every data cell with its column header', async () => {
    stubLeads([lead('1', '2026-12-20', null)])
    renderWithStore(<LeadManager />, staffStore())

    await waitFor(() => expect(screen.getByText('Khach 1')).toBeInTheDocument())
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
    const labels = within(screen.getAllByRole('row')[1])
      .getAllByRole('cell')
      .map((c) => c.getAttribute('data-label'))
      .filter(Boolean)
    expect(labels).toEqual(headers.filter((h) => h !== STRINGS.common.actions))
  })
})

it('requests the selected building and leaves view-only leads locked', async () => {
  const row = { ...lead('1', null, null), building_id: 'b1' }
  const urls: string[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    urls.push(url)
    return Response.json({ data: [row] })
  }))
  const store = staffStore({
    ...admin, role: USER_ROLE.manager,
    building_access: [{ building_id: row.building_id, access: BUILDING_ACCESS.view }],
  })
  store.dispatch(fetchBuildings.fulfilled([
    { id: row.building_id, name: 'A', address: null, created_at: row.created_at },
  ], ''))
  renderWithStore(<LeadManager />, store)
  await screen.findByText(row.name)
  expect(urls[0]).toContain(`${QUERY_PARAM.buildingId}=${row.building_id}`)
  expect(screen.getByRole('combobox')).toBeDisabled()
  expect(screen.getByRole('button', { name: STRINGS.common.delete })).toBeDisabled()
})
