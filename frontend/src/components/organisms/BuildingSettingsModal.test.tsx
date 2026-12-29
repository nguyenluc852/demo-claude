import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  API_PREFIX, API_ROUTES, BUILDING_ACCESS, CONTRACT_TEMPLATE, HTTP_METHOD, QUERY_PARAM,
  STRINGS, USER_ROLE,
} from '../../constants'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { admin, renderWithStore, staffStore } from '../../test/utils'
import type { Building, BuildingSettings, User } from '../../types/models'
import { readVietQrImage } from '../../utils/vietqr'
import { BuildingManager } from './BuildingManager'

vi.mock('../../utils/vietqr', () => ({ readVietQrImage: vi.fn() }))

const copy = STRINGS.buildingSettings
const first: Building = { id: 'b1', name: 'Tòa A', address: 'Số 1', created_at: admin.created_at }
const second: Building = { ...first, id: 'b2', name: 'Tòa B', address: 'Số 2' }
const defaultSettings: BuildingSettings = {
  manager_id: null,
  contact_phone: null,
  zalo_phone: null,
  contract_template_id: CONTRACT_TEMPLATE.roomRental,
  party_a: null,
  payment: null,
}
const secondSettings: BuildingSettings = {
  ...defaultSettings,
  manager_id: 'other',
  contact_phone: '0202020202',
}
const rejectedMessage = 'Dữ liệu kiểm thử bị từ chối.'

function account(id: string, buildingId: string, role: string = USER_ROLE.manager): User {
  return {
    ...admin,
    id,
    role,
    username: id,
    email: `${id}@example.test`,
    building_access: [{ building_id: buildingId, access: BUILDING_ACCESS.view }],
  }
}

const primary = account('primary', first.id)
const alternate = account('alternate', first.id)
const other = account('other', second.id)
const tenantWithGrant = account('tenant', first.id, USER_ROLE.tenant)

function stubApi({ failFirstSave = false } = {}) {
  const saved = new Map([[first.id, defaultSettings], [second.id, secondSettings]])
  const writes: { buildingId: string; payload: BuildingSettings }[] = []
  let releaseFailure = () => {}
  const rejection = new Promise<void>((resolve) => { releaseFailure = resolve })
  const requests = vi.fn(async (input: string, init?: RequestInit) => {
    const { pathname, searchParams } = new URL(input, 'http://localhost')
    const path = pathname.slice(API_PREFIX.length)
    if (path === API_ROUTES.buildings) {
      return Response.json({ data: [first, second], meta: { page: 1, size: 20, total: 2 } })
    }
    if (path === API_ROUTES.users) {
      const page = Number(searchParams.get(QUERY_PARAM.page))
      const pages = [[primary, tenantWithGrant], [alternate, other]]
      return Response.json({ data: pages[page - 1], meta: { page, size: 2, total: 4 } })
    }
    const building = [first, second].find(({ id }) => path === API_ROUTES.buildingSettings(id))
    if (!building) throw new Error(`Unexpected request: ${input}`)
    if (init?.method === HTTP_METHOD.put) {
      const payload = JSON.parse(String(init.body)) as BuildingSettings
      writes.push({ buildingId: building.id, payload })
      if (failFirstSave && writes.length === 1) {
        await rejection
        return Response.json({ error: { code: 'TEST_REJECTED', message: rejectedMessage } }, { status: 400 })
      }
      saved.set(building.id, payload)
    }
    return Response.json({ data: saved.get(building.id) })
  })
  vi.stubGlobal('fetch', requests)
  return { requests, writes, releaseFailure }
}

async function renderBuildings(user = admin) {
  const store = staffStore(user)
  await store.dispatch(fetchBuildings())
  renderWithStore(<BuildingManager />, store)
}

async function openSettings(building: Building) {
  const row = screen.getByRole('row', { name: new RegExp(building.name) })
  await userEvent.click(within(row).getByRole('button', { name: copy.action }))
  const modal = within(screen.getByRole('dialog', { name: copy.title }))
  expect(modal.getByRole('heading', { name: building.name })).toBeInTheDocument()
  await modal.findByLabelText(copy.manager)
  return modal
}

afterEach(() => vi.unstubAllGlobals())

describe('building settings', () => {
  it('loads all pages and only offers assigned managers, with independent settings per building', async () => {
    const { writes, requests } = stubApi()
    await renderBuildings()
    expect(requests).toHaveBeenCalledTimes(1)

    const firstModal = await openSettings(first)
    const firstManager = firstModal.getByLabelText(copy.manager)
    expect(within(firstManager).getAllByRole('option').map((option) => option.textContent)).toEqual([
      copy.noManager,
      copy.managerOption(primary.username, primary.email),
      copy.managerOption(alternate.username, alternate.email),
    ])
    expect(firstModal.getByText(copy.partyAFallback)).toBeInTheDocument()
    expect(firstModal.getByText(copy.paymentFallback)).toBeInTheDocument()
    await userEvent.selectOptions(firstManager, alternate.id)
    await userEvent.type(firstModal.getByLabelText(copy.contactPhone), '0101010101')
    await userEvent.click(firstModal.getByRole('button', { name: STRINGS.common.save }))
    expect(await screen.findByText(copy.saved(first.name))).toBeInTheDocument()

    const secondModal = await openSettings(second)
    const secondManager = secondModal.getByLabelText(copy.manager)
    expect(within(secondManager).getAllByRole('option').map((option) => option.textContent)).toEqual([
      copy.noManager,
      copy.managerOption(other.username, other.email),
    ])
    expect(secondManager).toHaveValue(other.id)
    expect(secondModal.getByLabelText(copy.contactPhone)).toHaveValue(secondSettings.contact_phone)
    await userEvent.selectOptions(secondManager, '')
    await userEvent.click(secondModal.getByRole('button', { name: STRINGS.common.save }))
    expect(await screen.findByText(copy.saved(second.name))).toBeInTheDocument()

    expect(writes).toEqual([
      {
        buildingId: first.id,
        payload: { ...defaultSettings, manager_id: alternate.id, contact_phone: '0101010101' },
      },
      { buildingId: second.id, payload: { ...secondSettings, manager_id: null } },
    ])
    const reopened = await openSettings(first)
    expect(reopened.getByLabelText(copy.manager)).toHaveValue(alternate.id)
    expect(reopened.getByLabelText(copy.contactPhone)).toHaveValue('0101010101')
  })

  it('reads a VietQR image and keeps the complete draft on a failed save, then saves it on retry', async () => {
    const { writes, releaseFailure } = stubApi({ failFirstSave: true })
    await renderBuildings()
    const modal = await openSettings(first)
    const save = modal.getByRole('button', { name: STRINGS.common.save })

    await userEvent.type(modal.getByLabelText(copy.zaloPhone), '0303030303')
    await userEvent.selectOptions(modal.getByLabelText(copy.template), CONTRACT_TEMPLATE.anCuHome)
    await userEvent.click(modal.getByLabelText(copy.usePartyA))
    await userEvent.type(modal.getByLabelText(copy.partyAName), 'Chủ nhà')
    await userEvent.type(modal.getByLabelText(copy.partyAAddress), 'Số 3')
    await userEvent.type(modal.getByLabelText(copy.partyAId), '009704056')
    await userEvent.click(modal.getByLabelText(copy.usePayment))
    const qr = modal.getByLabelText(copy.paymentQr)
    expect(save).toBeDisabled()
    const image = new File(['qr'], 'payment.png', { type: 'image/png' })
    vi.mocked(readVietQrImage)
      .mockRejectedValueOnce(new Error(copy.invalidPaymentQr))
      .mockResolvedValueOnce({ bank_bin: '970405', account_number: '0970405678' })
    await userEvent.upload(qr, image)
    expect(await modal.findByRole('alert')).toHaveTextContent(copy.invalidPaymentQr)
    expect(save).toBeDisabled()
    expect(writes).toHaveLength(0)

    await userEvent.upload(qr, image)
    expect(await modal.findByText(copy.paymentQrRead)).toBeInTheDocument()
    const account = modal.getByLabelText(copy.accountNumber)
    expect(account).toHaveValue('0970405678')
    expect(account).toHaveAttribute('readonly')
    await userEvent.type(modal.getByLabelText(copy.bankName), 'Ngân hàng mẫu')
    await userEvent.type(modal.getByLabelText(copy.accountHolder), 'CHU NHA')
    await userEvent.click(save)
    expect(modal.getByRole('button', { name: STRINGS.common.saving })).toBeDisabled()
    expect(qr).toBeDisabled()
    releaseFailure()
    expect(await modal.findByRole('alert')).toHaveTextContent(rejectedMessage)
    expect(account).toHaveValue('0970405678')
    expect(modal.getByLabelText(copy.template)).toHaveValue(CONTRACT_TEMPLATE.anCuHome)
    expect(screen.queryByText(copy.saved(first.name))).toBeNull()

    await userEvent.click(save)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(screen.getByText(copy.saved(first.name))).toBeInTheDocument()
    const attempt = {
      buildingId: first.id,
      payload: {
        ...defaultSettings,
        zalo_phone: '0303030303',
        contract_template_id: CONTRACT_TEMPLATE.anCuHome,
        party_a: { name: 'Chủ nhà', address: 'Số 3', id_number: '009704056' },
        payment: {
          bank_name: 'Ngân hàng mẫu',
          bank_bin: '970405',
          account_number: '0970405678',
          account_holder: 'CHU NHA',
        },
      },
    }
    expect(writes).toEqual([attempt, attempt])

    const reopened = await openSettings(first)
    expect(reopened.getByLabelText(copy.accountNumber)).toHaveValue('0970405678')
    await userEvent.click(reopened.getByLabelText(copy.usePartyA))
    await userEvent.click(reopened.getByLabelText(copy.usePayment))
    await userEvent.click(reopened.getByRole('button', { name: STRINGS.common.save }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(writes[2]).toEqual({
      ...attempt, payload: { ...attempt.payload, party_a: null, payment: null },
    })
  })

  it('exposes no settings action or requests to managers', async () => {
    const { requests } = stubApi()
    await renderBuildings(primary)
    expect(screen.getByText(first.name)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: copy.action })).toBeNull()
    expect(requests).toHaveBeenCalledTimes(1)
  })
})
