import { useRef, useState } from 'react'
import type { FormEvent } from 'react'

import { authApi } from '../../api/endpoints'
import { PASSWORD_MAX_BYTES, PASSWORD_MIN, STRINGS } from '../../constants'
import { useAppDispatch } from '../../store/hooks'
import { logout } from '../../store/slices/authSlice'
import { Button } from '../atoms'
import { FormField, Modal, Notice } from '../molecules'

const copy = STRINGS.changePassword

export function ChangePasswordDialog() {
  const dispatch = useAppDispatch()
  const trigger = useRef<HTMLButtonElement>(null)
  const requestInFlight = useRef(false)
  const [open, setOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function close() {
    setOpen(false)
    trigger.current?.focus()
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (requestInFlight.current) return

    const form = event.currentTarget
    const fields = new FormData(form)
    const payload = {
      current_password: String(fields.get('current_password') ?? ''),
      new_password: String(fields.get('new_password') ?? ''),
      confirm_password: String(fields.get('confirm_password') ?? ''),
    }
    if (payload.new_password !== payload.confirm_password) {
      setError(copy.mismatch)
      return
    }
    if (new TextEncoder().encode(payload.new_password).length > PASSWORD_MAX_BYTES) {
      setError(copy.tooLong)
      return
    }

    requestInFlight.current = true
    setSubmitting(true)
    setError(null)
    try {
      const { data } = await authApi.changePassword(payload)
      form.reset()
      dispatch(logout(data.message))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : STRINGS.errors.generic)
    } finally {
      requestInFlight.current = false
      setSubmitting(false)
    }
  }

  return (
    <>
      <Button
        ref={trigger}
        size="sm"
        variant="secondary"
        aria-haspopup="dialog"
        onClick={() => {
          setError(null)
          setOpen(true)
        }}
      >
        {copy.action}
      </Button>
      {open && (
        <Modal title={copy.action} onClose={close} busy={submitting}>
          <form className="stack" onSubmit={submit}>
            <FormField
              label={copy.currentLabel}
              name="current_password"
              type="password"
              autoComplete="current-password"
              autoFocus
              required
              disabled={submitting}
            />
            <FormField
              label={copy.newLabel}
              name="new_password"
              type="password"
              autoComplete="new-password"
              minLength={PASSWORD_MIN}
              required
              disabled={submitting}
            />
            <FormField
              label={copy.confirmLabel}
              name="confirm_password"
              type="password"
              autoComplete="new-password"
              required
              disabled={submitting}
            />
            {error && <Notice message={error} tone="danger" />}
            <Button type="submit" variant="primary" loading={submitting} loadingLabel={STRINGS.common.saving}>
              {copy.action}
            </Button>
          </form>
        </Modal>
      )}
    </>
  )
}
