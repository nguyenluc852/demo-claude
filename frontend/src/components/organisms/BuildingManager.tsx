import { useState } from 'react'
import type { FormEvent } from 'react'

import { SLICE, STATUS, STRINGS, USER_ROLE } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import {
  createBuilding,
  deleteBuilding,
  updateBuilding,
} from '../../store/slices/buildingsSlice'
import type { Building, BuildingInput } from '../../types/models'
import { Button, Spinner } from '../atoms'
import { EmptyState, FormField, Modal, Notice } from '../molecules'
import { BuildingSettingsModal } from './BuildingSettingsModal'

const EMPTY_FORM: BuildingInput = { name: '', address: '' }

type Dialog = { kind: 'create' } | { kind: 'edit' | 'settings'; building: Building }

export function BuildingManager() {
  const dispatch = useAppDispatch()
  const { entities, status, submitting, error } = useAppSelector(
    (state) => state[SLICE.buildings],
  )
  /* The route is admin-only, but the buttons are gated here too: the backend
     refuses staff writes, so offering them would only lead to a 403. */
  const isAdmin = useAppSelector((state) => state[SLICE.auth].user?.role === USER_ROLE.admin)

  const [dialog, setDialog] = useState<Dialog | null>(null)
  const [form, setForm] = useState<BuildingInput>(EMPTY_FORM)
  const [settingsSaved, setSettingsSaved] = useState<string | null>(null)
  const editing = dialog?.kind === 'edit' ? dialog.building : null
  const open = dialog?.kind === 'edit' || dialog?.kind === 'create'

  function openCreate() {
    setForm(EMPTY_FORM)
    setDialog({ kind: 'create' })
  }

  function openEdit(building: Building) {
    setForm({ name: building.name, address: building.address ?? '' })
    setDialog({ kind: 'edit', building })
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    const result = editing
      ? await dispatch(updateBuilding({ id: editing.id, payload: form }))
      : await dispatch(createBuilding(form))
    const succeeded = editing
      ? updateBuilding.fulfilled.match(result)
      : createBuilding.fulfilled.match(result)
    if (succeeded) {
      setDialog(null)
    }
  }

  async function onDelete(building: Building) {
    if (window.confirm(STRINGS.buildings.deleteConfirm)) {
      await dispatch(deleteBuilding(building.id))
    }
  }

  return (
    <section className="card">
      <div className="section-head">
        <h2>{STRINGS.buildings.heading}</h2>
        {isAdmin ? (
          <Button variant="accent" onClick={openCreate}>
            {STRINGS.buildings.addAction}
          </Button>
        ) : null}
      </div>

      <p data-tone="muted">{STRINGS.buildings.subtitle}</p>

      {error && !open ? <Notice message={error} tone="danger" /> : null}
      {isAdmin && settingsSaved ? <Notice message={settingsSaved} tone="success" /> : null}
      {status === STATUS.loading ? <Spinner label={STRINGS.common.loading} /> : null}

      {status === STATUS.succeeded && entities.length === 0 ? (
        <EmptyState message={STRINGS.buildings.empty} />
      ) : (
        <div className="table-scroll table-cards">
          <table>
            <thead>
              <tr>
                <th>{STRINGS.buildings.nameLabel}</th>
                <th>{STRINGS.buildings.addressLabel}</th>
                {isAdmin ? <th>{STRINGS.common.actions}</th> : null}
              </tr>
            </thead>
            <tbody>
              {entities.map((building) => (
                <tr key={building.id}>
                  <td data-label={STRINGS.buildings.nameLabel}>
                    <strong>{building.name}</strong>
                  </td>
                  <td data-label={STRINGS.buildings.addressLabel}>
                    {building.address || STRINGS.common.unknown}
                  </td>
                  {isAdmin ? (
                    <td>
                      <div className="row-actions">
                        <Button size="sm" variant="secondary" onClick={() => {
                          setSettingsSaved(null)
                          setDialog({ kind: 'settings', building })
                        }}>
                          {STRINGS.buildingSettings.action}
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => openEdit(building)}>
                          {STRINGS.common.edit}
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={submitting}
                          onClick={() => void onDelete(building)}
                        >
                          {STRINGS.common.delete}
                        </Button>
                      </div>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {open ? (
        <Modal
          title={editing ? STRINGS.buildings.editAction : STRINGS.buildings.addAction}
          onClose={() => setDialog(null)}
          busy={submitting}
          footer={
            <>
              <Button variant="secondary" disabled={submitting} onClick={() => setDialog(null)}>
                {STRINGS.common.cancel}
              </Button>
              <Button
                type="submit"
                form="building-form"
                variant="primary"
                loading={submitting}
                loadingLabel={STRINGS.common.saving}
              >
                {STRINGS.common.save}
              </Button>
            </>
          }
        >
          <form id="building-form" className="stack" onSubmit={onSubmit}>
            <div className="field-row">
              <FormField
                label={STRINGS.buildings.nameLabel}
                name="name"
                value={form.name}
                required
                onChange={(event) => setForm((c) => ({ ...c, name: event.target.value }))}
              />
              <FormField
                label={STRINGS.buildings.addressLabel}
                name="address"
                value={form.address ?? ''}
                onChange={(event) => setForm((c) => ({ ...c, address: event.target.value }))}
              />
            </div>
            {error ? <Notice message={error} tone="danger" /> : null}
          </form>
        </Modal>
      ) : null}
      {isAdmin && dialog?.kind === 'settings' && (
        <BuildingSettingsModal
          key={dialog.building.id}
          building={dialog.building}
          onClose={() => setDialog(null)}
          onSaved={() => {
            setSettingsSaved(STRINGS.buildingSettings.saved(dialog.building.name))
            setDialog(null)
          }}
        />
      )}
    </section>
  )
}
