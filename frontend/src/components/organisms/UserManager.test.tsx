import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { API_ROUTES, BUILDING_ACCESS, HTTP_METHOD, STRINGS, USER_ROLE } from '../../constants'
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

function mount() {
  const store = makeStore()
  store.dispatch(login.fulfilled(session, '', input))
  store.dispatch(fetchBuildings.fulfilled(buildings, ''))
  renderWithStore(<UserManager />, store)
  return store
}

async function create() {
  await userEvent.type(screen.getByLabelText(STRINGS.auth.usernameLabel), input.username)
  await userEvent.type(screen.getByLabelText(STRINGS.auth.emailLabel), input.email)
  await userEvent.type(screen.getByLabelText(STRINGS.auth.passwordLabel), input.password)
  await userEvent.click(screen.getByRole('button', { name: STRINGS.user.createManager }))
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
    return Response.json({ data: lists === 1 ? [] : [manager] })
  }))
  const store = mount()
  await create()
  expect(screen.getByRole('button', { name: STRINGS.common.saving })).toBeDisabled()
  release()
  await userEvent.click(await screen.findByRole('button', { name: STRINGS.user.reload }))
  await screen.findByText(manager.username)
  expect(screen.getByLabelText(STRINGS.auth.passwordLabel)).toHaveValue('')
  expect(posts).toEqual([input])
  expect(store.getState().auth).toMatchObject({ user: admin, token: session.access_token })
})

it('shows duplicate-account errors and keeps the admin session', async () => {
  const message = 'duplicate'
  vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) =>
    init.method === HTTP_METHOD.post
      ? Response.json({ error: { message } }, { status: 409 })
      : Response.json({ data: [] }),
  ))
  const store = mount()
  await create()
  expect(await screen.findByText(message)).toBeInTheDocument()
  expect(store.getState().auth.user).toEqual(admin)
})

it('saves the complete list once, revokes all with [], and rolls back failed edits', async () => {
  const patches: unknown[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    if (init.method !== HTTP_METHOD.patch) return Response.json({ data: [manager] })
    const body = JSON.parse(String(init.body))
    patches.push({ url, body })
    if (patches.length === 3) return Response.json({}, { status: 500 })
    return Response.json({ data: { ...manager, ...body } })
  }))
  mount()
  const a = await screen.findByLabelText(`${manager.username} · A`)
  const b = screen.getByLabelText(`${manager.username} · B`)
  async function save() {
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))
    await waitFor(() => expect(screen.queryByRole('button', { name: STRINGS.common.save })).toBeNull())
  }
  await userEvent.selectOptions(a, BUILDING_ACCESS.edit)
  await userEvent.selectOptions(b, BUILDING_ACCESS.view)
  await save()
  expect(patches).toEqual([{
    url: expect.stringContaining(API_ROUTES.userDetail(manager.id)),
    body: { building_access: [
      { building_id: 'A', access: BUILDING_ACCESS.edit },
      { building_id: 'B', access: BUILDING_ACCESS.view },
    ] },
  }])
  await userEvent.selectOptions(a, '')
  await userEvent.selectOptions(b, '')
  await save()
  expect(patches[1]).toMatchObject({ body: { building_access: [] } })
  await userEvent.selectOptions(a, BUILDING_ACCESS.view)
  await save()
  expect(await screen.findByText(STRINGS.errors.generic)).toBeInTheDocument()
  expect(a).toHaveValue('')
})
