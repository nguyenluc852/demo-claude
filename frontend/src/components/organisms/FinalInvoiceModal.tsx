import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { SLICE, STRINGS } from '../../constants'
import { useBuildingAccess } from './useBuildingAccess'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { issueFinalInvoice, resetFinalInvoice } from '../../store/slices/contractsSlice'
import type { Contract } from '../../types/models'
import { formatMoney, todayInput } from '../../utils/format'
import { Button } from '../atoms'
import { FormField, Modal, Notice } from '../molecules'

interface FinalInvoiceModalProps {
  contract: Contract
  onClose: () => void
}

/** Closes a contract's last month: rent and fixed fees by days lived, meters by reading. */
export function FinalInvoiceModal({ contract, onClose }: FinalInvoiceModalProps) {
  const dispatch = useAppDispatch()
  const { roomLabel } = useBuildingAccess()
  const { finalSubmitting, finalInvoice, finalError } = useAppSelector(
    (state) => state[SLICE.contracts],
  )
  const [moveOutDate, setMoveOutDate] = useState(todayInput())
  const [electric, setElectric] = useState('')
  const [water, setWater] = useState('')

  // A previous contract's result must not greet this one.
  useEffect(() => {
    dispatch(resetFinalInvoice())
    return () => {
      dispatch(resetFinalInvoice())
    }
  }, [dispatch])

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (finalSubmitting || electric === '' || water === '' || moveOutDate === '') {
      return
    }
    void dispatch(
      issueFinalInvoice({
        contractId: contract.id,
        payload: {
          move_out_date: moveOutDate,
          electric_new: Number(electric),
          water_new: Number(water),
        },
      }),
    )
  }

  return (
    <Modal
      title={`${STRINGS.finalInvoice.heading} · ${roomLabel(contract)}`}
      onClose={onClose}
      busy={finalSubmitting}
      busyLabel={STRINGS.finalInvoice.submitting}
      footer={
        <>
          <Button variant="secondary" disabled={finalSubmitting} onClick={onClose}>
            {finalInvoice ? STRINGS.common.close : STRINGS.common.cancel}
          </Button>
          {finalInvoice ? null : (
            <Button
              type="submit"
              form="final-invoice-form"
              variant="primary"
              loading={finalSubmitting}
              loadingLabel={STRINGS.finalInvoice.submitting}
            >
              {STRINGS.finalInvoice.submit}
            </Button>
          )}
        </>
      }
    >
      {finalInvoice ? (
        <div className="stack">
          <p className="notice" data-tone="success" role="status">
            {STRINGS.finalInvoice.success}
          </p>
          <div className="invoice-total">
            <div>
              <div className="stat-label">{STRINGS.finalInvoice.totalLabel}</div>
              <b className="num">{formatMoney(finalInvoice.total)}</b>
            </div>
            {finalInvoice.days_in_period !== null && finalInvoice.days_stayed !== null ? (
              <div>
                <div className="stat-label">{STRINGS.invoice.prorated}</div>
                <strong className="num">
                  {STRINGS.invoice.daysStayedOf(finalInvoice.days_stayed, finalInvoice.days_in_period)}
                </strong>
              </div>
            ) : null}
          </div>
        </div>
      ) : (
        <form id="final-invoice-form" className="stack" onSubmit={onSubmit}>
          <div className="field-row">
            <FormField
              label={STRINGS.finalInvoice.moveOutDateLabel}
              name="move_out_date"
              type="date"
              value={moveOutDate}
              required
              onChange={(event) => setMoveOutDate(event.target.value)}
            />
            <FormField
              label={STRINGS.finalInvoice.electricNewLabel}
              name="electric_new"
              type="number"
              min={0}
              className="num"
              value={electric}
              required
              onChange={(event) => setElectric(event.target.value)}
            />
            <FormField
              label={STRINGS.finalInvoice.waterNewLabel}
              name="water_new"
              type="number"
              min={0}
              className="num"
              value={water}
              required
              onChange={(event) => setWater(event.target.value)}
            />
          </div>
          <Notice message={STRINGS.finalInvoice.hint} />
          {finalError ? <Notice message={finalError} tone="danger" /> : null}
        </form>
      )}
    </Modal>
  )
}
