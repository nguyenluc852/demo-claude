import { useEffect } from 'react'

import { NOTICE_STATUS, SLICE, STATUS, STRINGS } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { fetchMoveOutNotices, markNoticeSeen } from '../../store/slices/moveOutNoticesSlice'
import { formatDate } from '../../utils/format'
import { noticeStatusLabel, noticeStatusTone } from '../../utils/labels'
import { Button, Spinner } from '../atoms'
import { EmptyState, Notice, StatusBadge } from '../molecules'

/** Staff view of the notices tenants have given, newest work first. */
export function MoveOutNoticeManager() {
  const dispatch = useAppDispatch()
  const { entities, status, pendingIds, error } = useAppSelector(
    (state) => state[SLICE.moveOutNotices],
  )
  /* Switching building reloads this list: the dependency below is what makes it. */
  const buildingId = useAppSelector((state) => state[SLICE.buildings].selectedId)
  const buildings = useAppSelector((state) => state[SLICE.buildings].entities)

  useEffect(() => {
    void dispatch(fetchMoveOutNotices())
  }, [dispatch, buildingId])

  return (
    <section className="card">
      <div className="section-head">
        <h2>{STRINGS.moveOut.adminHeading}</h2>
      </div>

      {error ? <Notice message={error} tone="danger" /> : null}
      {status === STATUS.loading && entities.length === 0 ? (
        <Spinner label={STRINGS.common.loading} />
      ) : null}

      {status === STATUS.succeeded && entities.length === 0 ? (
        <EmptyState message={STRINGS.moveOut.empty} />
      ) : (
        <div className="table-scroll table-cards">
          <table>
            <thead>
              <tr>
                <th>{STRINGS.moveOut.buildingColumn}</th>
                <th>{STRINGS.moveOut.roomLabel}</th>
                <th>{STRINGS.moveOut.tenantLabel}</th>
                <th>{STRINGS.moveOut.phoneLabel}</th>
                <th>{STRINGS.moveOut.dateColumn}</th>
                <th>{STRINGS.moveOut.reasonColumn}</th>
                <th>{STRINGS.moveOut.receivedLabel}</th>
                <th>{STRINGS.moveOut.statusLabel}</th>
                <th>{STRINGS.common.actions}</th>
              </tr>
            </thead>
            <tbody>
              {entities.map((notice) => {
                const pending = pendingIds.includes(notice.id)
                return (
                  <tr key={notice.id}>
                    <td data-label={STRINGS.moveOut.buildingColumn}>
                      {buildings.find((b) => b.id === notice.building_id)?.name ??
                        STRINGS.common.unknown}
                    </td>
                    <td data-label={STRINGS.moveOut.roomLabel}>
                      <strong className="num">{notice.room_number}</strong>
                    </td>
                    <td data-label={STRINGS.moveOut.tenantLabel}>{notice.tenant_name}</td>
                    <td className="num" data-label={STRINGS.moveOut.phoneLabel}>
                      {notice.tenant_phone}
                    </td>
                    <td className="num" data-label={STRINGS.moveOut.dateColumn}>
                      <div className="toolbar">
                        <span>{formatDate(notice.move_out_date)}</span>
                        {notice.short_notice ? (
                          <StatusBadge label={STRINGS.moveOut.shortNotice} tone="warning" />
                        ) : null}
                      </div>
                    </td>
                    <td data-label={STRINGS.moveOut.reasonColumn}>
                      {notice.reason ?? STRINGS.common.unknown}
                    </td>
                    <td className="num" data-label={STRINGS.moveOut.receivedLabel}>
                      {formatDate(notice.updated_at)}
                    </td>
                    <td data-label={STRINGS.moveOut.statusLabel}>
                      <StatusBadge
                        label={noticeStatusLabel(notice.status)}
                        tone={noticeStatusTone(notice.status)}
                      />
                    </td>
                    <td>
                      <div className="row-actions">
                        {notice.status === NOTICE_STATUS.seen ? null : (
                          <Button
                            size="sm"
                            variant="secondary"
                            loading={pending}
                            loadingLabel={STRINGS.moveOut.marking}
                            onClick={() => void dispatch(markNoticeSeen(notice.id))}
                          >
                            {STRINGS.moveOut.markSeen}
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
