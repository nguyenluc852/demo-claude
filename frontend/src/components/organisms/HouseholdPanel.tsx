import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { CONTRACT_STATUS, SLICE, STRINGS } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import {
  addResident,
  addVehicle,
  deleteResident,
  deleteVehicle,
  fetchHousehold,
  updateResident,
  updateVehicle,
} from '../../store/slices/householdSlice'
import type { HouseholdScope } from '../../types/models'
import { Button } from '../atoms'
import { EmptyState, FormField, Notice, SelectField } from '../molecules'

interface HouseholdPanelProps {
  canEdit?: boolean
  scope: HouseholdScope
  contractStatus: string
  /** From the contract; the holder takes one of these places. */
  occupants: number
  /** The contract holder's real name, shown wherever the holder is an option. */
  holderName: string
}

const EMPTY_RESIDENT = { full_name: '', id_card: '', phone: '' }
const EMPTY_VEHICLE = { plate: '', owner: '' }

/**
 * The people and bikes under one contract. Staff and tenants share it: the scope
 * decides which endpoints it talks to, and a tenant whose contract has ended
 * sees the same data without the controls.
 */
export function HouseholdPanel({
  scope, contractStatus, occupants, holderName, canEdit,
}: HouseholdPanelProps) {
  const dispatch = useAppDispatch()
  const { residents, vehicles, submitting, pendingIds, error } = useAppSelector(
    (state) => state[SLICE.household],
  )

  const [residentForm, setResidentForm] = useState(EMPTY_RESIDENT)
  const [editingResident, setEditingResident] = useState<string | null>(null)
  const [vehicleForm, setVehicleForm] = useState(EMPTY_VEHICLE)
  const [editingVehicle, setEditingVehicle] = useState<string | null>(null)

  const scopeKey = scope.kind === 'staff' ? scope.contractId : scope.kind
  useEffect(() => {
    void dispatch(fetchHousehold(scope))
    // `scope` is rebuilt every render by the caller; its content is `scopeKey`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dispatch, scopeKey])

  const readOnly = scope.kind === 'tenant' ? contractStatus === CONTRACT_STATUS.terminated : !canEdit
  const slots = Math.max(occupants - 1 - residents.length, 0)
  const full = slots === 0
  // One bike per person: whoever already has one drops out of the select, except
  // the owner of the bike being edited (they must stay selectable to keep it).
  const takenOwners = new Set(
    vehicles.filter((row) => row.id !== editingVehicle).map((row) => row.owner_resident_id ?? ''),
  )
  const ownerOptions: readonly (readonly [string, string])[] = [
    ['', holderName] as const,
    ...residents.map((row) => [row.id, row.full_name] as const),
  ].filter(([value]) => !takenOwners.has(value))
  // The select shows its first option when the stored value was filtered out, so
  // submit what is shown, not what is stored.
  const ownerValue = ownerOptions.some(([value]) => value === vehicleForm.owner)
    ? vehicleForm.owner
    : (ownerOptions[0]?.[0] ?? '')
  const noOwnerLeft = ownerOptions.length === 0
  const ownerName = (id: string | null) =>
    id === null
      ? holderName
      : (residents.find((row) => row.id === id)?.full_name ?? STRINGS.common.unknown)

  async function submitResident(event: FormEvent) {
    event.preventDefault()
    const payload = {
      full_name: residentForm.full_name,
      id_card: residentForm.id_card,
      phone: residentForm.phone || null,
    }
    const result = editingResident
      ? await dispatch(updateResident({ scope, id: editingResident, payload }))
      : await dispatch(addResident({ scope, payload }))
    if (result.meta.requestStatus === 'fulfilled') {
      setResidentForm(EMPTY_RESIDENT)
      setEditingResident(null)
    }
  }

  async function submitVehicle(event: FormEvent) {
    event.preventDefault()
    const payload = { plate: vehicleForm.plate, owner_resident_id: ownerValue || null }
    const result = editingVehicle
      ? await dispatch(updateVehicle({ scope, id: editingVehicle, payload }))
      : await dispatch(addVehicle({ scope, payload }))
    if (result.meta.requestStatus === 'fulfilled') {
      setVehicleForm(EMPTY_VEHICLE)
      setEditingVehicle(null)
    }
  }

  function confirmed() {
    return window.confirm(STRINGS.common.confirmDelete)
  }

  return (
    <div className="stack">
      {readOnly && (
        <Notice message={scope.kind === 'tenant' ? STRINGS.household.readOnly : STRINGS.user.view} />
      )}
      {error ? <Notice message={error} tone="danger" /> : null}

      <section className="card">
        <div className="section-head">
          <h3>{STRINGS.household.residentsHeading}</h3>
          <span className="num">{`${STRINGS.household.slotsLeft}: ${slots}`}</span>
        </div>
        {full && !readOnly ? <Notice message={STRINGS.household.slotsFull} /> : null}

        {residents.length === 0 ? (
          <EmptyState message={STRINGS.household.residentsEmpty} />
        ) : (
          <div className="table-scroll table-cards">
            <table>
              <thead>
                <tr>
                  <th>{STRINGS.household.fullNameLabel}</th>
                  <th>{STRINGS.household.idCardLabel}</th>
                  <th>{STRINGS.household.phoneLabel}</th>
                  {readOnly ? null : <th>{STRINGS.common.actions}</th>}
                </tr>
              </thead>
              <tbody>
                {residents.map((row) => (
                  <tr key={row.id}>
                    <td data-label={STRINGS.household.fullNameLabel}>{row.full_name}</td>
                    <td className="num" data-label={STRINGS.household.idCardLabel}>
                      {row.id_card}
                    </td>
                    <td className="num" data-label={STRINGS.household.phoneLabel}>
                      {row.phone ?? STRINGS.common.unknown}
                    </td>
                    {readOnly ? null : (
                      <td>
                        <div className="row-actions">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              setEditingResident(row.id)
                              setResidentForm({
                                full_name: row.full_name,
                                id_card: row.id_card,
                                phone: row.phone ?? '',
                              })
                            }}
                          >
                            {STRINGS.common.edit}
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            loading={pendingIds.includes(row.id)}
                            loadingLabel={STRINGS.common.deleting}
                            onClick={() => {
                              if (confirmed()) {
                                void dispatch(deleteResident({ scope, id: row.id }))
                              }
                            }}
                          >
                            {STRINGS.common.delete}
                          </Button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {readOnly ? null : (
          <form className="household-form" onSubmit={submitResident}>
            <div className="field-row">
            <FormField
              label={STRINGS.household.fullNameLabel}
              name="resident_full_name"
              value={residentForm.full_name}
              required
              onChange={(event) =>
                setResidentForm((current) => ({ ...current, full_name: event.target.value }))
              }
            />
            <FormField
              label={STRINGS.household.idCardLabel}
              name="resident_id_card"
              value={residentForm.id_card}
              required
              onChange={(event) =>
                setResidentForm((current) => ({ ...current, id_card: event.target.value }))
              }
            />
            <FormField
              label={STRINGS.household.phoneLabel}
              name="resident_phone"
              value={residentForm.phone}
              onChange={(event) =>
                setResidentForm((current) => ({ ...current, phone: event.target.value }))
              }
            />
            </div>
            <div className="household-actions">
              <Button
                type="submit"
                variant="accent"
                disabled={full && !editingResident}
                loading={submitting}
                loadingLabel={STRINGS.common.saving}
              >
                {editingResident ? STRINGS.common.save : STRINGS.household.addResident}
              </Button>
              {editingResident ? (
                <Button
                  onClick={() => {
                    setEditingResident(null)
                    setResidentForm(EMPTY_RESIDENT)
                  }}
                >
                  {STRINGS.common.cancel}
                </Button>
              ) : null}
            </div>
          </form>
        )}
      </section>

      <section className="card">
        <div className="section-head">
          <h3>{STRINGS.household.vehiclesHeading}</h3>
        </div>

        {vehicles.length === 0 ? (
          <EmptyState message={STRINGS.household.vehiclesEmpty} />
        ) : (
          <div className="table-scroll table-cards">
            <table>
              <thead>
                <tr>
                  <th>{STRINGS.household.plateLabel}</th>
                  <th>{STRINGS.household.ownerLabel}</th>
                  {readOnly ? null : <th>{STRINGS.common.actions}</th>}
                </tr>
              </thead>
              <tbody>
                {vehicles.map((row) => (
                  <tr key={row.id}>
                    <td className="num" data-label={STRINGS.household.plateLabel}>
                      {row.plate}
                    </td>
                    <td data-label={STRINGS.household.ownerLabel}>
                      {ownerName(row.owner_resident_id)}
                    </td>
                    {readOnly ? null : (
                      <td>
                        <div className="row-actions">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              setEditingVehicle(row.id)
                              setVehicleForm({
                                plate: row.plate,
                                owner: row.owner_resident_id ?? '',
                              })
                            }}
                          >
                            {STRINGS.common.edit}
                          </Button>
                          <Button
                            size="sm"
                            variant="danger"
                            loading={pendingIds.includes(row.id)}
                            loadingLabel={STRINGS.common.deleting}
                            onClick={() => {
                              if (confirmed()) {
                                void dispatch(deleteVehicle({ scope, id: row.id }))
                              }
                            }}
                          >
                            {STRINGS.common.delete}
                          </Button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {readOnly ? null : (
          <form className="household-form" onSubmit={submitVehicle}>
            <div className="field-row">
            <FormField
              label={STRINGS.household.plateLabel}
              name="vehicle_plate"
              value={vehicleForm.plate}
              required
              onChange={(event) =>
                setVehicleForm((current) => ({ ...current, plate: event.target.value }))
              }
            />
            <SelectField
              label={STRINGS.household.ownerLabel}
              name="vehicle_owner"
              value={ownerValue}
              options={ownerOptions}
              disabled={noOwnerLeft}
              onChange={(value) => setVehicleForm((current) => ({ ...current, owner: value }))}
            />
            </div>
            <div className="household-actions">
              <Button
                type="submit"
                variant="accent"
                disabled={noOwnerLeft}
                loading={submitting}
                loadingLabel={STRINGS.common.saving}
              >
                {editingVehicle ? STRINGS.common.save : STRINGS.household.addVehicle}
              </Button>
              {editingVehicle ? (
                <Button
                  onClick={() => {
                    setEditingVehicle(null)
                    setVehicleForm(EMPTY_VEHICLE)
                  }}
                >
                  {STRINGS.common.cancel}
                </Button>
              ) : null}
            </div>
          </form>
        )}
      </section>
    </div>
  )
}
