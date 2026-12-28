import { useEffect } from 'react'
import type { ReactNode } from 'react'

import { ACCESS_DENIED_EVENT, SLICE, STATUS, STRINGS, USER_ROLE } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { fetchMe } from '../../store/slices/authSlice'
import { fetchBuildings } from '../../store/slices/buildingsSlice'
import { Button, Spinner } from '../atoms'
import { Notice } from '../molecules'
import { AdminLayout } from '../templates'
import { AdminSidebar } from './AdminSidebar'

export function AdminShell({ children }: { children: ReactNode }) {
  const dispatch = useAppDispatch()
  const { user, status: session } = useAppSelector((state) => state[SLICE.auth])
  const { status, entities, error } = useAppSelector((state) => state[SLICE.buildings])

  useEffect(() => {
    if (status === STATUS.idle && session === STATUS.succeeded) void dispatch(fetchBuildings())
  }, [dispatch, session, status])

  useEffect(() => {
    function refresh() {
      void dispatch(fetchMe())
    }
    window.addEventListener('focus', refresh)
    window.addEventListener(ACCESS_DENIED_EVENT, refresh)
    return () => {
      window.removeEventListener('focus', refresh)
      window.removeEventListener(ACCESS_DENIED_EVENT, refresh)
    }
  }, [dispatch])

  const loading = session === STATUS.loading || status === STATUS.idle || status === STATUS.loading
  const empty = user?.role === USER_ROLE.manager && !entities.length
  // Don't mount any data screen before the first successful sync. During a
  // same-session refresh, keep drafts mounted but invisible until it completes.
  if (loading && !entities.length) return <Spinner label={STRINGS.common.loading} />

  return (
    <>
      {loading && <Spinner label={STRINGS.common.loading} />}
      <div hidden={loading}>
        <AdminLayout sidebar={<AdminSidebar />}>
          {status === STATUS.failed ? (
            <>
              <Notice message={error ?? STRINGS.errors.generic} tone="danger" />
              <Button onClick={() => void dispatch(fetchMe())}>{STRINGS.common.retry}</Button>
            </>
          ) : empty ? (
            <Notice message={STRINGS.user.noBuildings} />
          ) : children}
        </AdminLayout>
      </div>
    </>
  )
}
