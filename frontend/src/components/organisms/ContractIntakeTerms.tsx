import { useState } from 'react'
import type { FormEvent } from 'react'

import { EV_MAX, PAYMENT_CYCLE, STRINGS } from '../../constants'
import type { ContractIntakeApproval } from '../../types/models'
import { todayInput } from '../../utils/format'
import { CYCLE_OPTIONS } from '../../utils/labels'
import { Button, Input } from '../atoms'
import { FormField, Notice, SelectField, TextareaField } from '../molecules'

const copy = STRINGS.contract
const intake = STRINGS.contractIntake

export function ContractIntakeTerms({
  revision, busy, approving, onApprove,
}: {
  revision: number
  busy: boolean
  approving: boolean
  onApprove: (payload: ContractIntakeApproval) => void
}) {
  const [cycle, setCycle] = useState<string>(PAYMENT_CYCLE.monthly)
  const [start, setStart] = useState(todayInput)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const fields = new FormData(event.currentTarget)
    const date = (name: string) => new Date(String(fields.get(name))).toISOString()

    onApprove({
      revision,
      start_date: date('intake_start_date'),
      end_date: date('intake_end_date'),
      deposit: Number(fields.get('intake_deposit')),
      payment_cycle: cycle,
      occupants: Number(fields.get('intake_occupants')),
      electric_vehicles: Number(fields.get('intake_electric_vehicles')),
      uses_laundry: fields.has('intake_uses_laundry'),
      note: String(fields.get('intake_note') ?? '').trim() || null,
    })
  }

  return (
    <form className="stack" onSubmit={submit}>
      <h3>{intake.terms}</h3>
      <div className="field-row">
        <FormField
          label={copy.startLabel} name="intake_start_date" type="date" required
          min={todayInput()} value={start} disabled={busy} onChange={(event) => setStart(event.target.value)}
        />
        <FormField label={copy.endLabel} name="intake_end_date" type="date" min={start} required disabled={busy} />
        <FormField label={copy.depositLabel} name="intake_deposit" type="number" min={0} step="any" required defaultValue={0} disabled={busy} />
        <SelectField label={copy.cycleLabel} name="intake_payment_cycle" value={cycle} options={CYCLE_OPTIONS} onChange={setCycle} disabled={busy} />
        <FormField label={copy.occupantsLabel} name="intake_occupants" type="number" min={1} required defaultValue={1} disabled={busy} />
        <FormField label={copy.evCountLabel} name="intake_electric_vehicles" type="number" min={0} max={EV_MAX} required defaultValue={0} disabled={busy} />
        <label className="field checkbox-field" htmlFor="intake_uses_laundry">
          <Input id="intake_uses_laundry" name="intake_uses_laundry" type="checkbox" disabled={busy} />
          <span>{copy.usesLaundryLabel}</span>
        </label>
      </div>
      <TextareaField label={copy.noteLabel} name="intake_note" disabled={busy} />
      <Notice message={copy.accountNote} />
      <div className="toolbar">
        <Button type="submit" variant="primary" loading={approving} disabled={busy} loadingLabel={STRINGS.common.saving}>
          {intake.approve}
        </Button>
      </div>
    </form>
  )
}
