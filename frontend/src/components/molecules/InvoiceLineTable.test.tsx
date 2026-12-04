import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { INVOICE_STATUS, STRINGS } from '../../constants'
import type { Invoice } from '../../types/models'
import { InvoiceLineTable } from './InvoiceLineTable'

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

describe('InvoiceLineTable proration note', () => {
  it('states the days stayed on a final invoice', () => {
    render(<InvoiceLineTable invoice={{ ...regular, days_stayed: 15, days_in_period: 30 }} />)

    expect(screen.getByText(STRINGS.invoice.prorated, { exact: false })).toBeInTheDocument()
    expect(
      screen.getByText(STRINGS.invoice.daysStayedOf(15, 30), { exact: false }),
    ).toBeInTheDocument()
  })

  it('shows nothing of the kind on a regular invoice', () => {
    render(<InvoiceLineTable invoice={regular} />)

    expect(screen.queryByText(STRINGS.invoice.prorated, { exact: false })).toBeNull()
  })
})
