import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { STRINGS } from '../../constants'
import { AmenitiesSection } from './AmenitiesSection'

describe('AmenitiesSection', () => {
  it('lists the elevator among the extras', () => {
    render(<AmenitiesSection />)
    expect(screen.getByText(STRINGS.home.extraElevator)).toBeInTheDocument()
  })
})
