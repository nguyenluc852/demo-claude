import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import App from './App'
import { API_ROUTES, BUILDING_ACCESS, ERROR_CODE, HEALTH_STATUS_OK, HTTP_METHOD, LEAD_STATUS, PAGINATION, ROUTE_PATH, STORAGE_KEY, STRINGS, USER_ROLE } from './constants'
import { login } from './store/slices/authSlice'
import { admin, makeStore, renderWithStore, stubMemoryStorage } from './test/utils'

const manager = { ...admin, role: USER_ROLE.manager }
const session = { user: manager, access_token: 'test-session', token_type: 'bearer' }
const credentials = { email: manager.email, password: 'test-input' }
const legacyPath = '/register'

beforeEach(() => {
  stubMemoryStorage()
  window.history.replaceState(null, '', ROUTE_PATH.home)
  vi.stubGlobal('fetch', vi.fn(async (url: string) =>
    Response.json({ data: url.endsWith(API_ROUTES.authLogin) ? session : [] }),
  ))
})

afterEach(() => {
  window.history.replaceState(null, '', ROUTE_PATH.home)
  vi.unstubAllGlobals()
})

it('keeps login without offering self-registration', async () => {
  window.history.replaceState(null, '', ROUTE_PATH.login)
  renderWithStore(<App />)
  expect(document.querySelector(`a[href="${legacyPath}"]`)).toBeNull()
  expect(screen.queryByLabelText(STRINGS.auth.usernameLabel)).toBeNull()
  await userEvent.type(screen.getByLabelText(STRINGS.auth.emailLabel), credentials.email)
  await userEvent.type(screen.getByLabelText(STRINGS.auth.passwordLabel), credentials.password)
  await userEvent.click(screen.getByRole('button', { name: STRINGS.auth.loginAction }))
  expect(await screen.findByText(STRINGS.user.noBuildings)).toBeInTheDocument()
})

it('routes the old signup URL to the missing page', () => {
  window.history.replaceState(null, '', legacyPath)
  renderWithStore(<App />)
  expect(screen.getByText(STRINGS.errors.notFoundPage)).toBeInTheDocument()
  expect(screen.queryByLabelText(STRINGS.auth.passwordLabel)).toBeNull()
})

it('keeps the public booking form', () => {
  renderWithStore(<App />)
  expect(screen.getByRole('button', { name: STRINGS.lead.submitAction })).toBeEnabled()
})

function openRooms(user: typeof manager) {
  window.history.replaceState(null, '', ROUTE_PATH.adminRooms)
  const store = makeStore()
  store.dispatch(login.fulfilled({ ...session, user }, '', credentials))
  renderWithStore(<App />, store)
  return store
}

it('blocks direct CMS data routes with no buildings while keeping home and logout', async () => {
  openRooms(manager)
  expect(await screen.findByText(STRINGS.user.noBuildings)).toBeInTheDocument()
  expect(screen.queryByText(STRINGS.room.heading)).toBeNull()
  expect(screen.getByRole('link', { name: STRINGS.nav.home })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: STRINGS.nav.logout })).toBeEnabled()
  expect(fetch).toHaveBeenCalledTimes(1)
})

it.each([403, 404])('refreshes the profile and buildings after a scoped %s', async (status) => {
  const urls: string[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    urls.push(url)
    if (url.endsWith(API_ROUTES.authMe)) return Response.json({ data: manager })
    if (url.endsWith(API_ROUTES.buildings)) return Response.json({ data: [{ id: 'b1' }] })
    return Response.json({}, { status })
  }))
  openRooms({ ...manager, building_access: [{ building_id: 'b1', access: BUILDING_ACCESS.edit }] })
  await screen.findByText(STRINGS.user.noBuildings)
  expect(urls.filter((url) => url.endsWith(API_ROUTES.authMe))).toHaveLength(1)
  expect(urls.filter((url) => url.endsWith(API_ROUTES.buildings))).toHaveLength(2)
})

it('rechecks access on focus and stops showing the page if building sync fails', async () => {
  const user = { ...manager, building_access: [{ building_id: 'b1', access: BUILDING_ACCESS.view }] }
  let fail = false
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.endsWith(API_ROUTES.authMe)) return Response.json({ data: user })
    if (url.endsWith(API_ROUTES.buildings)) {
      return fail ? Response.json({}, { status: 500 }) : Response.json({ data: [{ id: 'b1' }] })
    }
    return Response.json({ data: [] })
  }))
  openRooms(user)
  await screen.findByText(STRINGS.room.empty)
  fail = true
  act(() => { window.dispatchEvent(new Event('focus')) })
  expect(await screen.findByRole('button', { name: STRINGS.common.retry })).toBeEnabled()
  expect(screen.queryByText(STRINGS.room.heading)).toBeNull()
})

const building = { id: 'b1', name: 'A', address: null, created_at: admin.created_at }
const scopedManager = {
  ...manager,
  building_access: [{ building_id: building.id, access: BUILDING_ACCESS.edit }],
}

function page<T>(data: T[]) {
  return Response.json({ data, meta: { page: 1, size: PAGINATION.defaultSize, total: data.length } })
}

function openAdminPage(path: string, user: typeof admin) {
  window.history.replaceState(null, '', path)
  const store = makeStore()
  store.dispatch(login.fulfilled({ ...session, user }, '', credentials))
  renderWithStore(<App />, store)
  return store
}

it.each([admin, scopedManager])('only lets $role create a manager directly on Dashboard', async (user) => {
  const input = { username: 'new-manager', email: 'new-manager@example.com', password: 'test-input' }
  const usersRequests = vi.fn()
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname
    if (path.endsWith(API_ROUTES.users)) {
      usersRequests(init.method, JSON.parse(String(init.body ?? 'null')))
      return Response.json({
        data: { ...manager, id: 'new', username: input.username, email: input.email },
      }, { status: 201 })
    }
    if (path.endsWith(API_ROUTES.buildings)) return page([building])
    if (path.endsWith(API_ROUTES.roomsGrid)) return page([])
    if (path.endsWith(API_ROUTES.health)) {
      return Response.json({ data: { status: HEALTH_STATUS_OK, version: 'test' } })
    }
    if (path.endsWith(API_ROUTES.dashboardRevenue)) {
      return Response.json({ data: { points: [], total_revenue: 0, total_collected: 0 } })
    }
    return Response.json({ data: {
      total_rooms: 0, available_rooms: 0, occupied_rooms: 0, maintenance_rooms: 0,
      overdue_rooms: 0, active_contracts: 0, expiring_contracts: 0, unpaid_invoices: 0,
      outstanding_amount: 0, current_month_revenue: 0,
    } })
  }))
  const store = openAdminPage(ROUTE_PATH.admin, user)
  await screen.findByText(STRINGS.dashboard.gridEmpty)
  if (user.role === USER_ROLE.admin) {
    const trigger = screen.getByRole('button', { name: STRINGS.user.createManager })
    expect(screen.queryByLabelText(STRINGS.auth.usernameLabel)).toBeNull()
    await userEvent.click(trigger)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByLabelText(STRINGS.auth.usernameLabel)).toHaveFocus()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(trigger).toHaveFocus()

    await userEvent.click(trigger)
    const dialog = within(screen.getByRole('dialog', { name: STRINGS.user.createManager }))
    await userEvent.type(dialog.getByLabelText(STRINGS.auth.usernameLabel), input.username)
    await userEvent.type(dialog.getByLabelText(STRINGS.auth.emailLabel), input.email)
    await userEvent.type(dialog.getByLabelText(STRINGS.auth.passwordLabel), input.password)
    await userEvent.click(dialog.getByRole('button', { name: STRINGS.user.createManager }))
    await screen.findByText(STRINGS.user.managerCreated)
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(trigger).toHaveFocus()
    expect(usersRequests.mock.calls).toEqual([[HTTP_METHOD.post, input]])
    expect(store.getState().auth).toMatchObject({ user, token: session.access_token })
  } else {
    expect(screen.queryByLabelText(STRINGS.auth.usernameLabel)).toBeNull()
    expect(screen.queryByRole('button', { name: STRINGS.user.createManager })).toBeNull()
    expect(usersRequests).not.toHaveBeenCalled()
  }
})

it.each([HTTP_METHOD.patch, HTTP_METHOD.delete])(
  'clears and revalidates cached leads after a denied %s with unchanged grants',
  async (method) => {
    const visitor = {
      id: 'lead-1', building_id: building.id, name: 'Visitor moved out of scope',
      phone: '0900000000', email: 'visitor@example.com', message: null,
      room_id: 'room-1', room_number: '101', visit_date: null, visit_time: null,
      status: LEAD_STATUS.new, created_at: admin.created_at,
    }
    let finish!: () => void
    const pending = new Promise<void>((resolve) => { finish = resolve })
    const list = vi.fn()
    const detail = vi.fn()
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
      const path = new URL(url, window.location.origin).pathname
      if (path.endsWith(API_ROUTES.authMe)) return Response.json({ data: scopedManager })
      if (path.endsWith(API_ROUTES.buildings)) return page([building])
      if (path.endsWith(API_ROUTES.leadDetail(visitor.id))) {
        detail(init.method)
        return Response.json({ error: {
          code: ERROR_CODE.notFound, message: STRINGS.errors.generic,
        } }, { status: 404 })
      }
      list()
      if (list.mock.calls.length === 1) return page([visitor])
      await pending
      return page([])
    }))
    const store = openAdminPage(ROUTE_PATH.adminLeads, scopedManager)
    expect(await screen.findByText(visitor.email)).toBeVisible()
    if (method === HTTP_METHOD.patch) {
      await userEvent.selectOptions(screen.getByRole('combobox'), LEAD_STATUS.contacted)
    } else {
      const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true)
      try {
        await userEvent.click(screen.getByRole('button', { name: STRINGS.common.delete }))
      } finally {
        confirm.mockRestore()
      }
    }
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2))
    expect(detail).toHaveBeenCalledWith(method)
    expect(screen.queryByText(visitor.email)).toBeNull()
    finish()
    expect(await screen.findByText(STRINGS.lead.empty)).toBeVisible()
    expect(store.getState().auth.user).toEqual(scopedManager)
    expect(store.getState().leads.entities).toEqual([])
  },
)

const passwordCopy = STRINGS.changePassword
const tenant = { ...admin, role: USER_ROLE.tenant }

it.each([admin, scopedManager, tenant])('opens the same password dialog for $role', async (user) => {
  if (user.role === USER_ROLE.tenant) {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => (
      url.endsWith(API_ROUTES.tenantMe)
        ? Response.json({ error: { code: ERROR_CODE.notFound, message: STRINGS.tenant.noContract } }, { status: 404 })
        : page([])
    )))
  }
  openAdminPage(
    user.role === USER_ROLE.tenant ? ROUTE_PATH.tenantProfile : ROUTE_PATH.adminRooms,
    user,
  )
  const trigger = await screen.findByRole('button', { name: passwordCopy.action })
  await userEvent.click(trigger)
  const dialog = within(screen.getByRole('dialog', { name: passwordCopy.action }))
  for (const label of [passwordCopy.currentLabel, passwordCopy.newLabel, passwordCopy.confirmLabel]) {
    expect(dialog.getByLabelText(label)).toHaveAttribute('type', 'password')
  }
  await userEvent.keyboard('{Escape}')
  expect(trigger).toHaveFocus()
})

it('validates confirmation, shows password errors and signs out after a successful retry', async () => {
  const serverError = 'Mật khẩu hiện tại không đúng.'
  const serverSuccess = 'Đã đổi mật khẩu.'
  let complete!: (response: Response) => void
  const request = vi.fn((_method: string, _body: unknown) =>
    new Promise<Response>((resolve) => { complete = resolve }),
  )
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    if (url.endsWith(API_ROUTES.authChangePassword)) {
      return request(init.method ?? '', JSON.parse(String(init.body)))
    }
    return page([])
  }))

  const store = openAdminPage(ROUTE_PATH.adminRooms, admin)
  await userEvent.click(await screen.findByRole('button', { name: passwordCopy.action }))
  const dialog = within(screen.getByRole('dialog'))
  const current = dialog.getByLabelText(passwordCopy.currentLabel)
  const next = dialog.getByLabelText(passwordCopy.newLabel)
  const confirm = dialog.getByLabelText(passwordCopy.confirmLabel)
  const submit = dialog.getByRole('button', { name: passwordCopy.action })
  await userEvent.type(current, 'test-old')
  await userEvent.type(next, 'test-new')
  await userEvent.type(confirm, 'test-mismatch')
  await userEvent.click(submit)
  expect(dialog.getByRole('alert')).toHaveTextContent(passwordCopy.mismatch)
  expect(request).not.toHaveBeenCalled()

  await userEvent.clear(confirm)
  await userEvent.type(confirm, 'test-new')
  await userEvent.click(submit)
  expect(submit).toBeDisabled()
  expect(current).toBeDisabled()
  fireEvent.submit(submit.closest('form')!)
  expect(request).toHaveBeenCalledTimes(1)
  complete(Response.json({ error: { code: ERROR_CODE.badRequest, message: serverError } }, { status: 400 }))
  expect(await dialog.findByRole('alert')).toHaveTextContent(serverError)

  await userEvent.click(submit)
  expect(request).toHaveBeenLastCalledWith(HTTP_METHOD.post, {
    current_password: 'test-old', new_password: 'test-new', confirm_password: 'test-new',
  })
  complete(Response.json({ data: { message: serverSuccess } }))
  expect(await screen.findByText(`${serverSuccess} ${passwordCopy.signInAgain}`)).toBeVisible()
  expect(window.location.pathname).toBe(ROUTE_PATH.login)
  expect(localStorage.getItem(STORAGE_KEY.token)).toBeNull()
  expect(store.getState().auth.token).toBeNull()
  expect(screen.queryByRole('dialog')).toBeNull()
})
