import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { STRINGS, ZALO_URL } from '../../constants'
import { ZaloButton } from './ZaloButton'

describe('ZaloButton', () => {
  it('links to the advisor Zalo chat', () => {
    render(<ZaloButton />)
    const link = screen.getByRole('link', { name: STRINGS.home.zaloAria })
    expect(link).toHaveAttribute('href', ZALO_URL)
  })

  it('opens in a new tab without leaking the opener', () => {
    render(<ZaloButton />)
    const link = screen.getByRole('link', { name: STRINGS.home.zaloAria })
    expect(link).toHaveAttribute('target', '_blank')
    expect(link.getAttribute('rel')).toContain('noopener')
  })

  it('keeps the visible label inside the accessible name', () => {
    render(<ZaloButton />)
    const link = screen.getByRole('link', { name: STRINGS.home.zaloAria })
    expect(link.getAttribute('aria-label')).toContain(STRINGS.home.zaloLabel)
  })

  it('shows the visible label', () => {
    render(<ZaloButton />)
    expect(screen.getByText(STRINGS.home.zaloLabel)).toBeInTheDocument()
  })
})
