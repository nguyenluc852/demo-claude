import { useEffect, useState } from 'react'

import { BUILDING_ACCESS, PAGINATION, SLICE, STATUS, STRINGS, USER_ROLE } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { deleteUser, fetchUsers, updateUser } from '../../store/slices/usersSlice'
import type { User } from '../../types/models'
import { formatDate } from '../../utils/format'
import { roleLabel, ROLE_OPTIONS } from '../../utils/labels'
import { useBuildingAccess } from './useBuildingAccess'
import { Button, Select, Spinner } from '../atoms'
import { EmptyState, Notice, StatusBadge } from '../molecules'
import { CreateManagerDialog } from './CreateManagerDialog'

function BuildingPermissions({ user, pending }: { user: User; pending: boolean }) {
  const dispatch = useAppDispatch()
  const buildings = useAppSelector((state) => state[SLICE.buildings].entities)
  const [draft, setDraft] = useState<string[] | null>(null)
  const grants = user.building_access ?? []
  const assigned = buildings.filter(({ id }) => grants.some((grant) => grant.building_id === id))
  const selected = draft ?? assigned.map(({ id }) => id)
  const hasReadOnly = grants.some((grant) => grant.access === BUILDING_ACCESS.view)

  function toggle(id: string, checked: boolean) {
    setDraft(checked ? [...selected, id] : selected.filter((buildingId) => buildingId !== id))
  }

  async function save() {
    await dispatch(updateUser({
      id: user.id,
      payload: { building_access: selected.map((building_id) => ({
        building_id, access: BUILDING_ACCESS.edit,
      })) },
    }))
    setDraft(null)
  }

  return (
    <div className="stack">
      {buildings.map(({ id, name }) => (
        <label className="field checkbox-field" key={id}>
          <input
            type="checkbox"
            checked={selected.includes(id)}
            disabled={pending}
            aria-label={`${user.username} · ${name}`}
            onChange={(event) => toggle(id, event.target.checked)}
          />
          <span>{name}</span>
        </label>
      ))}
      {hasReadOnly && <small>{STRINGS.user.upgradeBuildingAccess}</small>}
      {(draft !== null || hasReadOnly) && (
        <Button size="sm" loading={pending} loadingLabel={STRINGS.common.saving} onClick={save}>
          {STRINGS.common.save}
        </Button>
      )}
    </div>
  )
}

export function UserManager() {
  const dispatch = useAppDispatch()
  const { entities, status, pendingIds, error, meta, requestedPage, submitting } =
    useAppSelector((state) => state[SLICE.users])
  const currentUser = useAppSelector((state) => state[SLICE.auth].user)
  const { admin, buildingName, canEdit } = useBuildingAccess()
  const canManageUsers = admin || currentUser?.role === USER_ROLE.manager

  useEffect(() => {
    if (canManageUsers) void dispatch(fetchUsers())
  }, [dispatch, canManageUsers])

  if (!canManageUsers) return null

  const page = meta?.page ?? PAGINATION.defaultPage
  const pageCount = meta ? Math.max(PAGINATION.defaultPage, Math.ceil(meta.total / meta.size)) : page
  const pagingDisabled = submitting || pendingIds.length > 0

  async function onDelete(user: User) {
    if (window.confirm(STRINGS.user.deleteConfirm)) {
      const result = await dispatch(deleteUser(user.id))
      if (deleteUser.fulfilled.match(result)) {
        const previous = entities.length === 1 && page > PAGINATION.defaultPage
        void dispatch(fetchUsers(previous ? page - 1 : page))
      } else if (result.error.accessDenied) {
        void dispatch(fetchUsers(page))
      }
    }
  }

  return (
    <section className="card">
      <div className="section-head">
        <h2>{STRINGS.user.heading}</h2>
        <CreateManagerDialog onCreated={() => void dispatch(fetchUsers())} />
      </div>

      {status === STATUS.failed && (
        <Button onClick={() => void dispatch(fetchUsers(requestedPage))}>{STRINGS.user.reload}</Button>
      )}
      {meta && (pageCount > PAGINATION.defaultPage || page > PAGINATION.defaultPage) && (
        <div className="toolbar">
          <Button
            loading={status === STATUS.loading}
            disabled={pagingDisabled || status !== STATUS.succeeded || page <= PAGINATION.defaultPage}
            onClick={() => void dispatch(fetchUsers(page - 1))}
          >
            {STRINGS.user.previousPage}
          </Button>
          <span>{STRINGS.user.pageNumber(page, pageCount)}</span>
          <Button
            loading={status === STATUS.loading}
            disabled={pagingDisabled || status !== STATUS.succeeded || page >= pageCount}
            onClick={() => void dispatch(fetchUsers(page + 1))}
          >
            {STRINGS.user.nextPage}
          </Button>
        </div>
      )}
      {error ? <Notice message={error} tone="danger" /> : null}
      {status === STATUS.loading ? <Spinner label={STRINGS.common.loading} /> : null}

      {status === STATUS.succeeded && entities.length === 0 ? (
        <EmptyState message={STRINGS.user.empty} />
      ) : (
        <div className="table-scroll table-cards">
          <table>
            <thead>
              <tr>
                <th>{STRINGS.user.usernameLabel}</th>
                <th>{STRINGS.user.emailLabel}</th>
                <th>{STRINGS.user.roleLabel}</th>
                <th>{admin ? STRINGS.user.access : STRINGS.buildings.columnLabel}</th>
                <th>{STRINGS.user.verifiedLabel}</th>
                <th>{STRINGS.user.createdLabel}</th>
                <th>{STRINGS.common.actions}</th>
              </tr>
            </thead>
            <tbody>
              {entities.map((user) => {
                const pending = pendingIds.includes(user.id)
                const isSelf = user.id === currentUser?.id
                const editable = admin || canEdit(user.building_id ?? null)
                return (
                  <tr key={user.id}>
                    <td data-label={STRINGS.user.usernameLabel}>{user.username}</td>
                    <td data-label={STRINGS.user.emailLabel}>{user.email}</td>
                    <td data-label={STRINGS.user.roleLabel}>
                      {admin ? (
                        <Select
                          className="user-role-select"
                          value={user.role}
                          disabled={pending || isSelf}
                          aria-label={`${STRINGS.user.roleLabel} ${user.username}`}
                          onChange={(event) =>
                            void dispatch(
                              updateUser({ id: user.id, payload: { role: event.target.value } }),
                            )
                          }
                        >
                          {ROLE_OPTIONS.map(([value, label]) => (
                            <option key={value} value={value}>
                              {label}
                            </option>
                          ))}
                        </Select>
                      ) : roleLabel(user.role)}
                    </td>
                    <td data-label={admin ? STRINGS.user.access : STRINGS.buildings.columnLabel}>
                      {admin && user.role === USER_ROLE.manager && (
                        <BuildingPermissions user={user} pending={pending} />
                      )}
                      {!admin && (buildingName(user.building_id ?? null) ?? STRINGS.common.unknown)}
                    </td>
                    <td data-label={STRINGS.user.verifiedLabel}>
                      <StatusBadge
                        label={
                          user.email_verified ? STRINGS.user.verified : STRINGS.user.unverified
                        }
                        tone={user.email_verified ? 'positive' : 'warning'}
                      />
                    </td>
                    <td className="num" data-label={STRINGS.user.createdLabel}>
                      {formatDate(user.created_at)}
                    </td>
                    <td>
                      <div className="row-actions">
                        {!admin && editable && (
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={pending}
                            onClick={async () => {
                              const result = await dispatch(updateUser({
                                id: user.id,
                                payload: { email_verified: !user.email_verified },
                              }))
                              if (updateUser.rejected.match(result) && result.error.accessDenied) {
                                void dispatch(fetchUsers(page))
                              }
                            }}
                          >
                            {user.email_verified
                              ? STRINGS.user.unverifyTenant
                              : STRINGS.user.verifyTenant}
                          </Button>
                        )}
                        {editable && (
                          <Button
                            size="sm"
                            variant="danger"
                            /* An admin must not lock themselves out of the CMS. */
                            disabled={pending || isSelf}
                            onClick={() => void onDelete(user)}
                          >
                            {STRINGS.common.delete}
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
