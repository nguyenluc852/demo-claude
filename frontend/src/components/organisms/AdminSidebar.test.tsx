import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { API_ROUTES, BUILDING_ACCESS, QUERY_PARAM, ROUTE_PATH, STRINGS, USER_ROLE } from '../../constants'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { fetchMe } from '../../store/slices/authSlice'
import { makeStore, renderWithStore, stubMemoryStorage } from '../../test/utils'
import type { User } from '../../types/models'
import { AdminSidebar } from './AdminSidebar'
import { RoomManager } from './RoomManager'

function makeUser(role: string): User {
  return {
    id: 'user-1',
    username: 'operator',
    email: 'operator@example.com',
    role,
    building_access: BUILDINGS.map((b) => ({ building_id: b.id, access: BUILDING_ACCESS.view })),
    email_verified: true,
    phone: null,
    contract_id: null,
    created_at: '2026-01-01T00:00:00',
  }
}

const BUILDINGS = [
  { id: 'b1', name: 'Toa A', address: null, created_at: '2026-01-01T00:00:00' },
  { id: 'b2', name: 'Toa B', address: null, created_at: '2026-01-01T00:00:00' },
]

/** Records room requests after the shell has loaded buildings. */
function stubFetch() {
  const fetchMock = vi.fn(async (_url: string) => ({
    ok: true,
    status: 200,
    json: async () => ({ data: [], meta: { page: 1, size: 200, total: 2 } }),
  }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

beforeEach(() => {
  stubMemoryStorage()
  stubFetch()
})

afterEach(() => {
  vi.unstubAllGlobals()
})

/**
 * The slice has no plain setter for the signed-in user, so the session is
 * seeded through the same action `fetchMe` dispatches on a page reload.
 */
function renderSidebar(role: string = USER_ROLE.admin) {
  const store = makeStore()
  store.dispatch(fetchMe.fulfilled(makeUser(role), '', undefined))
  store.dispatch(fetchBuildings.fulfilled(BUILDINGS, ''))
  return renderWithStore(<AdminSidebar />, store, { initialEntries: [ROUTE_PATH.admin] })
}

/** The open/closed state lives on the aside, which CSS reads below 860px. */
function sidebar(): HTMLElement {
  return document.querySelector('.admin-sidebar') as HTMLElement
}

function toggle() {
  return screen.getByRole('button', { name: STRINGS.nav.menu })
}

/*
 * jsdom does not evaluate media queries, so nothing here can assert that the
 * nav is actually hidden on a phone — only the attributes and the DOM the CSS
 * keys off are testable.
 */
describe('AdminSidebar menu toggle', () => {
  it('starts closed', () => {
    renderSidebar()

    expect(sidebar()).toHaveAttribute('data-menu-open', String(false))
    expect(toggle()).toHaveAttribute('aria-expanded', String(false))
  })

  it('opens the nav when the menu button is pressed', async () => {
    renderSidebar()

    await userEvent.click(toggle())

    expect(sidebar()).toHaveAttribute('data-menu-open', String(true))
    expect(toggle()).toHaveAttribute('aria-expanded', String(true))
  })

  it('closes again on a second press rather than only ever opening', async () => {
    renderSidebar()

    await userEvent.click(toggle())
    await userEvent.click(toggle())

    expect(sidebar()).toHaveAttribute('data-menu-open', String(false))
    expect(toggle()).toHaveAttribute('aria-expanded', String(false))
  })

  it('closes when a navigation link is followed, so the panel stops covering the page', async () => {
    renderSidebar()

    await userEvent.click(toggle())
    await userEvent.click(screen.getByRole('link', { name: STRINGS.nav.rooms }))

    expect(sidebar()).toHaveAttribute('data-menu-open', String(false))
    expect(toggle()).toHaveAttribute('aria-expanded', String(false))
  })

  it('points the toggle at the nav it controls', () => {
    renderSidebar()

    const controls = toggle().getAttribute('aria-controls')
    expect(controls).toBeTruthy()
    expect(screen.getByRole('navigation')).toHaveAttribute('id', controls as string)
  })
})

describe('AdminSidebar move-out link', () => {
  it.each([USER_ROLE.admin, USER_ROLE.manager])('links staff (%s) to the notices page', (role) => {
    renderSidebar(role)

    expect(screen.getByRole('link', { name: STRINGS.nav.moveOut })).toHaveAttribute(
      'href',
      ROUTE_PATH.adminMoveOut,
    )
  })
})

describe('AdminSidebar role visibility', () => {
  it('offers account administration to an admin', () => {
    renderSidebar(USER_ROLE.admin)

    expect(screen.getByRole('link', { name: STRINGS.nav.users })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: STRINGS.nav.buildings })).toBeInTheDocument()
  })

  it('hides account administration from a manager', () => {
    renderSidebar(USER_ROLE.manager)

    expect(screen.getByRole('link', { name: STRINGS.nav.users })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: STRINGS.nav.buildings })).toBeNull()
    // The rest of the rail is still there, so the absence is scoped.
    expect(screen.getByRole('link', { name: STRINGS.nav.rooms })).toBeInTheDocument()
  })
})

describe('AdminSidebar building switcher', () => {
  it('loads the buildings into the switcher', async () => {
    renderSidebar()

    expect(await screen.findByRole('option', { name: BUILDINGS[0].name })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: STRINGS.buildings.all })).toBeInTheDocument()
  })

  it('reloads the list on screen with the new building when it is switched', async () => {
    const fetchMock = stubFetch()
    const store = makeStore()
    store.dispatch(fetchMe.fulfilled(makeUser(USER_ROLE.admin), '', undefined))
    store.dispatch(fetchBuildings.fulfilled(BUILDINGS, ''))
    renderWithStore(
      <>
        <AdminSidebar />
        <RoomManager />
      </>,
      store,
      { initialEntries: [ROUTE_PATH.adminRooms] },
    )
    await screen.findByRole('option', { name: BUILDINGS[1].name })
    const urls = () => fetchMock.mock.calls.map(([url]) => url)
    expect(urls().some((url) => url.includes(QUERY_PARAM.buildingId))).toBe(false)

    await userEvent.selectOptions(
      screen.getByLabelText(STRINGS.buildings.switcherLabel),
      BUILDINGS[1].id,
    )

    await waitFor(() =>
      expect(
        urls().some(
          (url) =>
            url.includes(API_ROUTES.rooms) &&
            url.includes(`${QUERY_PARAM.buildingId}=${BUILDINGS[1].id}`),
        ),
      ).toBe(true),
    )
  })
})

describe('manager building scope', () => {
  const all = [...BUILDINGS, { ...BUILDINGS[0], id: 'b3', name: 'Toa C' }]

  it.each([0, 1, 2, 3])('gates navigation and the switcher for %i buildings', async (count) => {
    const fetchMock = stubFetch()
    const store = makeStore()
    const user = makeUser(USER_ROLE.manager)
    user.building_access = all.slice(0, count).map((b) => ({
      building_id: b.id, access: BUILDING_ACCESS.view,
    }))
    store.dispatch(fetchMe.fulfilled(user, '', undefined))
    store.dispatch(fetchBuildings.fulfilled(all, ''))
    renderWithStore(
      <>
        <AdminSidebar />
        {count > 0 && <RoomManager />}
      </>,
      store,
      { initialEntries: [ROUTE_PATH.admin] },
    )
    expect(!!screen.queryByRole('link', { name: STRINGS.nav.rooms })).toBe(count > 0)
    expect(!!screen.queryByRole('button', { name: STRINGS.nav.menu })).toBe(count > 0)
    if (!count) expect(sidebar()).toHaveAttribute('data-menu-open', String(true))
    expect(screen.queryByRole('button', { name: STRINGS.room.addAction })).toBeNull()
    expect(store.getState().buildings.selectedId).toBe(count === 1 ? all[0].id : null)
    if (count === 3) {
      expect(screen.getAllByRole('option')).toHaveLength(4)
      expect(screen.getByRole('option', { name: STRINGS.buildings.all })).toBeInTheDocument()
      for (const b of all) expect(screen.getByRole('option', { name: b.name })).toBeInTheDocument()
    } else {
      expect(screen.queryByLabelText(STRINGS.buildings.switcherLabel)).toBeNull()
    }
    if (count) {
      await screen.findByText(STRINGS.room.empty)
      const [url] = fetchMock.mock.calls[0]
      expect(url.includes(QUERY_PARAM.buildingId)).toBe(count === 1)
    }
  })
})
