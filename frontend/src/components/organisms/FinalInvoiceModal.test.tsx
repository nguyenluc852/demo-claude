import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  API_ROUTES,
  CONTRACT_STATUS,
  INVOICE_STATUS,
  PAYMENT_CYCLE,
  STRINGS,
} from '../../constants'
import { renderWithStore } from '../../test/utils'
import type { Contract, Invoice } from '../../types/models'
import { formatMoney, todayInput } from '../../utils/format'
import { FinalInvoiceModal } from './FinalInvoiceModal'

afterEach(() => vi.unstubAllGlobals())

const contract: Contract = {
  id: 'contract-1',
  building_id: 'building-1',
  room_id: 'room-1',
  room_number: '301',
  tenant_name: 'Nguyen Van A',
  tenant_id_card: '079000000001',
  tenant_phone: '0900000000',
  tenant_email: 'a@example.com',
  tenant_birth_date: null,
  tenant_occupation: null,
  tenant_address: null,
  tenant_id_card_date: null,
  tenant_id_card_place: null,
  start_date: '2026-01-01T00:00:00',
  end_date: '2026-12-31T00:00:00',
  deposit: 2_000_000,
  payment_cycle: PAYMENT_CYCLE.monthly,
  occupants: 1,
  electric_vehicles: 0,
  uses_laundry: false,
  note: null,
  status: CONTRACT_STATUS.active,
  email_verified: true,
  created_at: '2026-01-01T00:00:00',
}

const invoice: Invoice = {
  id: 'invoice-1',
  building_id: 'building-1',
  room_id: 'room-1',
  room_number: '301',
  contract_id: contract.id,
  tenant_name: contract.tenant_name,
  tenant_email: contract.tenant_email,
  period: '2026-06',
  room_charge: 1_500_000,
  lines: [],
  total: 1_850_000,
  paid_amount: 0,
  status: INVOICE_STATUS.draft,
  due_date: '2026-07-05T00:00:00',
  sent_at: null,
  days_stayed: 15,
  days_in_period: 30,
  created_at: '2026-06-15T00:00:00',
}

interface Posted {
  url: string
  body: unknown
}

function stub(respond: () => Response | Promise<Response>) {
  const posts: Posted[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      posts.push({ url: input, body: JSON.parse(String(init?.body ?? 'null')) })
      return Promise.resolve(respond())
    }),
  )
  return posts
}

async function fill(electric: string, water: string) {
  await userEvent.type(screen.getByLabelText(STRINGS.finalInvoice.electricNewLabel), electric)
  await userEvent.type(screen.getByLabelText(STRINGS.finalInvoice.waterNewLabel), water)
}

describe('FinalInvoiceModal', () => {
  it('posts the move-out date and both readings as numbers, then shows the total and days', async () => {
    const posts = stub(() => Response.json({ data: invoice }))
    renderWithStore(<FinalInvoiceModal contract={contract} onClose={() => {}} />)

    const date = screen.getByLabelText(STRINGS.finalInvoice.moveOutDateLabel) as HTMLInputElement
    expect(date.value).toBe(todayInput())
    await fill('120', '15')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.finalInvoice.submit }))

    // formatMoney uses a non-breaking space that the DOM normalizer collapses.
    expect(
      await screen.findByText(formatMoney(invoice.total).replace(/\s+/g, ' ')),
    ).toBeInTheDocument()
    expect(screen.getByText(STRINGS.invoice.daysStayedOf(15, 30))).toBeInTheDocument()
    expect(posts).toHaveLength(1)
    expect(posts[0]!.url).toContain(API_ROUTES.contractFinalInvoice(contract.id))
    expect(posts[0]!.body).toEqual({
      move_out_date: todayInput(),
      electric_new: 120,
      water_new: 15,
    })
  })

  it('shows the backend message when the invoice is refused', async () => {
    stub(() =>
      Response.json({ error: { code: 'conflict', message: 'Kỳ này đã phát hành' } }, { status: 409 }),
    )
    renderWithStore(<FinalInvoiceModal contract={contract} onClose={() => {}} />)

    await fill('120', '15')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.finalInvoice.submit }))

    expect(await screen.findByText('Kỳ này đã phát hành')).toBeInTheDocument()
  })

  it('does not send while a reading is blank', async () => {
    const posts = stub(() => Response.json({ data: invoice }))
    renderWithStore(<FinalInvoiceModal contract={contract} onClose={() => {}} />)

    await userEvent.type(screen.getByLabelText(STRINGS.finalInvoice.electricNewLabel), '120')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.finalInvoice.submit }))

    expect(posts).toHaveLength(0)
  })

  it('sends one request when the button is clicked twice, and locks the dialog meanwhile', async () => {
    let release = () => {}
    const held = new Promise<void>((resolve) => {
      release = resolve
    })
    const posts: Posted[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn((input: string, init?: RequestInit) => {
        posts.push({ url: input, body: JSON.parse(String(init?.body ?? 'null')) })
        return held.then(() => Response.json({ data: invoice }))
      }),
    )
    renderWithStore(<FinalInvoiceModal contract={contract} onClose={() => {}} />)

    await fill('120', '15')
    const submit = screen.getByRole('button', { name: STRINGS.finalInvoice.submit })
    await userEvent.dblClick(submit)

    await waitFor(() =>
      expect(screen.getByRole('button', { name: STRINGS.finalInvoice.submitting })).toBeDisabled(),
    )
    // The modal overlay is up, so nothing underneath can take a second click.
    expect(screen.getAllByText(STRINGS.finalInvoice.submitting).length).toBeGreaterThan(1)
    expect(posts).toHaveLength(1)

    release()
    await screen.findByText(STRINGS.finalInvoice.success)
    expect(posts).toHaveLength(1)
  })
})
