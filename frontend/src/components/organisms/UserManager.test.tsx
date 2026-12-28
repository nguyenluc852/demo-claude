import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { API_ROUTES, BUILDING_ACCESS, HTTP_METHOD, PAGINATION, QUERY_PARAM, STRINGS, USER_ROLE } from '../../constants'
import { login } from '../../store/slices/authSlice'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { admin, makeStore, renderWithStore, stubMemoryStorage } from '../../test/utils'
import { UserManager } from './UserManager'

const manager = { ...admin, id: 'm', username: 'alice', role: USER_ROLE.manager }
const buildings = ['A', 'B'].map((id) => ({ id, name: id, address: null, created_at: admin.created_at }))
const input = { username: manager.username, email: 'alice@example.com', password: 'test-input' }
const session = { user: admin, access_token: 'test-admin', token_type: 'bearer' }

beforeEach(() => { stubMemoryStorage() })
afterEach(() => vi.unstubAllGlobals())

function usersPage(data: typeof admin[], page: number = PAGINATION.defaultPage, total = data.length) {
  return Response.json({ data, meta: { page, size: PAGINATION.defaultSize, total } })
}

function mount() {
  const store = makeStore()
  store.dispatch(login.fulfilled(session, '', input))
  store.dispatch(fetchBuildings.fulfilled(buildings, ''))
  renderWithStore(<UserManager />, store)
  return store
}

async function create() {
  expect(screen.queryByLabelText(STRINGS.auth.usernameLabel)).toBeNull()
  const trigger = screen.getByRole('button', { name: STRINGS.user.createManager })
  expect(trigger).toHaveAttribute('data-size', 'sm')
  await userEvent.click(trigger)
  const dialog = within(screen.getByRole('dialog', { name: STRINGS.user.createManager }))
  await userEvent.type(dialog.getByLabelText(STRINGS.auth.usernameLabel), input.username)
  await userEvent.type(dialog.getByLabelText(STRINGS.auth.emailLabel), input.email)
  await userEvent.type(dialog.getByLabelText(STRINGS.auth.passwordLabel), input.password)
  await userEvent.click(dialog.getByRole('button', { name: STRINGS.user.createManager }))
}

it('locks creation, clears the password, and retries a failed list refresh without another POST', async () => {
  let release!: () => void
  const pending = new Promise<void>((resolve) => { release = resolve })
  const posts: unknown[] = []
  let lists = 0
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    if (init.method === HTTP_METHOD.post && url.endsWith(API_ROUTES.users)) {
      posts.push(JSON.parse(String(init.body)))
      await pending
      return Response.json({ data: manager }, { status: 201 })
    }
    lists++
    if (lists === 2) return Response.json({}, { status: 500 })
    return usersPage(lists === 1 ? [] : [manager])
  }))
  const store = mount()
  await create()
  expect(screen.getByRole('button', { name: STRINGS.common.saving })).toBeDisabled()
  release()
  await userEvent.click(await screen.findByRole('button', { name: STRINGS.user.reload }))
  await screen.findByText(manager.username)
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByText(STRINGS.user.managerCreated)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: STRINGS.user.createManager }))
  expect(screen.getByLabelText(STRINGS.auth.passwordLabel)).toHaveValue('')
  expect(posts).toEqual([input])
  expect(store.getState().auth).toMatchObject({ user: admin, token: session.access_token })
})

it('shows duplicate-account errors and keeps the admin session', async () => {
  const message = 'duplicate'
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) =>
    init.method === HTTP_METHOD.post
      ? Response.json({ error: { message } }, { status: 409 })
      : usersPage([]),
  ))
  const store = mount()
  await create()
  expect(await screen.findByText(message)).toBeInTheDocument()
  expect(store.getState().auth.user).toEqual(admin)
})

it('assigns multiple buildings with edit access and can revoke them', async () => {
  const patches: unknown[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    if (init.method !== HTTP_METHOD.patch) return usersPage([manager])
    const body = JSON.parse(String(init.body))
    patches.push({ url, body })
    if (patches.length === 4) return Response.json({}, { status: 500 })
    return Response.json({ data: { ...manager, ...body } })
  }))
  mount()
  const a = await screen.findByLabelText(`${manager.username} · A`)
  const b = screen.getByLabelText(`${manager.username} · B`)
  async function save() {
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))
    await waitFor(() => expect(screen.queryByRole('button', { name: STRINGS.common.save })).toBeNull())
  }
  await userEvent.click(a)
  await save()
  await userEvent.click(b)
  await save()
  await userEvent.click(a)
  await userEvent.click(b)
  await save()
  expect(patches).toEqual([
    { url: expect.stringContaining(API_ROUTES.userDetail(manager.id)),
      body: { building_access: [{ building_id: 'A', access: BUILDING_ACCESS.edit }] } },
    { url: expect.stringContaining(API_ROUTES.userDetail(manager.id)),
      body: { building_access: [
        { building_id: 'A', access: BUILDING_ACCESS.edit },
        { building_id: 'B', access: BUILDING_ACCESS.edit },
      ] } },
    { url: expect.stringContaining(API_ROUTES.userDetail(manager.id)), body: { building_access: [] } },
  ])
  await userEvent.click(a)
  await save()
  expect(await screen.findByText(STRINGS.errors.generic)).toBeInTheDocument()
  expect(a).not.toBeChecked()
})

it('can grant access to a manager beyond the first account page', async () => {
  const firstPage = Array.from({ length: PAGINATION.defaultSize }, (_, index) => ({
    ...admin, id: `newer-${index}`, username: `newer-${index}`,
  }))
  const grant = { building_id: 'A', access: BUILDING_ACCESS.edit }
  const patch = vi.fn()
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    if (init.method === HTTP_METHOD.patch) {
      patch(url, JSON.parse(String(init.body)))
      return Response.json({ data: { ...manager, building_access: [grant] } })
    }
    const page = Number(new URL(url, window.location.origin).searchParams.get(QUERY_PARAM.page)
      ?? PAGINATION.defaultPage)
    return usersPage(page === 1 ? firstPage : [manager], page, firstPage.length + 1)
  }))
  mount()
  expect(await screen.findByText(firstPage[0].username)).toBeInTheDocument()
  expect(screen.queryByText(manager.username)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: STRINGS.user.nextPage }))
  const access = await screen.findByLabelText(`${manager.username} · A`)
  expect(screen.getByRole('button', { name: STRINGS.user.nextPage })).toBeDisabled()
  await userEvent.click(access)
  await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))
  await waitFor(() => expect(access).toBeChecked())
  expect(patch).toHaveBeenCalledWith(expect.stringContaining(API_ROUTES.userDetail(manager.id)), {
    building_access: [grant],
  })
  await userEvent.click(screen.getByRole('button', { name: STRINGS.user.previousPage }))
  expect(await screen.findByText(firstPage[0].username)).toBeInTheDocument()
})

it.each([BUILDING_ACCESS.edit, BUILDING_ACCESS.view])(
  'shows tenant accounts and limits manager controls with %s access',
  async (access) => {
    const staff = {
      ...manager,
      building_access: [{ building_id: 'A', access }],
    }
    const tenant = {
      ...admin, id: 'tenant-a', username: 'tenant-a', role: USER_ROLE.tenant,
      building_id: 'A', email_verified: false,
    }
    const patch = vi.fn()
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => {
      if (init.method === HTTP_METHOD.patch) {
        patch(JSON.parse(String(init.body)))
        return Response.json({ data: { ...tenant, email_verified: true } })
      }
      return usersPage([tenant])
    }))
    const store = makeStore()
    store.dispatch(login.fulfilled({ ...session, user: staff }, '', input))
    store.dispatch(fetchBuildings.fulfilled(buildings, ''))
    renderWithStore(<UserManager />, store)
    const row = within((await screen.findByText(tenant.username)).closest('tr')!)
    expect(row.getByText('A')).toBeInTheDocument()
    expect(row.queryByRole('combobox')).toBeNull()
    expect(screen.queryByRole('button', { name: STRINGS.user.createManager })).toBeNull()

    if (access === BUILDING_ACCESS.view) {
      expect(row.queryByRole('button', { name: STRINGS.user.verifyTenant })).toBeNull()
      expect(row.queryByRole('button', { name: STRINGS.common.delete })).toBeNull()
    } else {
      await userEvent.click(row.getByRole('button', { name: STRINGS.user.verifyTenant }))
      expect(await row.findByRole('button', { name: STRINGS.user.unverifyTenant })).toBeEnabled()
      expect(patch).toHaveBeenCalledWith({ email_verified: true })
    }
  },
)
