import { STRINGS } from '../../constants'
import { mapsEmbedUrl, mapsSearchUrl } from '../../utils/maps'

interface MapEmbedProps {
  address: string
}

export function MapEmbed({ address }: MapEmbedProps) {
  return (
    <div className="map-embed">
      <iframe
        title={STRINGS.home.mapTitle}
        src={mapsEmbedUrl(address)}
        loading="lazy"
        referrerPolicy="no-referrer-when-downgrade"
      />
      <a href={mapsSearchUrl(address)} target="_blank" rel="noopener noreferrer">
        {STRINGS.home.mapOpenLink}
      </a>
    </div>
  )
}
