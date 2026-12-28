import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { API_ROUTES, BUILDING_ACCESS, STRINGS, USER_ROLE } from '../../constants'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { fetchMe } from '../../store/slices/authSlice'
import { makeStore, renderWithStore } from '../../test/utils'
import type { Building, User } from '../../types/models'
import { BuildingManager } from './BuildingManager'

afterEach(() => vi.unstubAllGlobals())

const EXISTING: Building = {
  id: 'b1',
  name: 'Toa A',
  address: 'So 1',
  created_at: '2026-01-01T00:00:00',
}

function makeUser(role: string): User {
  return {
    id: 'user-1',
    username: 'operator',
    email: 'operator@example.com',
    role,
    building_access: role === USER_ROLE.manager
      ? [{ building_id: EXISTING.id, access: BUILDING_ACCESS.view }]
      : [],
    email_verified: true,
    phone: null,
    contract_id: null,
    created_at: '2026-01-01T00:00:00',
  }
}

/** Serves the list; a POST is held until `release` settles so its pending state can be seen. */
function stubApi(release?: Promise<void>) {
  const posts: Record<string, unknown>[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        const body = JSON.parse(String(init.body)) as Record<string, unknown>
        posts.push(body)
        const created = () =>
          Response.json({
            data: { id: 'b2', created_at: '2026-01-01T00:00:00', ...body },
          })
        return release ? release.then(created) : Promise.resolve(created())
      }
      if (input.includes(API_ROUTES.buildings)) {
        return Promise.resolve(
          Response.json({ data: [EXISTING], meta: { page: 1, size: 200, total: 1 } }),
        )
      }
      throw new Error(`Unexpected request: ${input}`)
    }),
  )
  return posts
}

async function renderAs(role: string) {
  const store = makeStore()
  store.dispatch(fetchMe.fulfilled(makeUser(role), '', undefined))
  await store.dispatch(fetchBuildings())
  renderWithStore(<BuildingManager />, store)
  await screen.findByText(EXISTING.name)
}

describe('BuildingManager', () => {
  it('posts the typed name and address when an admin adds a building', async () => {
    const posts = stubApi()
    await renderAs(USER_ROLE.admin)

    await userEvent.click(screen.getByRole('button', { name: STRINGS.buildings.addAction }))
    await userEvent.type(screen.getByLabelText(STRINGS.buildings.nameLabel), 'Toa B')
    await userEvent.type(screen.getByLabelText(STRINGS.buildings.addressLabel), 'So 2')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toEqual({ name: 'Toa B', address: 'So 2' })
    expect(await screen.findByText('Toa B')).toBeInTheDocument()
  })

  it('locks the save button while the building is being created', async () => {
    let release = () => {}
    stubApi(
      new Promise<void>((resolve) => {
        release = resolve
      }),
    )
    await renderAs(USER_ROLE.admin)

    await userEvent.click(screen.getByRole('button', { name: STRINGS.buildings.addAction }))
    await userEvent.type(screen.getByLabelText(STRINGS.buildings.nameLabel), 'Toa B')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.common.save }))

    const saving = await screen.findByRole('button', { name: STRINGS.common.saving })
    expect(saving).toBeDisabled()

    release()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('offers staff the list but no add, edit or delete', async () => {
    stubApi()
    await renderAs(USER_ROLE.manager)

    expect(screen.queryByRole('button', { name: STRINGS.buildings.addAction })).toBeNull()
    const row = screen.getByText(EXISTING.name).closest('tr') as HTMLElement
    expect(within(row).queryByRole('button')).toBeNull()
  })

  it('labels every data cell with its column header', async () => {
    stubApi()
    await renderAs(USER_ROLE.manager)

    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
    const labels = within(screen.getAllByRole('row')[1])
      .getAllByRole('cell')
      .map((c) => c.getAttribute('data-label'))
    expect(labels).toEqual(headers)
  })
})
