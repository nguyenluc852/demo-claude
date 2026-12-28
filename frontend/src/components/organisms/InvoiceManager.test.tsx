import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { API_ROUTES, BUILDING_ACCESS, USER_ROLE, INVOICE_STATUS, STRINGS } from '../../constants'
import { admin, renderWithStore, staffStore } from '../../test/utils'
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
    renderWithStore(<InvoiceManager />, staffStore())

    expect(await screen.findByText(STRINGS.invoice.daysStayedOf(15, 30))).toBeInTheDocument()
    expect(screen.getAllByText(/\d+\/\d+ /)).toHaveLength(1)
  })
})

// Plain string bodies: Node 22's fetch cannot wrap jsdom's Blob in a Response
// ("object.stream is not a function"), which is what CI runs.
/** The list answers at once; the PDF answers when `release` is called, or fails. */
function stubPdfApi(options: { fail?: boolean } = {}) {
  let release: () => void = () => {}
  const held = new Promise<void>((resolve) => {
    release = resolve
  })
  const pdfCalls: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string) => {
      if (input.includes(API_ROUTES.invoicePdf(regular.id))) {
        pdfCalls.push(input)
        return held.then(() =>
          options.fail
            ? Response.json(
                { error: { code: 'internal_error', message: STRINGS.errors.generic } },
                { status: 500 },
              )
            : new Response('pdf'),
        )
      }
      return Promise.resolve(
        Response.json({ data: [regular], meta: { page: 1, size: 1, total: 1 } }),
      )
    }),
  )
  return { pdfCalls, release: () => release() }
}

async function openPdfModal() {
  renderWithStore(<InvoiceManager />, staffStore())
  await userEvent.click(await screen.findByRole('button', { name: STRINGS.invoice.detailHeading }))
  return screen.getByRole('button', { name: STRINGS.invoice.pdfAction })
}

describe('InvoiceManager PDF download', () => {
  it('locks the button while the file is coming, so a second click starts nothing', async () => {
    URL.createObjectURL = () => 'blob:invoice'
    URL.revokeObjectURL = () => {}
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const api = stubPdfApi()
    const button = await openPdfModal()

    await userEvent.click(button)
    const busy = await screen.findByRole('button', { name: STRINGS.invoice.pdfLoading })
    expect(busy).toBeDisabled()
    await userEvent.click(busy)

    api.release()
    await waitFor(() =>
      expect(screen.getByRole('button', { name: STRINGS.invoice.pdfAction })).toBeEnabled(),
    )
    expect(api.pdfCalls).toHaveLength(1)
    expect(click).toHaveBeenCalledTimes(1)
    click.mockRestore()
  })

  it('shows the error when the PDF cannot be built and lets the user try again', async () => {
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const api = stubPdfApi({ fail: true })
    const button = await openPdfModal()

    await userEvent.click(button)
    api.release()

    expect(await screen.findByRole('alert')).toHaveTextContent(STRINGS.errors.generic)
    expect(click).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: STRINGS.invoice.pdfAction })).toBeEnabled()
    click.mockRestore()
  })
})

describe('InvoiceManager mark as paid', () => {
  /** The list answers at once; the payment answers when `release` is called, or fails. */
  function stubPaymentApi(options: { fail?: boolean } = {}) {
    let release: () => void = () => {}
    const held = new Promise<void>((resolve) => {
      release = resolve
    })
    const paymentCalls: string[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn((input: string) => {
        if (input.includes(API_ROUTES.invoicePayment(regular.id))) {
          paymentCalls.push(input)
          return held.then(() =>
            options.fail
              ? Response.json(
                  { error: { code: 'internal_error', message: STRINGS.errors.generic } },
                  { status: 500 },
                )
              : Response.json({
                  data: { ...regular, status: INVOICE_STATUS.paid, paid_amount: regular.total },
                }),
          )
        }
        return Promise.resolve(
          Response.json({ data: [regular], meta: { page: 1, size: 1, total: 1 } }),
        )
      }),
    )
    return { paymentCalls, release: () => release() }
  }

  async function openDetail() {
    renderWithStore(<InvoiceManager />, staffStore())
    await userEvent.click(await screen.findByRole('button', { name: STRINGS.invoice.detailHeading }))
    return screen.getByRole('button', { name: STRINGS.invoice.markPaidAction })
  }

  it('shows it is working while the mail goes out, then closes the dialog', async () => {
    const api = stubPaymentApi()
    const button = await openDetail()

    await userEvent.click(button)
    const busy = await screen.findByRole('button', { name: STRINGS.invoice.markPaidLoading })
    expect(busy).toBeDisabled()
    await userEvent.click(busy)

    api.release()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(api.paymentCalls).toHaveLength(1)
  })

  it('keeps the dialog open and shows the error when recording the payment fails', async () => {
    const api = stubPaymentApi({ fail: true })
    const button = await openDetail()

    await userEvent.click(button)
    api.release()

    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(STRINGS.errors.generic)
    expect(within(dialog).getByRole('button', { name: STRINGS.invoice.markPaidAction })).toBeEnabled()
  })
})

it('keeps details and PDF available to viewers without email or payment actions', async () => {
  stubPdfApi()
  const store = staffStore({
    ...admin, role: USER_ROLE.manager,
    building_access: [{ building_id: regular.building_id, access: BUILDING_ACCESS.view }],
  })
  renderWithStore(<InvoiceManager />, store)
  await userEvent.click(await screen.findByRole('button', { name: STRINGS.invoice.detailHeading }))
  expect(screen.getByRole('button', { name: STRINGS.invoice.pdfAction })).toBeEnabled()
  expect(screen.queryByRole('button', { name: STRINGS.invoice.sendAction })).toBeNull()
  expect(screen.queryByLabelText(STRINGS.invoice.paymentLabel)).toBeNull()
})
