import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'

import { buildingsApi, usersApi } from '../../api/endpoints'
import {
  BUILDING_SETTINGS_FIELD, CONTRACT_TEMPLATE, PAGINATION, STATUS, STRINGS, USER_ROLE,
} from '../../constants'
import type { Building, BuildingSettings, ContractTemplateId, User } from '../../types/models'
import { readVietQrImage } from '../../utils/vietqr'
import { Button, Input, Select, Spinner } from '../atoms'
import { FormField, Modal, Notice, SelectField } from '../molecules'

const copy = STRINGS.buildingSettings
const fields = BUILDING_SETTINGS_FIELD
const formId = 'building-settings-form'
const templateOptions = [
  [CONTRACT_TEMPLATE.roomRental, copy.roomRental],
  [CONTRACT_TEMPLATE.anCuHome, copy.anCuHome],
] as const

const emptyParty = { name: '', address: '', id_number: null }
const emptyPayment = { bank_name: '', bank_bin: '', account_number: '', account_holder: '' }

type LoadState =
  | { status: typeof STATUS.loading }
  | { status: typeof STATUS.failed; message: string }
  | { status: typeof STATUS.succeeded; managers: User[]; form: BuildingSettings }

function errorMessage(cause: unknown) {
  return cause instanceof Error ? cause.message : STRINGS.errors.generic
}

async function assignedManagers(buildingId: string, signal: AbortSignal) {
  const managers = new Map<string, User>()
  let page = await usersApi.list(PAGINATION.defaultPage, signal)
  while (!signal.aborted) {
    for (const user of page.data) {
      if (
        user.role === USER_ROLE.manager &&
        user.building_access.some((grant) => grant.building_id === buildingId)
      ) {
        managers.set(user.id, user)
      }
    }
    const { page: current, size, total } = page.meta
    if (current * size >= total) break
    page = await usersApi.list(current + 1, signal)
  }
  return [...managers.values()]
}

interface BuildingSettingsModalProps {
  building: Building
  onClose: () => void
  onSaved: () => void
}

export function BuildingSettingsModal({ building, onClose, onSaved }: BuildingSettingsModalProps) {
  const [state, setState] = useState<LoadState>({ status: STATUS.loading })
  const [attempt, setAttempt] = useState(0)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [readingQr, setReadingQr] = useState(false)
  const [qrError, setQrError] = useState<string | null>(null)
  const [qrRead, setQrRead] = useState(false)
  const inFlight = useRef(false)
  const buildingId = building.id

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    void Promise.all([
      buildingsApi.getSettings(buildingId, signal),
      assignedManagers(buildingId, signal),
    ]).then(([{ data }, managers]) => {
      if (!signal.aborted) setState({ status: STATUS.succeeded, managers, form: data })
    }).catch((cause: unknown) => {
      if (signal.aborted) return
      setState({ status: STATUS.failed, message: errorMessage(cause) })
      controller.abort()
    })
    return () => controller.abort()
  }, [buildingId, attempt])

  const form = state.status === STATUS.succeeded ? state.form : null
  const party = form?.party_a
  const payment = form?.payment
  const managers = state.status === STATUS.succeeded ? state.managers : []
  const unavailable = form?.manager_id != null && !managers.some((user) => user.id === form.manager_id)

  function updateForm<K extends keyof BuildingSettings>(key: K, value: BuildingSettings[K]) {
    setState((current) => current.status === STATUS.succeeded
      ? { ...current, form: { ...current.form, [key]: value } }
      : current)
  }

  function togglePayment(enabled: boolean) {
    setQrError(null)
    setQrRead(false)
    updateForm('payment', enabled ? emptyPayment : null)
  }

  async function importPaymentQr(file: File) {
    if (!payment || readingQr) return
    setReadingQr(true)
    setQrError(null)
    setQrRead(false)
    try {
      const account = await readVietQrImage(file)
      const sameBank = payment.bank_bin === account.bank_bin
      const sameAccount = sameBank && payment.account_number === account.account_number
      updateForm('payment', {
        ...account,
        bank_name: sameBank ? payment.bank_name : '',
        account_holder: sameAccount ? payment.account_holder : '',
      })
      setQrRead(true)
    } catch (cause) {
      setQrError(errorMessage(cause))
    } finally {
      setReadingQr(false)
    }
  }

  const paymentUnavailable = payment != null && (!payment.bank_bin || qrError != null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!form || unavailable || paymentUnavailable || readingQr || inFlight.current) return
    inFlight.current = true
    setSaving(true)
    setSaveError(null)
    try {
      const { party_a, payment } = form
      await buildingsApi.saveSettings(buildingId, {
        ...form,
        contact_phone: form.contact_phone?.trim() || null,
        zalo_phone: form.zalo_phone?.trim() || null,
        party_a: party_a && {
          name: party_a.name.trim(),
          address: party_a.address.trim(),
          id_number: party_a.id_number?.trim() || null,
        },
        payment: payment && {
          bank_name: payment.bank_name.trim(),
          bank_bin: payment.bank_bin,
          account_number: payment.account_number.trim(),
          account_holder: payment.account_holder.trim(),
        },
      })
      onSaved()
    } catch (cause) {
      setSaveError(errorMessage(cause))
    } finally {
      inFlight.current = false
      setSaving(false)
    }
  }

  return (
    <Modal
      title={copy.title}
      onClose={onClose}
      busy={saving}
      footer={(
        <>
          <Button disabled={saving} onClick={onClose}>{STRINGS.common.cancel}</Button>
          <Button
            type="submit"
            form={formId}
            variant="primary"
            disabled={!form || unavailable || paymentUnavailable || readingQr}
            loading={saving}
            loadingLabel={STRINGS.common.saving}
          >
            {STRINGS.common.save}
          </Button>
        </>
      )}
    >
      <header className="building-settings-header">
        <h3>{building.name}</h3>
        {building.address && <p>{building.address}</p>}
      </header>
      {state.status === STATUS.loading && attempt === 0 && <Spinner label={STRINGS.common.loading} />}
      {state.status === STATUS.failed && <Notice message={state.message} tone="danger" />}
      {!form && (state.status === STATUS.failed || attempt > 0) && (
        <div>
          <Button
            loading={state.status === STATUS.loading}
            loadingLabel={STRINGS.common.loading}
            onClick={() => {
              setState({ status: STATUS.loading })
              setAttempt((current) => current + 1)
            }}
          >
            {STRINGS.common.retry}
          </Button>
        </div>
      )}
      {form && (
        <form id={formId} className="stack" onSubmit={submit}>
          <fieldset className="stack building-settings-group" disabled={saving}>
            <legend>{copy.contact}</legend>
            <label className="field">
              <span>{copy.manager}</span>
              <Select
                value={form.manager_id ?? ''}
                aria-describedby="building-settings-manager-hint"
                onChange={(event) => updateForm('manager_id', event.target.value || null)}
              >
                <option value="">{copy.noManager}</option>
                {unavailable && <option value={form.manager_id ?? ''} disabled>{copy.unavailableManager}</option>}
                {managers.map((user) => (
                  <option key={user.id} value={user.id}>{copy.managerOption(user.username, user.email)}</option>
                ))}
              </Select>
            </label>
            <p id="building-settings-manager-hint">{copy.managerHint}</p>
            <div className="field-row">
              <FormField label={copy.contactPhone} name="contact_phone" type="tel" className="num" pattern={fields.phone}
                value={form.contact_phone ?? ''} onChange={(event) => updateForm('contact_phone', event.target.value)} />
              <FormField label={copy.zaloPhone} name="zalo_phone" type="tel" className="num" pattern={fields.phone}
                value={form.zalo_phone ?? ''} onChange={(event) => updateForm('zalo_phone', event.target.value)} />
            </div>
          </fieldset>

          <SelectField label={copy.template} name="contract_template_id"
            value={form.contract_template_id} options={templateOptions} disabled={saving}
            onChange={(value) => updateForm('contract_template_id', value as ContractTemplateId)} />

          <fieldset className="stack building-settings-group" disabled={saving}>
            <legend>{copy.partyA}</legend>
            <label className="field checkbox-field">
              <Input type="checkbox" checked={party != null}
                onChange={(event) => updateForm('party_a', event.target.checked ? emptyParty : null)} />
              <span>{copy.usePartyA}</span>
            </label>
            {party ? (
              <div className="field-row">
                <FormField label={copy.partyAName} name="party_a_name" required pattern={fields.nonBlank} maxLength={fields.textMax}
                  value={party.name} onChange={(event) => updateForm('party_a', { ...party, name: event.target.value })} />
                <FormField label={copy.partyAAddress} name="party_a_address" required pattern={fields.nonBlank} maxLength={fields.textMax}
                  value={party.address} onChange={(event) => updateForm('party_a', { ...party, address: event.target.value })} />
                <FormField label={copy.partyAId} name="party_a_id_number" className="num"
                  inputMode="numeric" pattern={fields.idNumber}
                  value={party.id_number ?? ''} onChange={(event) => updateForm('party_a', { ...party, id_number: event.target.value })} />
              </div>
            ) : <p>{copy.partyAFallback}</p>}
          </fieldset>

          <fieldset className="stack building-settings-group" disabled={saving || readingQr}>
            <legend>{copy.payment}</legend>
            <label className="field checkbox-field">
              <Input type="checkbox" checked={payment != null}
                onChange={(event) => togglePayment(event.target.checked)} />
              <span>{copy.usePayment}</span>
            </label>
            {payment ? (
              <>
                <FormField label={copy.paymentQr} name="payment_qr" type="file"
                  accept="image/png,image/jpeg,image/webp" aria-describedby="payment-qr-hint"
                  onChange={(event) => {
                    const file = event.currentTarget.files?.[0]
                    event.currentTarget.value = ''
                    if (file) void importPaymentQr(file)
                  }} />
                <p id="payment-qr-hint">{copy.paymentQrHint}</p>
                {readingQr && <Spinner label={copy.readingPaymentQr} />}
                {qrError && <Notice message={qrError} tone="danger" />}
                {qrRead && <p role="status">{copy.paymentQrRead}</p>}
                <div className="field-row">
                  <FormField label={copy.bankName} name="bank_name" required pattern={fields.nonBlank} maxLength={fields.textMax}
                    value={payment.bank_name} onChange={(event) => updateForm('payment', { ...payment, bank_name: event.target.value })} />
                  <FormField label={copy.accountNumber} name="account_number" className="num" readOnly
                    value={payment.account_number} />
                  <FormField label={copy.accountHolder} name="account_holder" required pattern={fields.nonBlank} maxLength={fields.textMax}
                    value={payment.account_holder} onChange={(event) => updateForm('payment', { ...payment, account_holder: event.target.value })} />
                </div>
              </>
            ) : <p>{copy.paymentFallback}</p>}
          </fieldset>
          {saveError && <Notice message={saveError} tone="danger" />}
        </form>
      )}
    </Modal>
  )
}
