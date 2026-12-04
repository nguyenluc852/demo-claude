import { STRINGS } from '../../constants'
import type { Building } from '../../types/models'
import { Icon, Select } from '../atoms'

const SWITCHER_ID = 'building-switcher'

interface BuildingSwitcherProps {
  buildings: readonly Building[]
  /** The chosen building's id, or `null` for every building. */
  value: string | null
  onChange: (id: string | null) => void
}

export function BuildingSwitcher({ buildings, value, onChange }: BuildingSwitcherProps) {
  return (
    <div className="building-switcher">
      <label className="building-switcher-label" htmlFor={SWITCHER_ID}>
        <Icon name="building" />
        {STRINGS.buildings.switcherLabel}
      </label>
      <Select
        id={SWITCHER_ID}
        name={SWITCHER_ID}
        value={value ?? ''}
        onChange={(event) => onChange(event.target.value || null)}
      >
        <option value="">{STRINGS.buildings.all}</option>
        {buildings.map((building) => (
          <option key={building.id} value={building.id}>
            {building.name}
          </option>
        ))}
      </Select>
    </div>
  )
}
