import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { CONTRACT_STATUS, ERROR_CODE, STRINGS } from '../../constants'
import { renderWithStore } from '../../test/utils'
import type { HouseholdScope, Resident, Vehicle } from '../../types/models'
import { HouseholdPanel } from './HouseholdPanel'

afterEach(() => vi.unstubAllGlobals())

const staff: HouseholdScope = { kind: 'staff', contractId: 'c1' }
const tenant: HouseholdScope = { kind: 'tenant' }

function resident(id: string, name: string): Resident {
  return {
    id,
    contract_id: 'c1',
    full_name: name,
    id_card: `00${id}`,
    phone: null,
    created_at: '2026-01-01T00:00:00',
  }
}

function page<T>(rows: T[]) {
  return { data: rows, meta: { page: 1, size: 20, total: rows.length } }
}

interface Call {
  url: string
  method: string
  body: unknown
}

/** `hold` delays every DELETE so a test can look at the mid-flight state. */
function stubApi(
  residents: Resident[],
  vehicles: Vehicle[] = [],
  options: { refuse?: string; hold?: Promise<void> } = {},
) {
  const calls: Call[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      calls.push({ url: input, method, body: init?.body ? JSON.parse(String(init.body)) : null })
      if (method === 'GET') {
        const body = input.includes('residents') ? page(residents) : page(vehicles)
        return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }))
      }
      if (options.refuse) {
        const error = { error: { code: ERROR_CODE.conflict, message: options.refuse } }
        return Promise.resolve(new Response(JSON.stringify(error), { status: 409 }))
      }
      if (method === 'DELETE') {
        const done = () => new Response(null, { status: 204 })
        return options.hold ? options.hold.then(done) : Promise.resolve(done())
      }
      return Promise.resolve(
        new Response(JSON.stringify({ data: resident('9', 'Moi') }), { status: 201 }),
      )
    }),
  )
  return calls
}

const HOLDER_NAME = 'Vu Minh Duc'

function renderPanel(scope: HouseholdScope, status: string, occupants: number, canEdit = true) {
  return renderWithStore(
    <HouseholdPanel
      canEdit={canEdit}
      scope={scope}
      contractStatus={status}
      occupants={occupants}
      holderName={HOLDER_NAME}
    />,
  )
}

const addResidentButton = () => screen.queryByRole('button', { name: STRINGS.household.addResident })

describe('HouseholdPanel', () => {
  it('drops owners who already have a bike from the select', async () => {
    const bike: Vehicle = {
      id: 'v1',
      contract_id: 'c1',
      plate: '59A1-12345',
      owner_resident_id: null,
      created_at: '2026-01-01T00:00:00',
    }
    stubApi([resident('1', 'Tran B')], [bike])
    renderPanel(staff, CONTRACT_STATUS.active, 3)
    expect(await screen.findByRole('option', { name: 'Tran B' })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: HOLDER_NAME })).toBeNull()
  })

  it('offers the holder by real name in the vehicle owner select', async () => {
    stubApi([])
    renderPanel(staff, CONTRACT_STATUS.active, 3)
    expect(await screen.findByRole('option', { name: HOLDER_NAME })).toBeInTheDocument()
  })

  it('shows how many places are left, holder included in the count', async () => {
    stubApi([resident('1', 'Tran B')])
    renderPanel(staff, CONTRACT_STATUS.active, 3) // holder + 2 more, one taken
    expect(await screen.findByText(`${STRINGS.household.slotsLeft}: 1`)).toBeInTheDocument()
  })

  it('turns the add button off once the contract is full', async () => {
    stubApi([resident('1', 'Tran B')])
    renderPanel(staff, CONTRACT_STATUS.active, 2)
    await screen.findByRole('cell', { name: 'Tran B' })
    expect(addResidentButton()).toBeDisabled()
    expect(screen.getByText(STRINGS.household.slotsFull)).toBeInTheDocument()
  })

  it('is read-only for a tenant whose contract has ended', async () => {
    stubApi([resident('1', 'Tran B')])
    renderPanel(tenant, CONTRACT_STATUS.terminated, 3)
    await screen.findByRole('cell', { name: 'Tran B' })
    expect(addResidentButton()).toBeNull()
    expect(screen.queryByRole('button', { name: STRINGS.common.delete })).toBeNull()
    expect(screen.getByText(STRINGS.household.readOnly)).toBeInTheDocument()
  })

  it('uses the contract permission for staff even when the contract is active', async () => {
    stubApi([resident('1', 'Tran B')])
    renderPanel(staff, CONTRACT_STATUS.active, 3, false)
    await screen.findByRole('cell', { name: 'Tran B' })
    expect(addResidentButton()).toBeNull()
    expect(screen.queryByRole('button', { name: STRINGS.common.delete })).toBeNull()
  })

  it('still lets staff work on an ended contract', async () => {
    stubApi([resident('1', 'Tran B')])
    renderPanel(staff, CONTRACT_STATUS.terminated, 3)
    await screen.findByRole('cell', { name: 'Tran B' })
    expect(addResidentButton()).toBeEnabled()
  })

  it('labels every data cell with its column header', async () => {
    stubApi([resident('1', 'Tran B')])
    renderPanel(staff, CONTRACT_STATUS.active, 3)
    await screen.findByRole('cell', { name: 'Tran B' })
    for (const table of screen.getAllByRole('table')) {
      const headers = within(table)
        .getAllByRole('columnheader')
        .map((th) => th.textContent)
        .filter((text) => text !== STRINGS.common.actions)
      const labels = Array.from(table.querySelectorAll('tbody tr:first-child td[data-label]')).map(
        (td) => td.getAttribute('data-label'),
      )
      if (labels.length > 0) {
        expect(labels).toEqual(headers)
      }
    }
  })

  it('posts a new resident to the staff path with what was typed', async () => {
    const calls = stubApi([])
    renderPanel(staff, CONTRACT_STATUS.active, 3)
    await screen.findByText(STRINGS.household.residentsEmpty)

    await userEvent.type(screen.getByLabelText(STRINGS.household.fullNameLabel), 'Le C')
    await userEvent.type(screen.getByLabelText(STRINGS.household.idCardLabel), '0123')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.household.addResident }))

    await waitFor(() => expect(calls.some((c) => c.method === 'POST')).toBe(true))
    const post = calls.find((c) => c.method === 'POST')!
    expect(post.url).toContain('/contracts/c1/residents')
    expect(post.body).toMatchObject({ full_name: 'Le C', id_card: '0123' })
  })

  it('shows the API reason when a plate is refused', async () => {
    const reason = 'Biển số này đã được đăng ký cho một xe khác'
    stubApi([], [], { refuse: reason })
    renderPanel(tenant, CONTRACT_STATUS.active, 3)
    await screen.findByText(STRINGS.household.vehiclesEmpty)

    await userEvent.type(screen.getByLabelText(STRINGS.household.plateLabel), '29A112345')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.household.addVehicle }))
    expect(await screen.findByText(reason)).toBeInTheDocument()
  })

  it('deletes one row without locking the others', async () => {
    let release = () => {}
    const hold = new Promise<void>((resolve) => {
      release = resolve
    })
    vi.stubGlobal('confirm', () => true)
    stubApi([resident('1', 'Tran B'), resident('2', 'Le C')], [], { hold })
    renderPanel(staff, CONTRACT_STATUS.active, 4)
    await screen.findByRole('cell', { name: 'Tran B' })

    const rowOf = (name: string) => within(screen.getByRole('cell', { name }).closest('tr')!)
    await userEvent.click(rowOf('Tran B').getByRole('button', { name: STRINGS.common.delete }))
    await waitFor(() =>
      expect(rowOf('Tran B').getByRole('button', { name: STRINGS.common.deleting })).toBeDisabled(),
    )
    expect(rowOf('Le C').getByRole('button', { name: STRINGS.common.delete })).toBeEnabled()
    release()
  })
})
