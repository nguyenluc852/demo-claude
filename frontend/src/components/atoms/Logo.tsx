import logoUrl from '../../assets/logo.png'
import { STRINGS } from '../../constants'

/**
 * The brand image. Imported from `src/assets` rather than linked from `public/`
 * so the bundler serves it with a hashed name: no path to get wrong behind a
 * proxy, and the same file in dev, Docker and production.
 */
export function Logo() {
  return <img className="brand-logo" src={logoUrl} alt={STRINGS.app.logoAlt} />
}
