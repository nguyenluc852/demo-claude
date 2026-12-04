import { STRINGS } from '../../constants'
import type { Building } from '../../types/models'
import { SelectField } from './SelectField'

interface BuildingSwitcherProps {
  buildings: readonly Building[]
  /** The chosen building's id, or `null` for every building. */
  value: string | null
  onChange: (id: string | null) => void
}

export function BuildingSwitcher({ buildings, value, onChange }: BuildingSwitcherProps) {
  return (
    <SelectField
      label={STRINGS.buildings.switcherLabel}
      name="building-switcher"
      value={value ?? ''}
      options={buildings.map((building) => [building.id, building.name] as const)}
      placeholder={STRINGS.buildings.all}
      onChange={(id) => onChange(id || null)}
    />
  )
}
