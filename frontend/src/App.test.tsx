import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import App from './App'
import { API_ROUTES, BUILDING_ACCESS, ROUTE_PATH, STRINGS, USER_ROLE } from './constants'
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
