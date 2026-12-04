import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { STRINGS } from '../../constants'
import { renderWithStore } from '../../test/utils'
import type { Lead } from '../../types/models'
import { LeadManager } from './LeadManager'

afterEach(() => vi.unstubAllGlobals())

function lead(id: string, visit_date: string | null, visit_time: string | null): Lead {
  return {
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
    renderWithStore(<LeadManager />)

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
    renderWithStore(<LeadManager />)

    await waitFor(() => expect(screen.getByText('Khach 1')).toBeInTheDocument())
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
    const labels = within(screen.getAllByRole('row')[1])
      .getAllByRole('cell')
      .map((c) => c.getAttribute('data-label'))
      .filter(Boolean)
    expect(labels).toEqual(headers.filter((h) => h !== STRINGS.common.actions))
  })
})
