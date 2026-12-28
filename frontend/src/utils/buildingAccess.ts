import { BUILDING_ACCESS, USER_ROLE } from '../constants'
import type { User } from '../types/models'

export function canEditBuilding(user: User | null, buildingId: string | null): boolean {
  return user?.role === USER_ROLE.admin || (
    user?.role === USER_ROLE.manager && !!buildingId &&
    !!user.building_access?.some(
      (grant) => grant.building_id === buildingId && grant.access === BUILDING_ACCESS.edit,
    )
  )
}
