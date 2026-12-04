import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { STRINGS } from '../../constants'
import { mapsEmbedUrl, mapsSearchUrl } from '../../utils/maps'
import { MapEmbed } from './MapEmbed'

const ADDRESS = 'Ngõ 8/75 Phú Đô, Từ Liêm, Hà Nội'

describe('MapEmbed', () => {
  it('embeds the map lazily for the given address', () => {
    render(<MapEmbed address={ADDRESS} />)
    const frame = screen.getByTitle(STRINGS.home.mapTitle)
    expect(frame).toHaveAttribute('src', mapsEmbedUrl(ADDRESS))
    expect(frame).toHaveAttribute('loading', 'lazy')
  })

  it('links out to Google Maps in a new tab without leaking the opener', () => {
    render(<MapEmbed address={ADDRESS} />)
    const link = screen.getByRole('link', { name: STRINGS.home.mapOpenLink })
    expect(link).toHaveAttribute('href', mapsSearchUrl(ADDRESS))
    expect(link).toHaveAttribute('target', '_blank')
    expect(link.getAttribute('rel')).toContain('noopener')
  })
})
