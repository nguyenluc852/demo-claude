import { STRINGS, ZALO_URL } from '../../constants'
import { Icon } from '../atoms'

/** Floating shortcut to the advisor's Zalo chat. Pure props-free molecule: the
 * link comes from config, so it never touches the store. */
export function ZaloButton() {
  return (
    <a
      className="zalo-fab"
      href={ZALO_URL}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={STRINGS.home.zaloAria}
    >
      <Icon name="chat" />
      <span>{STRINGS.home.zaloLabel}</span>
    </a>
  )
}
