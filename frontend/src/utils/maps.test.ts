import { describe, expect, it } from 'vitest'

import { MAPS_EMBED_BASE, MAPS_SEARCH_BASE } from '../constants'
import { mapsEmbedUrl, mapsSearchUrl } from './maps'

const ADDRESS = 'Ngõ 8/75 Phú Đô, Từ Liêm, Hà Nội'

describe('maps urls', () => {
  it('encodes the address into the embed url', () => {
    const url = mapsEmbedUrl(ADDRESS)
    expect(url.startsWith(MAPS_EMBED_BASE)).toBe(true)
    expect(url).toContain(encodeURIComponent(ADDRESS))
    const tail = url.slice(MAPS_EMBED_BASE.length)
    expect(tail).not.toMatch(/[ ,/]/)
  })

  it('encodes the address into the search url', () => {
    const url = mapsSearchUrl(ADDRESS)
    expect(url.startsWith(MAPS_SEARCH_BASE)).toBe(true)
    expect(url).toContain(encodeURIComponent(ADDRESS))
    expect(url.slice(MAPS_SEARCH_BASE.length)).not.toMatch(/[ ,/]/)
  })
})
