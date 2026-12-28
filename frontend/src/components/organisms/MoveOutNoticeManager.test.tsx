import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { API_ROUTES, BUILDING_ACCESS, USER_ROLE, NOTICE_STATUS, QUERY_PARAM, SLICE, STRINGS } from '../../constants'
import { fetchBuildings, selectBuilding } from '../../store/slices/buildingsSlice'
import { admin, staffStore, renderWithStore, stubMemoryStorage } from '../../test/utils'
import type { MoveOutNotice } from '../../types/models'
import { MoveOutNoticeManager } from './MoveOutNoticeManager'

afterEach(() => vi.unstubAllGlobals())

const first: MoveOutNotice = {
  id: 'notice-1',
  contract_id: 'contract-1',
  room_number: '301',
  building_id: 'b1',
  tenant_name: 'Nguyen Van A',
  tenant_phone: '0900000001',
  move_out_date: '2099-01-15T00:00:00',
  reason: null,
  status: NOTICE_STATUS.new,
  short_notice: true,
  created_at: '2026-12-01T00:00:00',
  updated_at: '2026-12-01T00:00:00',
}

const second: MoveOutNotice = {
  ...first,
  id: 'notice-2',
  contract_id: 'contract-2',
  room_number: '302',
  tenant_name: 'Nguyen Van B',
  short_notice: false,
}

function stub(list: MoveOutNotice[], patch?: Promise<void>) {
  const urls: string[] = []
  const patches: unknown[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((input: string, init?: RequestInit) => {
      if (init?.method === 'PATCH') {
        const body = JSON.parse(String(init.body))
        patches.push(body)
        const done = () => Response.json({ data: { ...first, ...body } })
        return patch ? patch.then(done) : Promise.resolve(done())
      }
      urls.push(input)
      return Promise.resolve(
        Response.json({ data: list, meta: { page: 1, size: list.length, total: list.length } }),
      )
    }),
  )
  return { urls, patches }
}

function rowOf(name: string) {
  return within(screen.getByText(name).closest('tr') as HTMLElement)
}

describe('MoveOutNoticeManager', () => {
  it('gives every data cell a data-label that matches its column header', async () => {
    stub([first])
    renderWithStore(<MoveOutNoticeManager />, staffStore())
    await screen.findByText(first.tenant_name)

    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
    const cells = Array.from(
      (screen.getByText(first.tenant_name).closest('tr') as HTMLElement).querySelectorAll('td'),
    )
    const labelled = cells.map((cell) => cell.getAttribute('data-label'))
    // The action cell is the one deliberately unlabelled.
    expect(labelled.slice(0, -1)).toEqual(headers.slice(0, -1))
    expect(labelled.at(-1)).toBeNull()
  })

  it('names the building of each notice, or falls back when it is unknown', async () => {
    stub([first, { ...second, building_id: 'gone' }])
    const store = staffStore()
    store.dispatch(
      fetchBuildings.fulfilled(
        [{ id: 'b1', name: 'Toa A', address: null, created_at: '2026-01-01T00:00:00' }],
        '',
        undefined,
      ),
    )
    renderWithStore(<MoveOutNoticeManager />, store)
    await screen.findByText(first.tenant_name)

    expect(rowOf(first.tenant_name).getByText('Toa A')).toBeInTheDocument()
    const orphan = screen.getByText(second.tenant_name).closest('tr') as HTMLElement
    expect(orphan.querySelector(`[data-label="${STRINGS.moveOut.buildingColumn}"]`)).toHaveTextContent(
      STRINGS.common.unknown,
    )
  })

  it('flags only the short-notice row', async () => {
    stub([first, second])
    renderWithStore(<MoveOutNoticeManager />, staffStore())
    await screen.findByText(first.tenant_name)

    expect(rowOf(first.tenant_name).getByText(STRINGS.moveOut.shortNotice)).toBeInTheDocument()
    expect(rowOf(second.tenant_name).queryByText(STRINGS.moveOut.shortNotice)).toBeNull()
  })

  it('marks a notice seen with a PATCH and locks only that row while it is in flight', async () => {
    let release = () => {}
    const hold = new Promise<void>((resolve) => {
      release = resolve
    })
    const { patches } = stub([first, second], hold)
    renderWithStore(<MoveOutNoticeManager />, staffStore())
    await screen.findByText(first.tenant_name)

    await userEvent.click(rowOf(first.tenant_name).getByRole('button', { name: STRINGS.moveOut.markSeen }))

    await waitFor(() =>
      expect(rowOf(first.tenant_name).getByRole('button', { name: STRINGS.moveOut.marking })).toBeDisabled(),
    )
    expect(rowOf(second.tenant_name).getByRole('button', { name: STRINGS.moveOut.markSeen })).toBeEnabled()
    expect(patches).toEqual([{ status: NOTICE_STATUS.seen }])

    release()
    await waitFor(() =>
      expect(
        rowOf(first.tenant_name).queryByRole('button', { name: STRINGS.moveOut.marking }),
      ).toBeNull(),
    )
  })

  it('shows the empty state when there are no notices', async () => {
    stub([])
    renderWithStore(<MoveOutNoticeManager />, staffStore())

    expect(await screen.findByText(STRINGS.moveOut.empty)).toBeInTheDocument()
  })

  it('reloads with the building filter when another building is picked', async () => {
    stubMemoryStorage()
    const { urls } = stub([first])
    const store = staffStore()
    renderWithStore(<MoveOutNoticeManager />, store)
    await screen.findByText(first.tenant_name)
    expect(urls.at(-1)).toBe(API_ROUTES.moveOutNotices.replace(/^/, '/api/v1'))

    store.dispatch(selectBuilding('b2'))

    await waitFor(() =>
      expect(urls.at(-1)).toContain(`${QUERY_PARAM.buildingId}=b2`),
    )
    expect(store.getState()[SLICE.buildings].selectedId).toBe('b2')
  })
})

it('allows marking only notices from an editable building', async () => {
  stub([first, { ...second, building_id: 'b2' }])
  const store = staffStore({
    ...admin, role: USER_ROLE.manager, building_access: [
      { building_id: first.building_id, access: BUILDING_ACCESS.view },
      { building_id: 'b2', access: BUILDING_ACCESS.edit },
    ],
  })
  renderWithStore(<MoveOutNoticeManager />, store)
  await screen.findByText(first.tenant_name)
  expect(rowOf(first.tenant_name).queryByRole('button')).toBeNull()
  expect(rowOf(second.tenant_name).getByRole('button')).toBeEnabled()
})
