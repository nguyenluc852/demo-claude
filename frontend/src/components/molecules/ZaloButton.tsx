import { STRINGS, ZALO_URL } from '../../constants'
import { Icon } from '../atoms'

export function ZaloButton({ phone }: { phone?: string | null }) {
  const digits = phone?.replace(/\D/g, '')
  const href = digits ? `https://zalo.me/${digits}` : ZALO_URL
  return (
    <a
      className="zalo-fab"
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={STRINGS.home.zaloAria}
    >
      <Icon name="chat" />
      <span>{STRINGS.home.zaloLabel}</span>
    </a>
  )
}
