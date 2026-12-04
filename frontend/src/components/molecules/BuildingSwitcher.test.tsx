import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { STRINGS } from '../../constants'
import type { Building } from '../../types/models'
import { BuildingSwitcher } from './BuildingSwitcher'

const BUILDINGS: Building[] = [
  { id: 'b1', name: 'Toa A', address: null, created_at: '2026-01-01T00:00:00' },
  { id: 'b2', name: 'Toa B', address: null, created_at: '2026-01-01T00:00:00' },
]

describe('BuildingSwitcher', () => {
  it('offers "all buildings" plus one option per building', () => {
    render(<BuildingSwitcher buildings={BUILDINGS} value={null} onChange={() => {}} />)

    expect(screen.getByRole('option', { name: STRINGS.buildings.all })).toBeInTheDocument()
    for (const building of BUILDINGS) {
      expect(screen.getByRole('option', { name: building.name })).toBeInTheDocument()
    }
  })

  it('reports the chosen id, and null when "all" is chosen again', async () => {
    const onChange = vi.fn()
    render(<BuildingSwitcher buildings={BUILDINGS} value={null} onChange={onChange} />)
    const select = screen.getByLabelText(STRINGS.buildings.switcherLabel)

    await userEvent.selectOptions(select, 'b2')
    expect(onChange).toHaveBeenLastCalledWith('b2')

    await userEvent.selectOptions(select, STRINGS.buildings.all)
    expect(onChange).toHaveBeenLastCalledWith(null)
  })
})
