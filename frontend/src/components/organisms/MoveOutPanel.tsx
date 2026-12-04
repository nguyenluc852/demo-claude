import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { CONTRACT_STATUS, SHORT_NOTICE_DAYS, SLICE, STATUS, STRINGS } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import {
  fetchMoveOut,
  submitMoveOut,
  withdrawMoveOut,
} from '../../store/slices/moveOutSlice'
import { formatDate, todayInput, toDateInput } from '../../utils/format'
import { noticeStatusLabel, noticeStatusTone } from '../../utils/labels'
import { Button, Spinner } from '../atoms'
import { FormField, Notice, StatusBadge, TextareaField } from '../molecules'

interface MoveOutPanelProps {
  contractStatus: string
}

/** The tenant's own "I am leaving" notice: informational, one per contract. */
export function MoveOutPanel({ contractStatus }: MoveOutPanelProps) {
  const dispatch = useAppDispatch()
  const { notice, status, submitting, error } = useAppSelector((state) => state[SLICE.moveOut])
  const readOnly = contractStatus === CONTRACT_STATUS.terminated

  const [moveOutDate, setMoveOutDate] = useState('')
  const [reason, setReason] = useState('')

  useEffect(() => {
    void dispatch(fetchMoveOut())
  }, [dispatch])

  // Edit starts from what was sent; withdrawing clears the form again.
  useEffect(() => {
    setMoveOutDate(notice ? toDateInput(notice.move_out_date) : '')
    setReason(notice?.reason ?? '')
  }, [notice])

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (submitting || moveOutDate === '') {
      return
    }
    void dispatch(
      submitMoveOut({ move_out_date: moveOutDate, reason: reason.trim() === '' ? null : reason }),
    )
  }

  function onWithdraw() {
    if (window.confirm(STRINGS.moveOut.withdrawConfirm)) {
      void dispatch(withdrawMoveOut())
    }
  }

  if (status === STATUS.loading || status === STATUS.idle) {
    return <Spinner label={STRINGS.common.loading} />
  }

  return (
    <section className="card stack">
      <div className="section-head">
        <h2>{STRINGS.moveOut.heading}</h2>
        {notice ? (
          <StatusBadge
            label={noticeStatusLabel(notice.status)}
            tone={noticeStatusTone(notice.status)}
          />
        ) : null}
      </div>

      {error ? <Notice message={error} tone="danger" /> : null}
      {readOnly ? <Notice message={STRINGS.moveOut.readOnly} /> : null}

      {notice ? (
        <div className="stack">
          <p>
            {STRINGS.moveOut.sentHeading}: <strong className="num">{formatDate(notice.move_out_date)}</strong>
          </p>
          {notice.short_notice ? (
            <Notice message={STRINGS.moveOut.shortNotice} tone="danger" />
          ) : null}
          {notice.reason ? <p>{notice.reason}</p> : null}
        </div>
      ) : null}

      {readOnly ? null : (
        <form className="stack" onSubmit={onSubmit}>
          <div className="field-row">
            <FormField
              label={STRINGS.moveOut.dateLabel}
              name="move_out_date"
              type="date"
              min={todayInput()}
              value={moveOutDate}
              required
              onChange={(event) => setMoveOutDate(event.target.value)}
            />
          </div>
          <TextareaField
            label={STRINGS.moveOut.reasonLabel}
            name="reason"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
          <Notice message={STRINGS.moveOut.hint(SHORT_NOTICE_DAYS)} />
          <div className="row-actions">
            <Button
              type="submit"
              variant="primary"
              loading={submitting}
              loadingLabel={STRINGS.moveOut.submitting}
            >
              {notice ? STRINGS.moveOut.update : STRINGS.moveOut.submit}
            </Button>
            {notice ? (
              <Button
                variant="danger"
                loading={submitting}
                loadingLabel={STRINGS.moveOut.withdrawing}
                onClick={onWithdraw}
              >
                {STRINGS.moveOut.withdraw}
              </Button>
            ) : null}
          </div>
        </form>
      )}
    </section>
  )
}
