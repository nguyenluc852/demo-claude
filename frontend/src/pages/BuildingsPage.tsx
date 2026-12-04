import { BuildingManager } from '../components/organisms'
import { PageTemplate } from '../components/templates'
import { STRINGS } from '../constants'

export function BuildingsPage() {
  return (
    <PageTemplate title={STRINGS.nav.buildings}>
      <BuildingManager />
    </PageTemplate>
  )
}
