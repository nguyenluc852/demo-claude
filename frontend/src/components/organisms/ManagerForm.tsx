import { useState } from 'react'
import type { FormEvent } from 'react'

import { SLICE, STATUS, STRINGS } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { createManager, fetchUsers } from '../../store/slices/usersSlice'
import { Button } from '../atoms'
import { FormField } from '../molecules'

export function ManagerForm() {
  const dispatch = useAppDispatch()
  const { submitting, status } = useAppSelector((state) => state[SLICE.users])
  const [form, setForm] = useState({ username: '', email: '', password: '' })

  function update(field: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [field]: value }))
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (submitting || status !== STATUS.succeeded) return
    const result = await dispatch(createManager(form))
    if (createManager.fulfilled.match(result)) {
      setForm({ username: '', email: '', password: '' })
      void dispatch(fetchUsers())
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit}>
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
        disabled={status !== STATUS.succeeded}
        loading={submitting}
        loadingLabel={STRINGS.common.saving}
      >
        {STRINGS.user.createManager}
      </Button>
    </form>
  )
}
