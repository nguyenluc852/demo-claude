import type { ReactNode } from 'react'

interface SiteLayoutProps {
  header: ReactNode
  children: ReactNode
  footer: ReactNode
  /** Fixed-position extras (e.g. the Zalo shortcut). Only pages that opt in get them. */
  floating?: ReactNode
}

/** Marketing shell: sticky header, full-bleed sections, footer. */
export function SiteLayout({ header, children, footer, floating }: SiteLayoutProps) {
  return (
    <div className={floating ? 'site site-has-floating' : 'site'}>
      {header}
      <main>{children}</main>
      {footer}
      {floating}
    </div>
  )
}
