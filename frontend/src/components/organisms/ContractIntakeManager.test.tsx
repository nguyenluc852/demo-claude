import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import App from '../../App'
import {
  API_PREFIX, API_ROUTES, BUILDING_ACCESS, CONTRACT_INTAKE_STATUS, ERROR_CODE, HTTP_METHOD, PAGINATION,
  PAYMENT_CYCLE, ROOM_STATUS, ROUTE_PATH, STRINGS, USER_ROLE,
} from '../../constants'
import { login } from '../../store/slices/authSlice'
import { admin, makeStore, renderWithStore, stubMemoryStorage } from '../../test/utils'
import type { ContractIntake } from '../../types/models'
import { todayInput } from '../../utils/format'

const copy = STRINGS.contractIntake
const labels = STRINGS.contract
const states = CONTRACT_INTAKE_STATUS
const building = { id: 'b1', name: 'Tòa A' }
const room = { id: 'r1', building_id: building.id, room_number: '101', status: ROOM_STATUS.available }
const email = 'visitor@example.com'
const timestamp = '2026-01-01T12:00:00Z'
const invited: ContractIntake = {
  id: 'i1', room_id: room.id, building_id: building.id, email, status: states.invited, revision: 0,
  expires_at: '2026-01-08T12:00:00Z', room_number: room.room_number, submission: null,
  reason: null, contract_id: null, created_at: timestamp, updated_at: timestamp,
}
const link = `${ROUTE_PATH.contractIntake}#token=fixture-link`
const submitted: ContractIntake = {
  ...invited, status: states.submitted, revision: 1,
  submission: { tenant_name: 'Khách gửi lần đầu', tenant_id_card: '111222333', tenant_phone: '0900000000' },
}
const reason = 'Vui lòng cập nhật họ tên.'
const revisedName = 'Khách đã cập nhật'
const contract = {
  ...room, id: 'contract-1', room_id: room.id, tenant_name: revisedName, tenant_email: email,
  tenant_phone: submitted.submission!.tenant_phone, start_date: timestamp, end_date: timestamp,
  deposit: 0, status: 'active', email_verified: true,
}

function page<T>(data: T[]) {
  return Response.json({ data, meta: { page: 1, size: PAGINATION.defaultSize, total: data.length } })
}

function openContracts(user = admin) {
  stubMemoryStorage()
  window.history.replaceState(null, '', ROUTE_PATH.adminContracts)
  const store = makeStore()
  store.dispatch(login.fulfilled(
    { user, access_token: 'staff-fixture', token_type: 'bearer' }, '', { email, password: 'fixture' },
  ))
  renderWithStore(<App />, store)
  return store
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  window.history.replaceState(null, '', ROUTE_PATH.home)
})

it('keeps a manager with read-only access out of intake management', async () => {
  const fetcher = vi.fn(async (url: string) => {
    if (url.endsWith(API_ROUTES.buildings)) return page([building])
    return page([])
  })
  vi.stubGlobal('fetch', fetcher)
  openContracts({
    ...admin, role: USER_ROLE.manager,
    building_access: [{ building_id: building.id, access: BUILDING_ACCESS.view }],
  })
  expect(await screen.findByRole('heading', { name: STRINGS.nav.contracts })).toBeVisible()
  expect(screen.queryByRole('heading', { name: copy.heading })).toBeNull()
  expect(fetcher.mock.calls.some(([url]) => url.includes(API_ROUTES.contractIntakes))).toBe(false)
})

it.each([admin, {
  ...admin, role: USER_ROLE.manager,
  building_access: [{ building_id: building.id, access: BUILDING_ACCESS.edit }],
}])('$role can invite, request a correction and retry approval', async (staff) => {
  const user = userEvent.setup()
  vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('Clipboard unavailable'))
  let intake: ContractIntake | null = null
  let approved = false
  const roomError = 'Phòng đã chuyển sang tòa khác.'
  const mutations = vi.fn()
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname
    if (path.endsWith(API_ROUTES.buildings)) return page([building])
    if (path.endsWith(API_ROUTES.rooms)) return page(approved ? [] : [room])
    if (path.endsWith(API_ROUTES.contracts)) return page(approved ? [contract] : [])

    if (init.method === HTTP_METHOD.post) mutations(path, JSON.parse(String(init.body)))

    if (path.endsWith(API_ROUTES.contractIntakes)) {
      if (init.method === HTTP_METHOD.get) return page(intake ? [intake] : [])
      intake = invited
      return Response.json({ data: { intake, link, email_sent: false } })
    }
    if (path.endsWith(API_ROUTES.contractIntakeDetail(invited.id))) return Response.json({ data: intake })
    if (path.endsWith(API_ROUTES.contractIntakeRevision(invited.id))) {
      intake = { ...submitted, reason, status: states.needsRevision, revision: 2 }
      return Response.json({ data: { intake, link, email_sent: true } })
    }
    if (path.endsWith(API_ROUTES.contractIntakeApprove(invited.id))) {
      if (intake?.revision === 3) {
        intake = { ...intake, revision: 5 }
        return Response.json({ error: { code: ERROR_CODE.conflict, message: roomError } }, { status: 409 })
      }
      approved = true
      intake = { ...intake!, status: states.approved, revision: 7, contract_id: contract.id }
      return Response.json({ data: contract })
    }
    throw new Error('Unexpected test request')
  }))

  const store = openContracts(staff)
  await screen.findByText(copy.empty)
  await user.click(screen.getByRole('button', { name: copy.invite }))
  let dialog = within(screen.getByRole('dialog'))
  await user.selectOptions(dialog.getByLabelText(labels.roomLabel), room.id)
  await user.type(dialog.getByLabelText(labels.emailLabel), email)
  await user.click(dialog.getByRole('button', { name: copy.invite }))
  expect(await dialog.findByText(copy.emailFailed)).toBeVisible()
  await user.click(dialog.getByRole('button', { name: copy.copyLink }))
  expect(await dialog.findByText(copy.manualCopy)).toBeVisible()
  const linkField = dialog.getByLabelText<HTMLInputElement>(copy.link)
  expect(linkField).toHaveValue(new URL(link, window.location.origin).href)
  expect(linkField).toHaveFocus()
  expect(linkField.selectionEnd).toBe(linkField.value.length)
  expect(JSON.stringify(store.getState())).not.toContain('fixture-link')
  await user.click(dialog.getByRole('button', { name: STRINGS.common.close }))

  intake = submitted
  await user.click(await screen.findByRole('button', { name: copy.refresh }))
  await screen.findByRole('cell', { name: copy.status.submitted })
  await user.click(screen.getByRole('button', { name: copy.detail }))
  dialog = within(screen.getByRole('dialog'))
  expect(await dialog.findByText(submitted.submission!.tenant_name)).toBeVisible()
  await user.click(dialog.getByRole('button', { name: copy.requestRevision }))
  await user.type(dialog.getByLabelText(copy.reason), reason)
  await user.click(within(dialog.getByLabelText(copy.reason).closest('form')!).getByRole('button', { name: copy.requestRevision }))
  expect(await dialog.findByText(copy.emailSent)).toBeVisible()
  await user.click(dialog.getByRole('button', { name: STRINGS.common.close }))

  intake = {
    ...submitted, revision: 3, reason,
    submission: { ...submitted.submission!, tenant_name: revisedName },
    consent_history: [{
      submission_revision: 3,
      tenant_name: revisedName,
      email,
      accepted_at: submitted.updated_at,
      policy: {
        version: '1.0',
        title: 'Chính sách hồ sơ',
        paragraphs: ['Nội dung chính sách khi nộp hồ sơ.'],
        consent_label: 'Tôi đồng ý.',
      },
    }],
  }
  await user.click(await screen.findByRole('button', { name: copy.detail }))
  dialog = within(screen.getByRole('dialog'))
  expect(await dialog.findByText(revisedName)).toBeVisible()
  expect(dialog.getByText(copy.consentHistory)).toBeVisible()
  await user.click(dialog.getByText(/Phiên bản 1\.0/))
  expect(dialog.getByText('Nội dung chính sách khi nộp hồ sơ.')).toBeVisible()
  expect(dialog.queryByText(submitted.submission!.tenant_name)).toBeNull()
  const start = todayInput()
  const end = `${Number(start.slice(0, 4)) + 1}${start.slice(4)}`
  await user.type(dialog.getByLabelText(labels.endLabel), end)
  await user.click(dialog.getByRole('button', { name: copy.approve }))
  expect(await dialog.findByRole('alert')).toHaveTextContent(roomError)
  expect(dialog.getByLabelText(labels.endLabel)).toHaveValue(end)
  await user.click(dialog.getByRole('button', { name: copy.approve }))
  expect(await dialog.findByText(copy.approvalSuccess)).toBeVisible()
  expect(dialog.getByText(contract.id)).toBeVisible()
  expect(await screen.findByRole('cell', { name: revisedName })).toBeVisible()

  const approval = {
    start_date: new Date(start).toISOString(), end_date: new Date(end).toISOString(),
    deposit: 0, payment_cycle: PAYMENT_CYCLE.monthly, occupants: 1, electric_vehicles: 0,
    uses_laundry: false, note: null,
  }
  expect(mutations.mock.calls.map(([path, body]) => [path.slice(API_PREFIX.length), body])).toEqual([
    [API_ROUTES.contractIntakes, { room_id: room.id, email }],
    [API_ROUTES.contractIntakeRevision(invited.id), { revision: 1, reason }],
    [API_ROUTES.contractIntakeApprove(invited.id), { revision: 3, ...approval }],
    [API_ROUTES.contractIntakeApprove(invited.id), { revision: 5, ...approval }],
  ])
})

it('uses the latest revision when replacing and cancelling an open invitation', async () => {
  const user = userEvent.setup()
  vi.spyOn(window, 'confirm').mockReturnValue(true)
  let intake = invited
  const revise = vi.fn()
  const cancel = vi.fn()
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname
    if (path.endsWith(API_ROUTES.buildings)) return page([building])
    if (path.endsWith(API_ROUTES.contractIntakes)) return page([intake])
    if (path.endsWith(API_ROUTES.contractIntakeDetail(intake.id))) return Response.json({ data: intake })
    if (path.endsWith(API_ROUTES.contractIntakeReissue(intake.id))) {
      revise(JSON.parse(String(init.body)))
      intake = { ...intake, revision: 1 }
      return Response.json({ data: { intake, link, email_sent: true } })
    }
    if (path.endsWith(API_ROUTES.contractIntakeCancel(intake.id))) {
      cancel(JSON.parse(String(init.body)))
      intake = { ...intake, revision: 2, status: states.cancelled }
      return Response.json({ data: intake })
    }
    return page([])
  }))

  openContracts()
  await user.click(await screen.findByRole('button', { name: copy.detail }))
  let dialog = within(screen.getByRole('dialog'))
  await user.click(await dialog.findByRole('button', { name: copy.reissue }))
  expect(await dialog.findByText(copy.emailSent)).toBeVisible()
  await user.click(dialog.getByRole('button', { name: STRINGS.common.close }))
  await user.click(await screen.findByRole('button', { name: copy.detail }))
  dialog = within(screen.getByRole('dialog'))
  await user.click(await dialog.findByRole('button', { name: copy.cancel }))
  expect(await dialog.findByText(copy.status.cancelled)).toBeVisible()
  expect(dialog.queryByRole('button', { name: copy.reissue })).toBeNull()
  expect(revise).toHaveBeenCalledWith({ revision: 0 })
  expect(cancel).toHaveBeenCalledWith({ revision: 1 })
})
