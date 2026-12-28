import { useState } from 'react'
import type { FormEvent } from 'react'

import { SLICE, STRINGS, USER_ROLE } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { createManager } from '../../store/slices/usersSlice'
import { Button } from '../atoms'
import { FormField, Notice } from '../molecules'

export function ManagerForm({ onCreated }: { onCreated?: () => void }) {
  const dispatch = useAppDispatch()
  const { submitting, creationError } = useAppSelector((state) => state[SLICE.users])
  const role = useAppSelector((state) => state[SLICE.auth].user?.role)
  const [form, setForm] = useState({ username: '', email: '', password: '' })
  const [created, setCreated] = useState(false)

  if (role !== USER_ROLE.admin) return null

  function update(field: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [field]: value }))
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (submitting) return
    setCreated(false)
    const result = await dispatch(createManager(form))
    if (createManager.fulfilled.match(result)) {
      setForm({ username: '', email: '', password: '' })
      setCreated(true)
      onCreated?.()
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit}>
      {creationError && <Notice message={creationError} tone="danger" />}
      {created && <Notice message={STRINGS.user.managerCreated} tone="success" />}
      <FormField
        label={STRINGS.auth.usernameLabel}
        name="username"
        value={form.username}
        placeholder={STRINGS.auth.usernamePlaceholder}
        required
        disabled={submitting}
        onChange={(event) => update('username', event.target.value)}
      />
      <FormField
        label={STRINGS.auth.emailLabel}
        name="email"
        type="email"
        value={form.email}
        placeholder={STRINGS.auth.emailPlaceholder}
        required
        disabled={submitting}
        onChange={(event) => update('email', event.target.value)}
      />
      <FormField
        label={STRINGS.auth.passwordLabel}
        name="password"
        type="password"
        autoComplete="new-password"
        value={form.password}
        placeholder={STRINGS.auth.passwordPlaceholder}
        required
        disabled={submitting}
        onChange={(event) => update('password', event.target.value)}
      />

      <Button
        type="submit"
        variant="primary"
        loading={submitting}
        loadingLabel={STRINGS.common.saving}
      >
        {STRINGS.user.createManager}
      </Button>
    </form>
  )
}
