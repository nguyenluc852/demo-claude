import { HealthBanner, RevenueChart, RoomBoard, SummaryCards } from '../components/organisms'
import { CreateManagerDialog } from '../components/organisms/CreateManagerDialog'
import { PageTemplate } from '../components/templates'
import { STRINGS } from '../constants'

export function DashboardPage() {
  return (
    <PageTemplate
      title={STRINGS.dashboard.heading}
      subtitle={STRINGS.dashboard.subtitle}
      status={<HealthBanner />}
    >
      <div className="stack">
        <CreateManagerDialog />
        <SummaryCards />
        <RoomBoard />
        <RevenueChart />
      </div>
    </PageTemplate>
  )
}
