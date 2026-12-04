import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { API_ROUTES, CONTRACT_STATUS, NOTICE_STATUS, STRINGS } from '../../constants'
import { renderWithStore } from '../../test/utils'
import type { MoveOutNotice } from '../../types/models'
import { formatDate, todayInput } from '../../utils/format'
import { MoveOutPanel } from './MoveOutPanel'

afterEach(() => vi.unstubAllGlobals())

const notice: MoveOutNotice = {
  id: 'notice-1',
  contract_id: 'contract-1',
  room_number: '301',
  building_id: 'building-1',
  tenant_name: 'Nguyen Van A',
  tenant_phone: '0900000000',
  move_out_date: '2099-01-15T00:00:00',
  reason: 'Chuyển công tác',
  status: NOTICE_STATUS.new,
  short_notice: false,
  created_at: '2026-12-01T00:00:00',
  updated_at: '2026-12-01T00:00:00',
}

interface Call {
  method: string
  body: unknown
}

/** GET answers with `current`; every write is recorded, and PUT echoes a notice back. */
function stub(current: MoveOutNotice | null, hold?: Promise<void>) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      if (!input.endsWith(API_ROUTES.tenantMoveOut)) {
        throw new Error(`Unexpected request: ${input}`)
      }
      if (method === 'GET') {
        return Promise.resolve(Response.json({ data: current }))
      }
      const body = init?.body ? JSON.parse(String(init.body)) : null
      calls.push({ method, body })
      const done = () =>
        method === 'DELETE'
          ? new Response(null, { status: 204 })
          : Response.json({ data: { ...notice, ...body } })
      return hold ? hold.then(done) : Promise.resolve(done())
    }),
  )
  return calls
}

describe('MoveOutPanel', () => {
  it('shows the form when no notice has been given and sends a null reason when left blank', async () => {
    const calls = stub(null)
    renderWithStore(<MoveOutPanel contractStatus={CONTRACT_STATUS.active} />)

    const date = await screen.findByLabelText(STRINGS.moveOut.dateLabel)
    expect(date).toHaveAttribute('min', todayInput())
    await userEvent.type(date, '2099-01-15')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.moveOut.submit }))

    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]).toEqual({
      method: 'PUT',
      body: { move_out_date: '2099-01-15', reason: null },
    })
    expect(await screen.findByText(formatDate('2099-01-15T00:00:00'))).toBeInTheDocument()
  })

  it('sends the reason when one is typed', async () => {
    const calls = stub(null)
    renderWithStore(<MoveOutPanel contractStatus={CONTRACT_STATUS.active} />)

    await userEvent.type(await screen.findByLabelText(STRINGS.moveOut.dateLabel), '2099-01-15')
    await userEvent.type(screen.getByLabelText(STRINGS.moveOut.reasonLabel), 'Về quê')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.moveOut.submit }))

    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]!.body).toEqual({ move_out_date: '2099-01-15', reason: 'Về quê' })
  })

  it('shows the date already given and withdraws it with a DELETE', async () => {
    vi.stubGlobal('confirm', vi.fn(() => true))
    const calls = stub(notice)
    renderWithStore(<MoveOutPanel contractStatus={CONTRACT_STATUS.active} />)

    expect(await screen.findByText(formatDate(notice.move_out_date))).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: STRINGS.moveOut.withdraw }))

    await waitFor(() => expect(calls).toEqual([{ method: 'DELETE', body: null }]))
    expect(await screen.findByRole('button', { name: STRINGS.moveOut.submit })).toBeInTheDocument()
  })

  it('flags a notice given too close to the date', async () => {
    stub({ ...notice, short_notice: true })
    renderWithStore(<MoveOutPanel contractStatus={CONTRACT_STATUS.active} />)

    const hint = await screen.findByText(STRINGS.moveOut.shortNoticeHint)
    expect(hint).toBeInTheDocument()
    expect(hint).not.toHaveAttribute('data-tone', 'danger')
  })

  it('sends one request when the send button is clicked twice', async () => {
    let release = () => {}
    const hold = new Promise<void>((resolve) => {
      release = resolve
    })
    const calls = stub(null, hold)
    renderWithStore(<MoveOutPanel contractStatus={CONTRACT_STATUS.active} />)

    await userEvent.type(await screen.findByLabelText(STRINGS.moveOut.dateLabel), '2099-01-15')
    await userEvent.dblClick(screen.getByRole('button', { name: STRINGS.moveOut.submit }))

    await waitFor(() =>
      expect(screen.getByRole('button', { name: STRINGS.moveOut.submitting })).toBeDisabled(),
    )
    expect(calls).toHaveLength(1)

    release()
    await screen.findByRole('button', { name: STRINGS.moveOut.update })
    expect(calls).toHaveLength(1)
  })

  it('is read-only once the contract is terminated', async () => {
    stub(notice)
    renderWithStore(<MoveOutPanel contractStatus={CONTRACT_STATUS.terminated} />)

    expect(await screen.findByText(formatDate(notice.move_out_date))).toBeInTheDocument()
    expect(screen.getByText(STRINGS.moveOut.readOnly)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: STRINGS.moveOut.update })).toBeNull()
    expect(screen.queryByRole('button', { name: STRINGS.moveOut.withdraw })).toBeNull()
  })
})
