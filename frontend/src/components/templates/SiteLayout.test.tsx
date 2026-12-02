import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { SiteLayout } from './SiteLayout'

const FLOATING_ID = 'floating-slot'

describe('SiteLayout floating slot', () => {
  it('renders the floating content when a page passes it', () => {
    render(
      <SiteLayout header={<div />} footer={<div />} floating={<div data-testid={FLOATING_ID} />}>
        <p />
      </SiteLayout>,
    )
    expect(screen.getByTestId(FLOATING_ID)).toBeInTheDocument()
  })

  it('renders nothing extra when a page does not pass it', () => {
    render(
      <SiteLayout header={<div />} footer={<div />}>
        <p />
      </SiteLayout>,
    )
    expect(screen.queryByTestId(FLOATING_ID)).not.toBeInTheDocument()
  })
})
