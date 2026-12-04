import { screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { INVOICE_STATUS, STRINGS } from '../../constants'
import { renderWithStore } from '../../test/utils'
import type { Invoice } from '../../types/models'
import { InvoiceManager } from './InvoiceManager'

afterEach(() => vi.unstubAllGlobals())

const regular: Invoice = {
  id: 'invoice-1',
  building_id: 'building-1',
  room_id: 'room-1',
  room_number: '301',
  contract_id: 'contract-1',
  tenant_name: 'Nguyen Van A',
  tenant_email: 'a@example.com',
  period: '2026-05',
  room_charge: 3_000_000,
  lines: [],
  total: 3_000_000,
  paid_amount: 0,
  status: INVOICE_STATUS.draft,
  due_date: '2026-06-05T00:00:00',
  sent_at: null,
  days_stayed: null,
  days_in_period: null,
  created_at: '2026-05-31T00:00:00',
}

const final: Invoice = {
  ...regular,
  id: 'invoice-2',
  room_number: '302',
  period: '2026-06',
  days_stayed: 15,
  days_in_period: 30,
}

describe('InvoiceManager prorated invoices', () => {
  it('shows the days lived on a final invoice and nothing on a regular one', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() =>
        Promise.resolve(
          Response.json({ data: [regular, final], meta: { page: 1, size: 2, total: 2 } }),
        ),
      ),
    )
    renderWithStore(<InvoiceManager />)

    expect(await screen.findByText(STRINGS.invoice.daysStayedOf(15, 30))).toBeInTheDocument()
    expect(screen.getAllByText(/\d+\/\d+ /)).toHaveLength(1)
  })
})
