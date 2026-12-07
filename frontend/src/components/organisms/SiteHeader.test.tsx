import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { STRINGS } from '../../constants'
import { renderWithStore } from '../../test/utils'
import { SiteHeader } from './SiteHeader'

describe('SiteHeader', () => {
  it('shows the brand logo image, named for screen readers', () => {
    renderWithStore(<SiteHeader />, undefined, { initialEntries: ['/'] })

    const logo = screen.getByRole('img', { name: STRINGS.app.logoAlt })
    expect(logo).toHaveAttribute('src', expect.stringContaining('logo'))
  })
})
