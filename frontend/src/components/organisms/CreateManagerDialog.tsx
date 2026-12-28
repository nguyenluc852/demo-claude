import { useRef, useState } from 'react'

import { SLICE, STRINGS, USER_ROLE } from '../../constants'
import { useAppSelector } from '../../store/hooks'
import { Button } from '../atoms'
import { Modal, Notice } from '../molecules'
import { ManagerForm } from './ManagerForm'

export function CreateManagerDialog({ onCreated }: { onCreated?: () => void }) {
  const isAdmin = useAppSelector((state) => state[SLICE.auth].user?.role === USER_ROLE.admin)
  const submitting = useAppSelector((state) => state[SLICE.users].submitting)
  const trigger = useRef<HTMLButtonElement>(null)
  const [open, setOpen] = useState(false)
  const [created, setCreated] = useState(false)

  if (!isAdmin) return null

  function close() {
    setOpen(false)
    trigger.current?.focus()
  }

  return (
    <div className="toolbar">
      <Button
        ref={trigger}
        size="sm"
        variant="secondary"
        aria-haspopup="dialog"
        onClick={() => {
          setCreated(false)
          setOpen(true)
        }}
      >
        {STRINGS.user.createManager}
      </Button>
      {created && <Notice message={STRINGS.user.managerCreated} tone="success" />}
      {open && (
        <Modal title={STRINGS.user.createManager} busy={submitting} onClose={close}>
          <ManagerForm
            onCreated={() => {
              setCreated(true)
              close()
              onCreated?.()
            }}
          />
        </Modal>
      )}
    </div>
  )
}
