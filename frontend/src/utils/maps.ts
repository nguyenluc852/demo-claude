import { MAPS_EMBED_BASE, MAPS_SEARCH_BASE } from '../constants'

/** Key-less Google Maps iframe for a free-text address. */
export function mapsEmbedUrl(address: string): string {
  return `${MAPS_EMBED_BASE}${encodeURIComponent(address)}`
}

/** Opens the same address in the Maps app or site, with directions one tap away. */
export function mapsSearchUrl(address: string): string {
  return `${MAPS_SEARCH_BASE}${encodeURIComponent(address)}`
}
