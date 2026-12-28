import { useEffect, useState } from 'react'

import { invoicesApi } from '../../api/endpoints'
import { INVOICE_STATUS, SLICE, STATUS, STRINGS } from '../../constants'
import { useBuildingAccess } from './useBuildingAccess'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import {
  clearNotice,
  fetchInvoices,
  recordPayment,
  sendInvoice,
  setPeriodFilter,
  setStatusFilter,
} from '../../store/slices/invoicesSlice'
import type { Invoice } from '../../types/models'
import { saveBlob } from '../../utils/download'
import { formatDate, formatMoney } from '../../utils/format'
import {
  INVOICE_STATUS_OPTIONS,
  invoiceStatusLabel,
  invoiceStatusTone,
} from '../../utils/labels'
import { Button, Input, Select, Spinner } from '../atoms'
import { EmptyState, InvoiceLineTable, Modal, Notice, StatusBadge } from '../molecules'

/** Downloads the PDF the API renders, then releases the temporary object URL. */
async function downloadPdf(invoice: Invoice) {
  const blob = await invoicesApi.pdf(invoice.id)
  saveBlob(blob, `${invoice.room_number ?? invoice.id}-${invoice.period}.pdf`)
}

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : STRINGS.errors.generic
}

export function InvoiceManager() {
  const dispatch = useAppDispatch()
  const { buildingId, canEdit, roomLabel } = useBuildingAccess()
  const { entities, status, pendingIds, statusFilter, periodFilter, notice, error } =
    useAppSelector((state) => state[SLICE.invoices])

  const [selected, setSelected] = useState<Invoice | null>(null)
  const [paidAmount, setPaidAmount] = useState('')
  // The PDF download is not a store request, so its state lives here.
  const [pdfLoading, setPdfLoading] = useState(false)
  const [pdfError, setPdfError] = useState<string | null>(null)

  useEffect(() => {
    void dispatch(fetchInvoices({ status: statusFilter, period: periodFilter }))
  }, [dispatch, statusFilter, periodFilter, buildingId])

  // Keep the open modal in step with the row the store just replaced.
  useEffect(() => {
    if (selected) {
      const fresh = entities.find((invoice) => invoice.id === selected.id)
      if (fresh && fresh !== selected) {
        setSelected(fresh)
      }
    }
  }, [entities, selected])

  async function onDownloadPdf(invoice: Invoice) {
    if (pdfLoading) {
      return
    }
    setPdfLoading(true)
    setPdfError(null)
    try {
      await downloadPdf(invoice)
    } catch (error) {
      setPdfError(errorText(error))
    } finally {
      setPdfLoading(false)
    }
  }

  /** The API mails the tenant before it answers, so this resolves once the mail
   *  is out. Close the dialog then; on a failure it stays open with the error. */
  async function onMarkPaid(invoice: Invoice) {
    const result = await dispatch(recordPayment({ id: invoice.id, paidAmount: invoice.total }))
    if (recordPayment.fulfilled.match(result)) {
      setSelected(null)
    }
  }

  function openDetail(invoice: Invoice) {
    setPdfError(null)
    setSelected(invoice)
    setPaidAmount(String(invoice.paid_amount))
  }

  const isPending = (id: string) => pendingIds.includes(id)

  return (
    <section className="card">
      <div className="section-head">
        <h2>{STRINGS.invoice.heading}</h2>
        <div className="toolbar">
          <Select
            value={statusFilter}
            aria-label={STRINGS.invoice.columnStatus}
            onChange={(event) => dispatch(setStatusFilter(event.target.value))}
          >
            <option value="">{STRINGS.common.all}</option>
            {INVOICE_STATUS_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
          <Input
            type="month"
            value={periodFilter}
            aria-label={STRINGS.invoice.columnPeriod}
            onChange={(event) => dispatch(setPeriodFilter(event.target.value))}
          />
        </div>
      </div>

      {error ? <Notice message={error} tone="danger" /> : null}
      {notice ? (
        <p className="notice" data-tone="success" role="status">
          {notice}{' '}
          <Button size="sm" variant="ghost" onClick={() => dispatch(clearNotice())}>
            {STRINGS.common.close}
          </Button>
        </p>
      ) : null}

      {status === STATUS.loading && entities.length === 0 ? (
        <Spinner label={STRINGS.common.loading} />
      ) : null}

      {status === STATUS.succeeded && entities.length === 0 ? (
        <EmptyState message={STRINGS.invoice.empty} />
      ) : (
        <div className="table-scroll table-cards">
          <table>
            <thead>
              <tr>
                <th>{STRINGS.invoice.columnRoom}</th>
                <th>{STRINGS.invoice.columnTenant}</th>
                <th>{STRINGS.invoice.columnPeriod}</th>
                <th className="num">{STRINGS.invoice.columnTotal}</th>
                <th className="num">{STRINGS.invoice.columnPaid}</th>
                <th>{STRINGS.invoice.columnStatus}</th>
                <th>{STRINGS.common.actions}</th>
              </tr>
            </thead>
            <tbody>
              {entities.map((invoice) => (
                <tr key={invoice.id}>
                  <td data-label={STRINGS.invoice.columnRoom}>
                    <strong className="num">{roomLabel(invoice)}</strong>
                  </td>
                  <td data-label={STRINGS.invoice.columnTenant}>{invoice.tenant_name}</td>
                  <td className="num" data-label={STRINGS.invoice.columnPeriod}>
                    {invoice.period}
                    {invoice.days_stayed !== null && invoice.days_in_period !== null ? (
                      <div>
                        <StatusBadge
                          label={STRINGS.invoice.daysStayedOf(
                            invoice.days_stayed,
                            invoice.days_in_period,
                          )}
                          tone="warning"
                        />
                      </div>
                    ) : null}
                  </td>
                  <td className="num" data-label={STRINGS.invoice.columnTotal}>
                    {formatMoney(invoice.total)}
                  </td>
                  <td className="num" data-label={STRINGS.invoice.columnPaid}>
                    {formatMoney(invoice.paid_amount)}
                  </td>
                  <td data-label={STRINGS.invoice.columnStatus}>
                    <StatusBadge
                      label={invoiceStatusLabel(invoice.status)}
                      tone={invoiceStatusTone(invoice.status)}
                    />
                  </td>
                  <td>
                    <div className="row-actions">
                      <Button size="sm" variant="ghost" onClick={() => openDetail(invoice)}>
                        {STRINGS.invoice.detailHeading}
                      </Button>
                      {canEdit(invoice.building_id) && (
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={isPending(invoice.id)}
                          loadingLabel={STRINGS.invoice.sending}
                          onClick={() => void dispatch(sendInvoice(invoice.id))}
                        >
                          {invoice.sent_at
                            ? STRINGS.invoice.resendAction
                            : STRINGS.invoice.sendAction}
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected ? (
        <Modal
          title={`${STRINGS.invoice.detailHeading} · ${roomLabel(selected)} · ${selected.period}`}
          onClose={() => setSelected(null)}
          busy={isPending(selected.id)}
          busyLabel={STRINGS.common.updating}
          footer={
            <>
              <Button
                variant="secondary"
                loading={pdfLoading}
                loadingLabel={STRINGS.invoice.pdfLoading}
                onClick={() => void onDownloadPdf(selected)}
              >
                {STRINGS.invoice.pdfAction}
              </Button>
              {canEdit(selected.building_id) && (
                <Button
                  variant="primary"
                  loading={isPending(selected.id)}
                  loadingLabel={STRINGS.invoice.sending}
                  onClick={() => void dispatch(sendInvoice(selected.id))}
                >
                  {selected.sent_at ? STRINGS.invoice.resendAction : STRINGS.invoice.sendAction}
                </Button>
              )}
            </>
          }
        >
          {pdfError ? <Notice message={pdfError} tone="danger" /> : null}
          <InvoiceLineTable invoice={selected} />

          <div className="invoice-total">
            <div>
              <div className="stat-label">{STRINGS.invoice.totalLabel}</div>
              <b className="num">{formatMoney(selected.total)}</b>
            </div>
            <div>
              <div className="stat-label">{STRINGS.invoice.dueLabel}</div>
              <strong className="num">{formatDate(selected.due_date)}</strong>
            </div>
            <div>
              <div className="stat-label">{STRINGS.invoice.sentAtLabel}</div>
              <strong className="num">{formatDate(selected.sent_at)}</strong>
            </div>
          </div>

          {canEdit(selected.building_id) && (
            <div className="field">
              <span>{STRINGS.invoice.paymentHeading}</span>
              <div className="toolbar">
                <Input
                  type="number"
                  className="num"
                  value={paidAmount}
                  aria-label={STRINGS.invoice.paymentLabel}
                  disabled={isPending(selected.id)}
                  onChange={(event) => setPaidAmount(event.target.value)}
                />
                <Button
                  variant="secondary"
                  loading={isPending(selected.id)}
                  loadingLabel={STRINGS.common.updating}
                  onClick={() =>
                    void dispatch(
                      recordPayment({ id: selected.id, paidAmount: Number(paidAmount) }),
                    )
                  }
                >
                  {STRINGS.invoice.paymentAction}
                </Button>
                <Button
                  variant="secondary"
                  loading={isPending(selected.id)}
                  loadingLabel={STRINGS.invoice.markPaidLoading}
                  disabled={selected.status === INVOICE_STATUS.paid}
                  onClick={() => void onMarkPaid(selected)}
                >
                  {STRINGS.invoice.markPaidAction}
                </Button>
              </div>
            </div>
          )}

          {error ? <Notice message={error} tone="danger" /> : null}
        </Modal>
      ) : null}
    </section>
  )
}
