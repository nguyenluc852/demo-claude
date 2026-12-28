import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { CONTRACT_STATUS, EV_MAX, PAYMENT_CYCLE, ROOM_STATUS, SLICE, STATUS, STRINGS } from '../../constants'
import { useBuildingAccess } from './useBuildingAccess'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import {
  clearNotice,
  createContract,
  deleteContract,
  fetchContractRooms,
  fetchContracts,
  printContract,
  resendVerification,
  updateContract,
} from '../../store/slices/contractsSlice'
import type { Contract, ContractInput } from '../../types/models'
import { formatDate, formatMoney, toDateInput, todayInput } from '../../utils/format'
import {
  CONTRACT_STATUS_OPTIONS,
  CYCLE_OPTIONS,
  contractStatusLabel,
  contractStatusTone,
} from '../../utils/labels'
import { Button, Input, Spinner } from '../atoms'
import {
  EmptyState,
  FormField,
  Modal,
  Notice,
  SelectField,
  StatusBadge,
  TextareaField,
} from '../molecules'
import { FinalInvoiceModal } from './FinalInvoiceModal'
import { HouseholdPanel } from './HouseholdPanel'

const EMPTY_FORM: ContractInput = {
  room_id: '',
  tenant_name: '',
  tenant_id_card: '',
  tenant_phone: '',
  tenant_email: '',
  tenant_birth_date: '',
  tenant_occupation: '',
  tenant_address: '',
  tenant_id_card_date: '',
  tenant_id_card_place: '',
  start_date: '',
  end_date: '',
  deposit: 0,
  payment_cycle: PAYMENT_CYCLE.monthly,
  occupants: 1,
  electric_vehicles: 0,
  uses_laundry: false,
  note: '',
}

function toForm(contract: Contract): ContractInput {
  return {
    room_id: contract.room_id,
    tenant_name: contract.tenant_name,
    tenant_id_card: contract.tenant_id_card,
    tenant_phone: contract.tenant_phone,
    tenant_email: contract.tenant_email,
    tenant_birth_date: contract.tenant_birth_date ? toDateInput(contract.tenant_birth_date) : '',
    tenant_occupation: contract.tenant_occupation ?? '',
    tenant_address: contract.tenant_address ?? '',
    tenant_id_card_date: contract.tenant_id_card_date
      ? toDateInput(contract.tenant_id_card_date)
      : '',
    tenant_id_card_place: contract.tenant_id_card_place ?? '',
    start_date: toDateInput(contract.start_date),
    end_date: toDateInput(contract.end_date),
    deposit: contract.deposit,
    payment_cycle: contract.payment_cycle,
    occupants: contract.occupants,
    electric_vehicles: contract.electric_vehicles,
    uses_laundry: contract.uses_laundry,
    note: contract.note ?? '',
  }
}

/** The API stores instants; the form edits dates. */
function toIso(date: string): string {
  return new Date(date).toISOString()
}

/** An optional date box left empty is sent as "no date", not as an invalid one. */
function toOptionalIso(date: string | null | undefined): string | null {
  return date ? toIso(date) : null
}

export function ContractManager() {
  const dispatch = useAppDispatch()
  const { buildingId, canEdit, canCreate, roomLabel } = useBuildingAccess()
  const { entities, status, submitting, resendingIds, printingIds, notice, error,
    availableRooms, roomsStatus, roomsError } =
    useAppSelector((state) => state[SLICE.contracts])

  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<Contract | null>(null)
  const [form, setForm] = useState<ContractInput>(EMPTY_FORM)
  const [statusValue, setStatusValue] = useState('')
  const [roomsRevision, setRoomsRevision] = useState(0)
  /** Ticked means the contract is charged per electric vehicle; unticked sends 0. */
  const [usesEv, setUsesEv] = useState(false)
  /** The contract whose people and bikes are open in the second dialog. */
  const [householdFor, setHouseholdFor] = useState<Contract | null>(null)
  /** The contract being closed out with a prorated invoice. */
  const [finalFor, setFinalFor] = useState<Contract | null>(null)

  useEffect(() => {
    void dispatch(fetchContracts())
  }, [dispatch, buildingId])

  useEffect(() => {
    if (!canCreate) return
    const request = dispatch(fetchContractRooms(buildingId))
    return () => request.abort()
  }, [dispatch, buildingId, canCreate, roomsRevision])

  const selectableRooms = availableRooms
    .filter((room) =>
      canEdit(room.building_id) &&
      (!buildingId || room.building_id === buildingId) &&
      room.status === ROOM_STATUS.available,
    )
    .map((room) => [room.id, roomLabel(room)] as const)
  const canSubmitRoom = roomsStatus === STATUS.succeeded &&
    selectableRooms.some(([id]) => id === form.room_id)

  function openCreate() {
    setEditing(null)
    setForm({ ...EMPTY_FORM, start_date: todayInput(), end_date: todayInput() })
    setStatusValue('')
    setUsesEv(false)
    setOpen(true)
  }

  function openEdit(contract: Contract) {
    setEditing(contract)
    setForm(toForm(contract))
    setStatusValue(contract.status)
    setUsesEv(contract.electric_vehicles > 0)
    setOpen(true)
  }

  function update<K extends keyof ContractInput>(field: K, value: ContractInput[K]) {
    setForm((current) => ({ ...current, [field]: value }))
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (!editing && !canSubmitRoom) return
    const payload = {
      ...form,
      tenant_birth_date: toOptionalIso(form.tenant_birth_date),
      tenant_id_card_date: toOptionalIso(form.tenant_id_card_date),
      start_date: toIso(form.start_date),
      end_date: toIso(form.end_date),
      electric_vehicles: usesEv ? form.electric_vehicles : 0,
    }

    if (editing) {
      const { room_id: _roomId, ...editable } = payload
      const result = await dispatch(
        updateContract({ id: editing.id, payload: { ...editable, status: statusValue } }),
      )
      if (updateContract.fulfilled.match(result)) {
        setOpen(false)
      }
      return
    }

    const result = await dispatch(createContract(payload))
    if (createContract.fulfilled.match(result)) {
      setOpen(false)
    }
  }

  async function onDelete(contract: Contract) {
    if (window.confirm(STRINGS.contract.deleteConfirm)) {
      const result = await dispatch(deleteContract(contract.id))
      if (deleteContract.fulfilled.match(result)) setRoomsRevision((current) => current + 1)
    }
  }

  return (
    <section className="card">
      <div className="section-head">
        <h2>{STRINGS.contract.heading}</h2>
        {canCreate && (
          <Button variant="accent" onClick={openCreate}>
            {STRINGS.contract.addAction}
          </Button>
        )}
      </div>

      {error && !open ? <Notice message={error} tone="danger" /> : null}
      {notice ? (
        <p className="notice" data-tone="success" role="status">
          {notice}{' '}
          <Button size="sm" variant="ghost" onClick={() => dispatch(clearNotice())}>
            {STRINGS.common.close}
          </Button>
        </p>
      ) : null}
      {status === STATUS.loading ? <Spinner label={STRINGS.common.loading} /> : null}

      {status === STATUS.succeeded && entities.length === 0 ? (
        <EmptyState message={STRINGS.contract.empty} />
      ) : (
        <div className="table-scroll table-cards">
          <table>
            <thead>
              <tr>
                <th>{STRINGS.contract.roomLabel}</th>
                <th>{STRINGS.contract.tenantNameLabel}</th>
                <th>{STRINGS.contract.phoneLabel}</th>
                <th>{STRINGS.contract.emailLabel}</th>
                <th>{STRINGS.contract.endLabel}</th>
                <th className="num">{STRINGS.contract.depositLabel}</th>
                <th>{STRINGS.contract.statusLabel}</th>
                <th>{STRINGS.common.actions}</th>
              </tr>
            </thead>
            <tbody>
              {entities.map((contract) => (
                <tr key={contract.id}>
                  <td data-label={STRINGS.contract.roomLabel}>
                    <strong className="num">{roomLabel(contract)}</strong>
                  </td>
                  <td data-label={STRINGS.contract.tenantNameLabel}>{contract.tenant_name}</td>
                  <td className="num" data-label={STRINGS.contract.phoneLabel}>
                    {contract.tenant_phone}
                  </td>
                  <td data-label={STRINGS.contract.emailLabel}>
                    <div className="toolbar">
                      <span>{contract.tenant_email}</span>
                      <StatusBadge
                        label={
                          contract.email_verified
                            ? STRINGS.contract.emailVerified
                            : STRINGS.contract.emailUnverified
                        }
                        tone={contract.email_verified ? 'positive' : 'warning'}
                      />
                      {/* Signing no longer fails when the provider refuses the
                          link, so this is how it gets sent again. */}
                      {contract.email_verified || !canEdit(contract.building_id) ? null : (
                        <Button
                          size="sm"
                          variant="ghost"
                          loading={resendingIds.includes(contract.id)}
                          loadingLabel={STRINGS.contract.resendingVerification}
                          onClick={() =>
                            void dispatch(
                              resendVerification({
                                id: contract.id,
                                email: contract.tenant_email,
                              }),
                            )
                          }
                        >
                          {STRINGS.contract.resendVerificationAction}
                        </Button>
                      )}
                    </div>
                  </td>
                  <td className="num" data-label={STRINGS.contract.endLabel}>
                    {formatDate(contract.end_date)}
                  </td>
                  <td className="num" data-label={STRINGS.contract.depositLabel}>
                    {formatMoney(contract.deposit)}
                  </td>
                  <td data-label={STRINGS.contract.statusLabel}>
                    <StatusBadge
                      label={contractStatusLabel(contract.status)}
                      tone={contractStatusTone(contract.status)}
                    />
                  </td>
                  <td>
                    <div className="row-actions">
                      <Button size="sm" variant="ghost" onClick={() => setHouseholdFor(contract)}>
                        {STRINGS.household.manage}
                      </Button>
                      {!canEdit(contract.building_id) || contract.status === CONTRACT_STATUS.terminated ? null : (
                        <Button size="sm" variant="ghost" onClick={() => setFinalFor(contract)}>
                          {STRINGS.finalInvoice.action}
                        </Button>
                      )}
                      {/* A terminated contract still prints: it is the paper on file. */}
                      <Button
                        size="sm"
                        variant="ghost"
                        loading={printingIds.includes(contract.id)}
                        loadingLabel={STRINGS.contract.printing}
                        onClick={() =>
                          void dispatch(
                            printContract({ id: contract.id, roomNumber: contract.room_number }),
                          )
                        }
                      >
                        {STRINGS.contract.printAction}
                      </Button>
                      {canEdit(contract.building_id) && (
                        <>
                          <Button size="sm" variant="ghost" onClick={() => openEdit(contract)}>
                            {STRINGS.common.edit}
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            disabled={submitting}
                            onClick={() => void onDelete(contract)}
                          >
                            {STRINGS.common.delete}
                          </Button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {householdFor ? (
        <Modal
          title={`${STRINGS.household.heading} · ${roomLabel(householdFor)}`}
          onClose={() => setHouseholdFor(null)}
          footer={
            <Button variant="secondary" onClick={() => setHouseholdFor(null)}>
              {STRINGS.common.close}
            </Button>
          }
        >
          <HouseholdPanel
            canEdit={canEdit(householdFor.building_id)}
            scope={{ kind: 'staff', contractId: householdFor.id }}
            contractStatus={householdFor.status}
            occupants={householdFor.occupants}
            holderName={householdFor.tenant_name}
          />
        </Modal>
      ) : null}

      {finalFor ? <FinalInvoiceModal contract={finalFor} onClose={() => setFinalFor(null)} /> : null}

      {open ? (
        <Modal
          title={editing ? STRINGS.contract.editAction : STRINGS.contract.addAction}
          onClose={() => setOpen(false)}
          busy={submitting}
          footer={
            <>
              <Button variant="secondary" disabled={submitting} onClick={() => setOpen(false)}>
                {STRINGS.common.cancel}
              </Button>
              <Button
                type="submit"
                form="contract-form"
                variant="primary"
                loading={submitting}
                disabled={!editing && !canSubmitRoom}
                loadingLabel={STRINGS.common.saving}
              >
                {STRINGS.common.save}
              </Button>
            </>
          }
        >
          {!editing && roomsError && (
            <>
              <Notice message={roomsError} tone="danger" />
              <Button onClick={() => setRoomsRevision((current) => current + 1)}>
                {STRINGS.common.retry}
              </Button>
            </>
          )}
          {!editing && roomsStatus === STATUS.loading && <Spinner label={STRINGS.common.loading} />}
          <form id="contract-form" className="stack" onSubmit={onSubmit}>
            <div className="field-row">
              <SelectField
                label={STRINGS.contract.roomLabel}
                name="room_id"
                value={form.room_id}
                options={editing ? [[editing.room_id, roomLabel(editing)]] : selectableRooms}
                placeholder={STRINGS.contract.selectRoom}
                disabled={Boolean(editing) || roomsStatus !== STATUS.succeeded}
                onChange={(value) => update('room_id', value)}
              />
              <FormField
                label={STRINGS.contract.tenantNameLabel}
                name="tenant_name"
                value={form.tenant_name}
                required
                onChange={(event) => update('tenant_name', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.idCardLabel}
                name="tenant_id_card"
                value={form.tenant_id_card}
                required
                onChange={(event) => update('tenant_id_card', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.idCardDateLabel}
                name="tenant_id_card_date"
                type="date"
                value={form.tenant_id_card_date ?? ''}
                onChange={(event) => update('tenant_id_card_date', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.idCardPlaceLabel}
                name="tenant_id_card_place"
                value={form.tenant_id_card_place ?? ''}
                onChange={(event) => update('tenant_id_card_place', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.birthDateLabel}
                name="tenant_birth_date"
                type="date"
                value={form.tenant_birth_date ?? ''}
                onChange={(event) => update('tenant_birth_date', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.occupationLabel}
                name="tenant_occupation"
                value={form.tenant_occupation ?? ''}
                onChange={(event) => update('tenant_occupation', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.addressLabel}
                name="tenant_address"
                value={form.tenant_address ?? ''}
                onChange={(event) => update('tenant_address', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.phoneLabel}
                name="tenant_phone"
                value={form.tenant_phone}
                required
                onChange={(event) => update('tenant_phone', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.emailLabel}
                name="tenant_email"
                type="email"
                value={form.tenant_email}
                required
                onChange={(event) => update('tenant_email', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.occupantsLabel}
                name="occupants"
                type="number"
                min={1}
                value={form.occupants}
                onChange={(event) => update('occupants', Number(event.target.value))}
              />
              <label className="field checkbox-field" htmlFor="uses_laundry">
                <Input
                  id="uses_laundry"
                  name="uses_laundry"
                  type="checkbox"
                  checked={form.uses_laundry ?? false}
                  onChange={(event) => update('uses_laundry', event.target.checked)}
                />
                <span>{STRINGS.contract.usesLaundryLabel}</span>
              </label>
              <label className="field checkbox-field" htmlFor="uses_ev">
                <Input
                  id="uses_ev"
                  name="uses_ev"
                  type="checkbox"
                  checked={usesEv}
                  onChange={(event) => {
                    setUsesEv(event.target.checked)
                    update('electric_vehicles', event.target.checked ? Math.max(1, form.electric_vehicles) : 0)
                  }}
                />
                <span>{STRINGS.contract.usesEvLabel}</span>
              </label>
              <FormField
                label={STRINGS.contract.evCountLabel}
                name="electric_vehicles"
                type="number"
                min={1}
                max={EV_MAX}
                disabled={!usesEv}
                value={usesEv ? form.electric_vehicles : 0}
                onChange={(event) => update('electric_vehicles', Number(event.target.value))}
              />
              <FormField
                label={STRINGS.contract.startLabel}
                name="start_date"
                type="date"
                value={form.start_date}
                // A new lease cannot start in the past; a running one keeps its start date.
                min={editing ? undefined : todayInput()}
                required
                onChange={(event) => update('start_date', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.endLabel}
                name="end_date"
                type="date"
                value={form.end_date}
                required
                onChange={(event) => update('end_date', event.target.value)}
              />
              <FormField
                label={STRINGS.contract.depositLabel}
                name="deposit"
                type="number"
                value={form.deposit}
                onChange={(event) => update('deposit', Number(event.target.value))}
              />
              <SelectField
                label={STRINGS.contract.cycleLabel}
                name="payment_cycle"
                value={form.payment_cycle}
                options={CYCLE_OPTIONS}
                onChange={(value) => update('payment_cycle', value)}
              />
              {editing ? (
                <SelectField
                  label={STRINGS.contract.statusLabel}
                  name="contract_status"
                  value={statusValue}
                  options={CONTRACT_STATUS_OPTIONS}
                  onChange={setStatusValue}
                />
              ) : null}
            </div>

            <TextareaField
              label={STRINGS.contract.noteLabel}
              name="note"
              value={form.note ?? ''}
              onChange={(event) => update('note', event.target.value)}
            />

            <Notice message={STRINGS.contract.accountNote} />
            {error ? <Notice message={error} tone="danger" /> : null}
          </form>
        </Modal>
      ) : null}
    </section>
  )
}
