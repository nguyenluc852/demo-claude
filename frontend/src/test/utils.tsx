import { render } from '@testing-library/react'
import { vi } from 'vitest'
import type { ReactElement, ReactNode } from 'react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'

import { USER_ROLE } from '../constants'
import { createAppStore } from '../store'
import { fetchMe } from '../store/slices/authSlice'
import type { User } from '../types/models'

export const makeStore = createAppStore

export const admin: User = {
  id: 'admin-1',
  username: 'operator',
  email: 'operator@example.com',
  role: USER_ROLE.admin,
  building_access: [],
  email_verified: true,
  phone: null,
  contract_id: null,
  created_at: '2026-01-01T00:00:00',
}

export function staffStore(user = admin) {
  const store = makeStore()
  store.dispatch(fetchMe.fulfilled(user, '', undefined))
  return store
}

interface RenderOptions {
  /** Wraps the tree in a `MemoryRouter` starting at these entries. Omitted means
   *  no router at all, which is what every non-routing component expects. */
  initialEntries?: string[]
}

export function renderWithStore(
  ui: ReactElement,
  store = makeStore(),
  options: RenderOptions = {},
) {
  const { initialEntries } = options

  function Wrapper({ children }: { children: ReactNode }) {
    const tree = initialEntries ? (
      <MemoryRouter initialEntries={initialEntries}>{children}</MemoryRouter>
    ) : (
      children
    )
    return <Provider store={store}>{tree}</Provider>
  }

  return { store, ...render(ui, { wrapper: Wrapper }) }
}

/**
 * Node 26 ships a half-working `localStorage` global that shadows jsdom's, so
 * tests that exercise persistence install a plain in-memory one.
 */
export function stubMemoryStorage(): Storage {
  const data = new Map<string, string>()
  const storage = {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => void data.set(key, value),
    removeItem: (key: string) => void data.delete(key),
    clear: () => data.clear(),
    key: (index: number) => [...data.keys()][index] ?? null,
    get length() {
      return data.size
    },
  } satisfies Storage
  vi.stubGlobal('localStorage', storage)
  return storage
}
