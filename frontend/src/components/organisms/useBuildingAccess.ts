import { SLICE, STRINGS, USER_ROLE } from '../../constants'
import { useAppSelector } from '../../store/hooks'
import { canEditBuilding } from '../../utils/buildingAccess'

export function useBuildingAccess() {
  const user = useAppSelector((state) => state[SLICE.auth].user)
  const { entities: buildings, selectedId: buildingId } = useAppSelector(
    (state) => state[SLICE.buildings],
  )
  const admin = user?.role === USER_ROLE.admin
  const canEdit = (id: string | null) => canEditBuilding(user, id)
  const editable = buildings.filter((b) => canEdit(b.id))
  const canCreate = admin || editable.some((b) => !buildingId || b.id === buildingId)
  const buildingName = (id: string | null) => buildings.find((b) => b.id === id)?.name
  function roomLabel(row: { building_id: string | null; room_number: string | null }) {
    const name = !buildingId && buildingName(row.building_id)
    const number = row.room_number ?? STRINGS.common.unknown
    return name ? `${number} · ${name}` : number
  }
  return { admin, buildingId, buildingName, editable, canEdit, canCreate, roomLabel }
}
