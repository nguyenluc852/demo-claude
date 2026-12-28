import { useEffect, useState } from 'react'

import { BUILDING_ACCESS, PAGINATION, SLICE, STATUS, STRINGS, USER_ROLE } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { deleteUser, fetchUsers, updateUser } from '../../store/slices/usersSlice'
import type { BuildingGrant, User } from '../../types/models'
import { formatDate } from '../../utils/format'
import { ROLE_OPTIONS } from '../../utils/labels'
import { Button, Select, Spinner } from '../atoms'
import { EmptyState, Notice, StatusBadge } from '../molecules'
import { ManagerForm } from './ManagerForm'

function BuildingPermissions({ user, pending }: { user: User; pending: boolean }) {
  const dispatch = useAppDispatch()
  const buildings = useAppSelector((state) => state[SLICE.buildings].entities)
  const [draft, setDraft] = useState<BuildingGrant[] | null>(null)
  const grants = draft ?? (user.building_access ?? []).filter(
    (grant) => buildings.some((building) => building.id === grant.building_id),
  )

  function change(id: string, access: string) {
    const next = grants.filter((grant) => grant.building_id !== id)
    if (access === BUILDING_ACCESS.view || access === BUILDING_ACCESS.edit) {
      next.push({ building_id: id, access })
    }
    setDraft(next)
  }

  async function save() {
    await dispatch(updateUser({ id: user.id, payload: { building_access: grants } }))
    // Always show the last server-confirmed grants, including after a failed save.
    setDraft(null)
  }

  return (
    <div className="stack">
      {buildings.map((building) => (
        <label key={building.id} className="field">
          <span>{building.name}</span>
          <Select
            aria-label={`${user.username} · ${building.name}`}
            disabled={pending}
            value={grants.find((grant) => grant.building_id === building.id)?.access ?? ''}
            onChange={(event) => change(building.id, event.target.value)}
          >
            <option value="">{STRINGS.user.none}</option>
            <option value={BUILDING_ACCESS.view}>{STRINGS.user.view}</option>
            <option value={BUILDING_ACCESS.edit}>{STRINGS.user.edit}</option>
          </Select>
        </label>
      ))}
      {draft && (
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

  useEffect(() => {
    if (currentUser?.role === USER_ROLE.admin) void dispatch(fetchUsers())
  }, [dispatch, currentUser?.role])

  if (currentUser?.role !== USER_ROLE.admin) return null

  const page = meta?.page ?? PAGINATION.defaultPage
  const pageCount = meta ? Math.max(PAGINATION.defaultPage, Math.ceil(meta.total / meta.size)) : page
  const pagingDisabled = submitting || pendingIds.length > 0

  async function onDelete(user: User) {
    if (window.confirm(STRINGS.user.deleteConfirm)) {
      const result = await dispatch(deleteUser(user.id))
      if (deleteUser.fulfilled.match(result)) {
        const previous = entities.length === 1 && page > PAGINATION.defaultPage
        void dispatch(fetchUsers(previous ? page - 1 : page))
      }
    }
  }

  return (
    <section className="card">
      <div className="section-head">
        <h2>{STRINGS.user.heading}</h2>
      </div>

      <ManagerForm onCreated={() => void dispatch(fetchUsers())} />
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
                <th>{STRINGS.user.access}</th>
                <th>{STRINGS.user.verifiedLabel}</th>
                <th>{STRINGS.user.createdLabel}</th>
                <th>{STRINGS.common.actions}</th>
              </tr>
            </thead>
            <tbody>
              {entities.map((user) => {
                const pending = pendingIds.includes(user.id)
                const isSelf = user.id === currentUser?.id
                return (
                  <tr key={user.id}>
                    <td data-label={STRINGS.user.usernameLabel}>{user.username}</td>
                    <td data-label={STRINGS.user.emailLabel}>{user.email}</td>
                    <td data-label={STRINGS.user.roleLabel}>
                      <Select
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
                    </td>
                    <td data-label={STRINGS.user.access}>
                      {user.role === USER_ROLE.manager && (
                        <BuildingPermissions user={user} pending={pending} />
                      )}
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
                        <Button
                          size="sm"
                          variant="danger"
                          /* An admin must not lock themselves out of the CMS. */
                          disabled={pending || isSelf}
                          onClick={() => void onDelete(user)}
                        >
                          {STRINGS.common.delete}
                        </Button>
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
