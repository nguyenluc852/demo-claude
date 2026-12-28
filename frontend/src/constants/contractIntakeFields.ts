import type { ContractIntakeSubmission } from '../types/models'
import { STRINGS } from './strings'

interface IntakeField {
  name: keyof ContractIntakeSubmission
  label: string
  type?: 'date' | 'tel'
  autoComplete?: string
  required?: boolean
}

const copy = STRINGS.contract

export const CONTRACT_INTAKE_FIELDS: readonly IntakeField[] = [
  { name: 'tenant_name', label: copy.tenantNameLabel, autoComplete: 'name', required: true },
  { name: 'tenant_id_card', label: copy.idCardLabel, required: true },
  { name: 'tenant_id_card_date', label: copy.idCardDateLabel, type: 'date' },
  { name: 'tenant_id_card_place', label: copy.idCardPlaceLabel },
  { name: 'tenant_birth_date', label: copy.birthDateLabel, type: 'date', autoComplete: 'bday' },
  { name: 'tenant_address', label: copy.addressLabel, autoComplete: 'street-address' },
  { name: 'tenant_occupation', label: copy.occupationLabel },
  { name: 'tenant_phone', label: copy.phoneLabel, type: 'tel', autoComplete: 'tel', required: true },
]
