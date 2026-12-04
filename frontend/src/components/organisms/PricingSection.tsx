import { useEffect, useMemo } from 'react'

import { PRICING_ANCHOR, SERVICE_CATEGORY, SLICE, STATUS, STRINGS } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { fetchPublicServices } from '../../store/slices/publicSlice'
import type { PublicService } from '../../types/models'
import { formatMoney } from '../../utils/format'
import { serviceUnitLabel } from '../../utils/labels'
import { Spinner } from '../atoms'
import { EmptyState } from '../molecules'

export function PricingSection() {
  const dispatch = useAppDispatch()
  const { services, servicesStatus } = useAppSelector((state) => state[SLICE.publicSite])

  useEffect(() => {
    void dispatch(fetchPublicServices())
  }, [dispatch])

  // One table per building, in the order the API sends them (by building name).
  // Within a building, metered services (electricity, water) lead: they are the
  // ones a tenant's bill swings on.
  const groups = useMemo(() => {
    const byBuilding = new Map<string, PublicService[]>()
    for (const service of services) {
      byBuilding.set(service.building_name, [
        ...(byBuilding.get(service.building_name) ?? []),
        service,
      ])
    }
    return [...byBuilding].map(([building, rows]) => ({
      building,
      rows: [...rows].sort(
        (a, b) =>
          Number(b.category === SERVICE_CATEGORY.metered) -
          Number(a.category === SERVICE_CATEGORY.metered),
      ),
    }))
  }, [services])

  const settled = servicesStatus === STATUS.succeeded || servicesStatus === STATUS.failed

  return (
    <section className="site-section" id={PRICING_ANCHOR}>
      <div className="site-wrap">
        <h2>{STRINGS.home.pricingHeading}</h2>
        <p>{STRINGS.home.pricingBody}</p>

        {servicesStatus === STATUS.loading ? <Spinner label={STRINGS.common.loading} /> : null}
        {settled && groups.length === 0 ? <EmptyState message={STRINGS.home.pricingEmpty} /> : null}

        {groups.map(({ building, rows }) => (
          <div key={building} className="stack">
            <h3>{building}</h3>
            <div className="table-scroll table-cards">
              <table>
                <thead>
                  <tr>
                    <th>{STRINGS.home.pricingNameLabel}</th>
                    <th>{STRINGS.home.pricingPriceLabel}</th>
                    <th>{STRINGS.home.pricingUnitLabel}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((service) => (
                    <tr key={`${service.name}-${service.unit}`}>
                      <td data-label={STRINGS.home.pricingNameLabel}>{service.name}</td>
                      <td className="num" data-label={STRINGS.home.pricingPriceLabel}>
                        {formatMoney(service.unit_price)}
                      </td>
                      <td data-label={STRINGS.home.pricingUnitLabel}>
                        {serviceUnitLabel(service.unit)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
