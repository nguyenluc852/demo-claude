import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  API_ROUTES,
  BUILDING_ACCESS,
  USER_ROLE,
  CONTRACT_STATUS,
  DOWNLOAD_FILENAME,
  EV_MAX,
  PAYMENT_CYCLE,
  PAGINATION,
  QUERY_PARAM,
  ROOM_STATUS,
  ROOM_TYPE,
  STRINGS,
} from '../../constants'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { admin, renderWithStore, staffStore } from '../../test/utils'
import type { Contract, Room } from '../../types/models'
import { toDateInput, todayInput } from '../../utils/format'
import { ContractManager } from './ContractManager'

afterEach(() => vi.unstubAllGlobals())

const room: Room = {
  id: 'room-1',
  building_id: 'building-1',
  room_number: '301',
  floor: 3,
  room_type: ROOM_TYPE.studio,
  area: 25,
  base_price: 2_000_000,
  amenities: [],
  images: [],
  description: null,
  status: ROOM_STATUS.occupied,
  created_at: '2026-01-01T00:00:00',
}

const unverified: Contract = {
  id: 'contract-1',
  building_id: 'building-1',
  room_id: room.id,
  room_number: room.room_number,
  tenant_name: 'Nguyen Van A',
  tenant_id_card: '079000000001',
  tenant_phone: '0900000000',
  tenant_email: 'unverified@example.com',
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
  email_verified: false,
  created_at: '2026-01-01T00:00:00',
}

const verified: Contract = {
  ...unverified,
  id: 'contract-2',
  room_id: 'room-2',
  room_number: '302',
  tenant_name: 'Nguyen Van B',
  tenant_email: 'verified@example.com',
  email_verified: true,
}

/** A second unverified row, so "only this row is busy" has something to compare against. */
const alsoUnverified: Contract = {
  ...unverified,
  id: 'contract-3',
  room_id: 'room-3',
  room_number: '303',
  tenant_name: 'Nguyen Van C',
  tenant_email: 'other@example.com',
}

interface ResendCall {
  body: unknown
}

/**
 * `resend` decides how the resend request settles: `undefined` resolves it
 * immediately, a promise holds it open so the pending state can be observed.
 */
function stubApi(contracts: Contract[], resend?: Promise<void>) {
  const calls: ResendCall[] = []

  const fetchMock = vi.fn((input: string, init?: RequestInit) => {
    if (input.includes(API_ROUTES.authResendVerification)) {
      calls.push({ body: JSON.parse(String(init?.body ?? 'null')) })
      const done = () => Response.json({ data: { message: STRINGS.contract.verificationResent } })
      return resend ? resend.then(done) : Promise.resolve(done())
    }
    if (input.includes(API_ROUTES.contracts)) {
      return Promise.resolve(
        Response.json({
          data: contracts,
          meta: { page: 1, size: contracts.length, total: contracts.length },
        }),
      )
    }
    if (input.includes(API_ROUTES.rooms)) {
      return Promise.resolve(
        Response.json({ data: [room], meta: { page: 1, size: 1, total: 1 } }),
      )
    }
    throw new Error(`Unexpected request: ${input}`)
  })

  vi.stubGlobal('fetch', fetchMock)
  return calls
}

async function renderManager(contracts: Contract[], resend?: Promise<void>) {
  const calls = stubApi(contracts, resend)
  renderWithStore(<ContractManager />, staffStore())
  await screen.findByText(contracts[0]!.tenant_email)
  return calls
}

/** The row a given tenant sits in, so a button belongs to exactly one contract. */
function row(contract: Contract) {
  return within(screen.getByText(contract.tenant_email).closest('tr') as HTMLElement)
}

function resendButton(contract: Contract) {
  return row(contract).getByRole('button', {
    name: STRINGS.contract.resendVerificationAction,
  })
}

describe('ContractManager verification resend', () => {
  it('offers the resend link only on a tenant who has not verified yet', async () => {
    await renderManager([unverified, verified])

    expect(resendButton(unverified)).toBeInTheDocument()
    expect(
      row(verified).queryByRole('button', {
        name: STRINGS.contract.resendVerificationAction,
      }),
    ).toBeNull()
  })

  it('posts the address of that contract and confirms the link went out', async () => {
    const calls = await renderManager([unverified, verified])

    await userEvent.click(resendButton(unverified))

    await waitFor(() => expect(calls).toHaveLength(1))
    expect(calls[0]!.body).toEqual({ email: unverified.tenant_email })
    expect(await screen.findByText(STRINGS.contract.verificationResent)).toBeInTheDocument()
  })

  // Resending belongs to one row. Tracking it with the shared `submitting` flag
  // would lock the whole grid, which is what `async-ui-state` forbids.
  it('leaves the other rows usable while one link is being sent', async () => {
    let release = () => {}
    const pending = new Promise<void>((resolve) => {
      release = resolve
    })
    await renderManager([unverified, alsoUnverified], pending)

    await userEvent.click(resendButton(unverified))

    await waitFor(() =>
      expect(row(unverified).getByRole('button', { name: STRINGS.contract.resendingVerification }))
        .toBeDisabled(),
    )
    expect(resendButton(alsoUnverified)).toBeEnabled()

    release()
    await screen.findByText(STRINGS.contract.verificationResent)
  })

  it('opens the people and bikes of that contract from its row', async () => {
    await renderManager([unverified, verified])

    await userEvent.click(
      row(unverified).getByRole('button', { name: STRINGS.household.manage }),
    )

    expect(
      await screen.findByText(`${STRINGS.household.heading} · ${unverified.room_number}`),
    ).toBeInTheDocument()
  })
})

/** Serves the list and records the body of every contract PATCH. */
function stubEditApi(contract: Contract) {
  const patches: Record<string, unknown>[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      if (init?.method === 'PATCH') {
        patches.push(JSON.parse(String(init.body)))
        return Promise.resolve(Response.json({ data: contract }))
      }
      if (input.includes(API_ROUTES.contracts)) {
        return Promise.resolve(
          Response.json({ data: [contract], meta: { page: 1, size: 1, total: 1 } }),
        )
      }
      return Promise.resolve(Response.json({ data: [room], meta: { page: 1, size: 1, total: 1 } }))
    }),
  )
  return patches
}

async function openEdit(contract: Contract) {
  const patches = stubEditApi(contract)
  renderWithStore(<ContractManager />, staffStore())
  await screen.findByText(contract.tenant_email)
  await userEvent.click(row(contract).getByRole('button', { name: STRINGS.common.edit }))
  return patches
}

describe('ContractManager electric vehicles', () => {
  it('locks the count and sends 0 when "uses electric vehicles" is not ticked', async () => {
    const patches = await openEdit({ ...unverified, electric_vehicles: 2 })
    const tick = screen.getByLabelText(STRINGS.contract.usesEvLabel)
    const count = screen.getByLabelText(STRINGS.contract.evCountLabel)
    expect(tick).toBeChecked()
    expect(count).toBeEnabled()

    await userEvent.click(tick)

    expect(count).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))
    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0]).toMatchObject({ electric_vehicles: 0 })
  })

  it('sends the count that was typed when it is ticked', async () => {
    const patches = await openEdit(unverified)
    const count = screen.getByLabelText(STRINGS.contract.evCountLabel)
    expect(count).toBeDisabled()

    await userEvent.click(screen.getByLabelText(STRINGS.contract.usesEvLabel))
    await userEvent.clear(count)
    await userEvent.type(count, '2')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0]).toMatchObject({ electric_vehicles: 2 })
  })

  it('bounds the count with min and the shared maximum', async () => {
    await openEdit({ ...unverified, electric_vehicles: 1 })
    const count = screen.getByLabelText(STRINGS.contract.evCountLabel)

    expect(count).toHaveAttribute('min', String(1))
    expect(count).toHaveAttribute('max', String(EV_MAX))
  })
})

describe('ContractManager tenant details for the printed contract', () => {
  it('sends the birth date, job, address and ID card issue date and place', async () => {
    const patches = await openEdit(unverified)

    await userEvent.type(screen.getByLabelText(STRINGS.contract.birthDateLabel), '1995-03-07')
    await userEvent.type(screen.getByLabelText(STRINGS.contract.occupationLabel), 'Kỹ sư')
    await userEvent.type(screen.getByLabelText(STRINGS.contract.addressLabel), '12 Trần Duy Hưng')
    await userEvent.type(screen.getByLabelText(STRINGS.contract.idCardDateLabel), '2021-04-15')
    await userEvent.type(screen.getByLabelText(STRINGS.contract.idCardPlaceLabel), 'Cục CSQLHC')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0]).toMatchObject({
      tenant_birth_date: '1995-03-07T00:00:00.000Z',
      tenant_occupation: 'Kỹ sư',
      tenant_address: '12 Trần Duy Hưng',
      tenant_id_card_date: '2021-04-15T00:00:00.000Z',
      tenant_id_card_place: 'Cục CSQLHC',
    })
  })

  it('leaves the details empty on a contract that has none, and sends no date', async () => {
    const patches = await openEdit(unverified)
    expect(screen.getByLabelText(STRINGS.contract.birthDateLabel)).toHaveValue('')

    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0]).toMatchObject({ tenant_birth_date: null, tenant_id_card_date: null })
  })
})

describe('ContractManager final invoice', () => {
  it('offers the final invoice on a live contract and not on a terminated one', async () => {
    const ended: Contract = {
      ...verified,
      id: 'contract-4',
      tenant_email: 'ended@example.com',
      status: CONTRACT_STATUS.terminated,
    }
    await renderManager([unverified, ended])

    expect(
      row(unverified).getByRole('button', { name: STRINGS.finalInvoice.action }),
    ).toBeInTheDocument()
    expect(row(ended).queryByRole('button', { name: STRINGS.finalInvoice.action })).toBeNull()
  })

  it('opens the final invoice dialog for that contract', async () => {
    await renderManager([unverified])

    await userEvent.click(row(unverified).getByRole('button', { name: STRINGS.finalInvoice.action }))

    expect(
      await screen.findByText(`${STRINGS.finalInvoice.heading} · ${unverified.room_number}`),
    ).toBeInTheDocument()
  })
})

const DOCX_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

/**
 * Serves the list and holds the document request open until `release` is
 * called, so the pending state of a row can be observed. `fail` answers it
 * with the error envelope instead of the `.docx` bytes.
 */
function stubDocumentApi(contracts: Contract[], { fail = false } = {}) {
  const documentCalls: string[] = []
  let release = () => {}
  const held = new Promise<void>((resolve) => {
    release = resolve
  })

  vi.stubGlobal(
    'fetch',
    vi.fn((input: string) => {
      const target = contracts.find((contract) =>
        input.includes(API_ROUTES.contractDocument(contract.id)),
      )
      if (target) {
        documentCalls.push(input)
        return held.then(() =>
          fail
            ? Response.json(
                { error: { code: 'internal_error', message: STRINGS.errors.generic } },
                { status: 500 },
              )
            : new Response('docx', {
                headers: {
                  'Content-Type': DOCX_TYPE,
                  'Content-Disposition': 'attachment; filename="hop-dong.docx"',
                },
              }),
        )
      }
      if (input.includes(API_ROUTES.contracts)) {
        return Promise.resolve(
          Response.json({
            data: contracts,
            meta: { page: 1, size: contracts.length, total: contracts.length },
          }),
        )
      }
      return Promise.resolve(Response.json({ data: [room], meta: { page: 1, size: 1, total: 1 } }))
    }),
  )
  return { documentCalls, release: () => release() }
}

/** jsdom has no object URLs and cannot follow a download link; record the file name instead. */
function stubDownload() {
  const saved: string[] = []
  const created: Blob[] = []
  URL.createObjectURL = (blob: Blob) => {
    created.push(blob)
    return 'blob:contract'
  }
  URL.revokeObjectURL = () => {}
  const click = vi
    .spyOn(HTMLAnchorElement.prototype, 'click')
    .mockImplementation(function (this: HTMLAnchorElement) {
      saved.push(this.download)
    })
  return { saved, created, restore: () => click.mockRestore() }
}

function printButton(contract: Contract) {
  return row(contract).getByRole('button', { name: STRINGS.contract.printAction })
}

describe('ContractManager print contract', () => {
  it('offers printing on a terminated contract too', async () => {
    const ended: Contract = {
      ...verified,
      id: 'contract-4',
      tenant_email: 'ended@example.com',
      status: CONTRACT_STATUS.terminated,
    }
    stubDocumentApi([unverified, ended])
    renderWithStore(<ContractManager />, staffStore())
    await screen.findByText(ended.tenant_email)

    expect(printButton(ended)).toBeInTheDocument()
  })

  it('downloads the document of that contract and names the file after its room', async () => {
    const api = stubDocumentApi([unverified, verified])
    const download = stubDownload()
    renderWithStore(<ContractManager />, staffStore())
    await screen.findByText(unverified.tenant_email)

    await userEvent.click(printButton(verified))
    api.release()

    await waitFor(() => expect(download.saved).toHaveLength(1))
    expect(api.documentCalls).toHaveLength(1)
    expect(api.documentCalls[0]).toContain(API_ROUTES.contractDocument(verified.id))
    expect(download.created[0]?.type).toBe(DOCX_TYPE)
    expect(download.saved[0]).toBe(DOWNLOAD_FILENAME.contractDocument(verified.room_number!))
    download.restore()
  })

  // One row in flight must not lock the others (`async-ui-state`), and a
  // second click on the busy row must not start a second download.
  it('locks only that row while the file is coming and ignores a second click', async () => {
    const api = stubDocumentApi([unverified, alsoUnverified])
    const download = stubDownload()
    renderWithStore(<ContractManager />, staffStore())
    await screen.findByText(unverified.tenant_email)

    await userEvent.click(printButton(unverified))
    const busy = await waitFor(() =>
      row(unverified).getByRole('button', { name: STRINGS.contract.printing }),
    )
    expect(busy).toBeDisabled()
    await userEvent.click(busy)
    expect(printButton(alsoUnverified)).toBeEnabled()

    api.release()
    await waitFor(() => expect(printButton(unverified)).toBeEnabled())
    expect(api.documentCalls).toHaveLength(1)
    expect(download.saved).toHaveLength(1)
    download.restore()
  })

  it('shows the error when the document cannot be built', async () => {
    const api = stubDocumentApi([unverified], { fail: true })
    const download = stubDownload()
    renderWithStore(<ContractManager />, staffStore())
    await screen.findByText(unverified.tenant_email)

    await userEvent.click(printButton(unverified))
    api.release()

    expect(await screen.findByText(STRINGS.errors.generic)).toBeInTheDocument()
    expect(download.saved).toHaveLength(0)
    expect(printButton(unverified)).toBeEnabled()
    download.restore()
  })
})

describe('ContractManager shared laundry', () => {
  it('sends uses_laundry true when the box is ticked', async () => {
    const patches = await openEdit(unverified)
    const tick = screen.getByLabelText(STRINGS.contract.usesLaundryLabel)
    expect(tick).not.toBeChecked()

    await userEvent.click(tick)
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0]).toMatchObject({ uses_laundry: true })
  })

  it('ticks the box for a contract that uses the laundry and sends false when unticked', async () => {
    const patches = await openEdit({ ...unverified, uses_laundry: true })
    const tick = screen.getByLabelText(STRINGS.contract.usesLaundryLabel)
    expect(tick).toBeChecked()

    await userEvent.click(tick)
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    await waitFor(() => expect(patches).toHaveLength(1))
    expect(patches[0]).toMatchObject({ uses_laundry: false })
  })

  const freeRoom: Room = { ...room, status: ROOM_STATUS.available }

  it('starts a new contract unticked and sends false', async () => {
    const posts: Record<string, unknown>[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn((input: string, init?: RequestInit) => {
        if (init?.method === 'POST') {
          posts.push(JSON.parse(String(init.body)))
          return Promise.resolve(Response.json({ data: unverified }))
        }
        if (input.includes(API_ROUTES.contracts)) {
          return Promise.resolve(Response.json({ data: [], meta: { page: 1, size: 1, total: 0 } }))
        }
        return Promise.resolve(
          Response.json({ data: [freeRoom], meta: { page: 1, size: 1, total: 1 } }),
        )
      }),
    )
    renderWithStore(<ContractManager />, staffStore())
    await userEvent.click(await screen.findByRole('button', { name: STRINGS.contract.addAction }))
    expect(screen.getByLabelText(STRINGS.contract.usesLaundryLabel)).not.toBeChecked()

    await userEvent.type(screen.getByLabelText(STRINGS.contract.tenantNameLabel), 'A')
    await userEvent.type(screen.getByLabelText(STRINGS.contract.idCardLabel), '1')
    await userEvent.type(screen.getByLabelText(STRINGS.contract.phoneLabel), '1')
    await userEvent.type(screen.getByLabelText(STRINGS.contract.emailLabel), 'a@b.c')
    await userEvent.selectOptions(screen.getByLabelText(STRINGS.contract.roomLabel), freeRoom.id)
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toMatchObject({ uses_laundry: false })
  })
})

describe('ContractManager start date', () => {
  afterEach(() => vi.useRealTimers())

  // A local-time morning: in a zone ahead of UTC the UTC date is still the day before.
  const NOW = new Date(2027, 2, 10, 6, 30)

  it('keeps a new contract from starting before today and defaults it to today', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(NOW)
    stubApi([verified])
    renderWithStore(<ContractManager />, staffStore())
    await userEvent.click(await screen.findByRole('button', { name: STRINGS.contract.addAction }))

    const start = screen.getByLabelText(STRINGS.contract.startLabel)
    expect(start).toHaveAttribute('min', todayInput())
    expect(start).toHaveValue(todayInput())
  })

  it('puts no lower bound on the start date of a contract being edited', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(NOW)
    await openEdit(unverified)

    const start = screen.getByLabelText(STRINGS.contract.startLabel)
    expect(start).not.toHaveAttribute('min')
    expect(start).toHaveValue(toDateInput(unverified.start_date))
  })
})

it('lets viewers download and inspect a contract without mutation actions', async () => {
  stubApi([unverified])
  const store = staffStore({
    ...admin, role: USER_ROLE.manager,
    building_access: [{ building_id: 'building-1', access: BUILDING_ACCESS.view }],
  })
  renderWithStore(<ContractManager />, store)
  await screen.findByText(unverified.tenant_email)
  expect(row(unverified).getByRole('button', { name: STRINGS.contract.printAction })).toBeEnabled()
  expect(row(unverified).getByRole('button', { name: STRINGS.household.manage })).toBeEnabled()
  for (const name of [
    STRINGS.contract.addAction, STRINGS.contract.resendVerificationAction, STRINGS.finalInvoice.action,
    STRINGS.common.delete, STRINGS.common.edit,
  ]) expect(screen.queryByRole('button', { name })).toBeNull()
})

it('offers editable rooms beyond a full first page of view-only rooms', async () => {
  const viewRoom = { ...room, building_id: 'building-1', status: ROOM_STATUS.available }
  const editRoom = { ...viewRoom, id: 'edit-room', building_id: 'building-2' }
  const firstPage = Array.from({ length: PAGINATION.defaultSize }, (_, index) => ({
    ...viewRoom, id: `view-${index}`,
  }))
  const requests: URLSearchParams[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const path = new URL(url, window.location.origin)
    if (path.pathname.endsWith(API_ROUTES.contracts)) {
      return Response.json({ data: [], meta: { page: 1, size: PAGINATION.defaultSize, total: 0 } })
    }
    requests.push(path.searchParams)
    const page = Number(path.searchParams.get(QUERY_PARAM.page) ?? PAGINATION.defaultPage)
    return Response.json({
      data: page === 1 ? firstPage : [editRoom],
      meta: { page, size: PAGINATION.defaultSize, total: firstPage.length + 1 },
    })
  }))
  const store = staffStore({
    ...admin, role: USER_ROLE.manager, building_access: [
      { building_id: viewRoom.building_id, access: BUILDING_ACCESS.view },
      { building_id: editRoom.building_id, access: BUILDING_ACCESS.edit },
    ],
  })
  store.dispatch(fetchBuildings.fulfilled([viewRoom, editRoom].map(({ building_id: id }) =>
    ({ id, name: id, address: null, created_at: room.created_at })), ''))
  renderWithStore(<ContractManager />, store)
  await userEvent.click(screen.getByRole('button', { name: STRINGS.contract.addAction }))
  const rooms = screen.getByLabelText(STRINGS.contract.roomLabel)
  const option = await within(rooms).findByRole('option', {
    name: `${editRoom.room_number} · ${editRoom.building_id}`,
  })
  expect(option).toHaveValue(editRoom.id)
  expect(within(rooms).queryByRole('option', {
    name: `${viewRoom.room_number} · ${viewRoom.building_id}`,
  })).toBeNull()
  expect(requests.map((query) => query.get(QUERY_PARAM.page))).toEqual(['1', '2'])
  expect(requests.every((query) => !query.has(QUERY_PARAM.buildingId))).toBe(true)
})
