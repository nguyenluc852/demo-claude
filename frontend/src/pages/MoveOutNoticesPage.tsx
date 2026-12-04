import { MoveOutNoticeManager } from '../components/organisms'
import { PageTemplate } from '../components/templates'
import { STRINGS } from '../constants'

export function MoveOutNoticesPage() {
  return (
    <PageTemplate title={STRINGS.nav.moveOut}>
      <MoveOutNoticeManager />
    </PageTemplate>
  )
}
