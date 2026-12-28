import { HealthBanner, RevenueChart, RoomBoard, SummaryCards } from '../components/organisms'
import { ManagerForm } from '../components/organisms/ManagerForm'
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
        <SummaryCards />
        <ManagerForm />
        <RoomBoard />
        <RevenueChart />
      </div>
    </PageTemplate>
  )
}
