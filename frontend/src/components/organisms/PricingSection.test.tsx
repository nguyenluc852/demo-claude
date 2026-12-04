import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { SERVICE_CATEGORY, SERVICE_UNIT, STRINGS } from '../../constants'
import { renderWithStore } from '../../test/utils'
import type { PublicService } from '../../types/models'
import { formatMoney } from '../../utils/format'
import { serviceUnitLabel } from '../../utils/labels'
import { PricingSection } from './PricingSection'

afterEach(() => vi.unstubAllGlobals())

const SERVICES: PublicService[] = [
  { building_name: 'Toa A', name: 'Internet', unit_price: 100000, unit: SERVICE_UNIT.perMonth, category: SERVICE_CATEGORY.fixed },
  { building_name: 'Toa A', name: 'Điện', unit_price: 3500, unit: SERVICE_UNIT.perKwh, category: SERVICE_CATEGORY.metered },
]

function stub(rows: PublicService[]) {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValue(
        Response.json({ data: rows, meta: { page: 1, size: 100, total: rows.length } }),
      ),
  )
}

describe('PricingSection', () => {
  it('shows each service with its price and unit, metered ones first', async () => {
    stub(SERVICES)
    renderWithStore(<PricingSection />)

    await waitFor(() => expect(screen.getByText('Điện')).toBeInTheDocument())
    const rows = screen.getAllByRole('row').slice(1)
    expect(rows).toHaveLength(2)
    expect(within(rows[0]).getByText('Điện')).toBeInTheDocument()
    // formatMoney emits a non-breaking space that getByText would normalise away.
    expect(rows[0].querySelector('td.num')?.textContent).toBe(formatMoney(3500))
    expect(within(rows[0]).getByText(serviceUnitLabel(SERVICE_UNIT.perKwh))).toBeInTheDocument()
    expect(within(rows[1]).getByText('Internet')).toBeInTheDocument()
  })

  it('labels every data cell with its column header', async () => {
    stub(SERVICES)
    renderWithStore(<PricingSection />)

    await waitFor(() => expect(screen.getByText('Điện')).toBeInTheDocument())
    const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
    const labels = within(screen.getAllByRole('row')[1])
      .getAllByRole('cell')
      .map((c) => c.getAttribute('data-label'))
    expect(labels).toEqual(headers)
  })

  it('shows the empty state, not an empty table, when nothing is on offer', async () => {
    stub([])
    renderWithStore(<PricingSection />)

    await waitFor(() => expect(screen.getByText(STRINGS.home.pricingEmpty)).toBeInTheDocument())
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('groups the prices under one heading per building', async () => {
    stub([
      { building_name: 'Toa A', name: 'Điện', unit_price: 3500, unit: SERVICE_UNIT.perKwh, category: SERVICE_CATEGORY.metered },
      { building_name: 'Toa B', name: 'Điện', unit_price: 4000, unit: SERVICE_UNIT.perKwh, category: SERVICE_CATEGORY.metered },
    ])
    renderWithStore(<PricingSection />)

    await screen.findByRole('heading', { name: 'Toa A' })
    expect(screen.getByRole('heading', { name: 'Toa B' })).toBeInTheDocument()
    expect(screen.getAllByRole('table')).toHaveLength(2)
    for (const table of screen.getAllByRole('table')) {
      const headers = within(table).getAllByRole('columnheader').map((h) => h.textContent)
      const labels = within(within(table).getAllByRole('row')[1])
        .getAllByRole('cell')
        .map((c) => c.getAttribute('data-label'))
      expect(labels).toEqual(headers)
    }
  })

  it('labels the electric vehicle fee with its own unit', async () => {
    stub([
      { building_name: 'Toa A', name: 'Phí xe điện', unit_price: 100000, unit: SERVICE_UNIT.perEv, category: SERVICE_CATEGORY.fixed },
    ])
    renderWithStore(<PricingSection />)

    expect(await screen.findByText(STRINGS.serviceUnit.perEv)).toBeInTheDocument()
  })
})
