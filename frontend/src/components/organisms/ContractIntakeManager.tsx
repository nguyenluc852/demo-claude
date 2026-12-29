import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'

import { contractIntakesApi } from '../../api/endpoints'
import { CONTRACT_INTAKE_STATUS, PAGINATION, SLICE, STATUS, STRINGS } from '../../constants'
import { CONTRACT_INTAKE_FIELDS } from '../../constants/contractIntakeFields'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { fetchContractRooms, fetchContracts } from '../../store/slices/contractsSlice'
import type { PageResponse } from '../../types/api'
import type { Contract, ContractIntake, ContractIntakeApproval, ContractIntakeLink, ContractIntakeStatus } from '../../types/models'
import { formatDate, formatDateTime } from '../../utils/format'
import { CONTRACT_INTAKE_STATUS_OPTIONS, contractIntakeStatusLabel, contractIntakeStatusTone } from '../../utils/labels'
import { Button, Spinner } from '../atoms'
import { EmptyState, FormField, Modal, Notice, SelectField, StatusBadge, TextareaField } from '../molecules'
import { ContractIntakeTerms } from './ContractIntakeTerms'
import { useBuildingAccess } from './useBuildingAccess'

const copy = STRINGS.contractIntake
const labels = STRINGS.contract
const states = CONTRACT_INTAKE_STATUS
const statusOptions = [['', copy.allStatuses], ...CONTRACT_INTAKE_STATUS_OPTIONS] as const

type Dialog =
  | { kind: 'invite' }
  | { kind: 'detail'; id: string; intake?: ContractIntake }
  | { kind: 'link'; result: ContractIntakeLink }
  | { kind: 'approved'; contract: Contract }

type Action = 'invite' | 'detail' | 'requestRevision' | 'reissue' | 'cancel' | 'approve'

function errorMessage(cause: unknown) {
  return cause instanceof Error ? cause.message : STRINGS.errors.generic
}

function IssuedLink({ result }: { result: ContractIntakeLink }) {
  const input = useRef<HTMLInputElement>(null)
  const [feedback, setFeedback] = useState<string | null>(null)
  const [copying, setCopying] = useState(false)
  const url = new URL(result.link, window.location.origin).href

  async function copyLink() {
    setCopying(true)
    try {
      await navigator.clipboard.writeText(url)
      setFeedback(copy.copied)
    } catch {
      setFeedback(copy.manualCopy)
      input.current?.focus()
      input.current?.select()
    } finally {
      setCopying(false)
    }
  }

  return (
    <div className="stack">
      <Notice message={result.email_sent ? copy.emailSent : copy.emailFailed} tone={result.email_sent ? 'success' : 'default'} />
      <FormField
        ref={input}
        label={copy.link}
        name="issued_intake_link"
        value={url}
        readOnly
        onFocus={(event) => event.currentTarget.select()}
      />
      <div className="toolbar">
        <Button loading={copying} onClick={() => void copyLink()}>{copy.copyLink}</Button>
      </div>
      {feedback && <Notice message={feedback} />}
    </div>
  )
}

function StaffIntakes() {
  const dispatch = useAppDispatch()
  const { buildingId, buildingName, canEdit, canCreate } = useBuildingAccess()
  const { availableRooms, roomsStatus, roomsError } = useAppSelector((state) => state[SLICE.contracts])
  const [filter, setFilter] = useState<ContractIntakeStatus | ''>('')
  const [page, setPage] = useState<number>(PAGINATION.defaultPage)
  const [list, setList] = useState<PageResponse<ContractIntake> | null>(null)
  const [loadingList, setLoadingList] = useState(true)
  const [listError, setListError] = useState<string | null>(null)
  const [listRevision, setListRevision] = useState(0)
  const [dialog, setDialog] = useState<Dialog | null>(null)
  const [dialogError, setDialogError] = useState<string | null>(null)
  const [pending, setPending] = useState<Action | null>(null)
  const inFlight = useRef(false)
  const [roomId, setRoomId] = useState('')
  const [reason, setReason] = useState('')
  const [editingReason, setEditingReason] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    void contractIntakesApi.list(filter, page, PAGINATION.defaultSize, controller.signal).then((response) => {
      if (controller.signal.aborted) return
      const last = Math.max(PAGINATION.defaultPage, Math.ceil(response.meta.total / response.meta.size))
      if (page > last) {
        setPage(last)
        return
      }
      setList(response)
      setLoadingList(false)
    }).catch((cause: unknown) => {
      if (controller.signal.aborted) return
      setListError(errorMessage(cause))
      setLoadingList(false)
    })
    return () => controller.abort()
  }, [filter, page, listRevision])

  function roomLabel(item: { room_number: string | null; building_id: string | null }) {
    const number = item.room_number ?? STRINGS.common.unknown
    const building = buildingName(item.building_id)
    return building ? `${number} · ${building}` : number
  }

  const roomOptions = availableRooms
    .filter((room) => canEdit(room.building_id) && (!buildingId || room.building_id === buildingId))
    .map((room) => [room.id, roomLabel(room)] as const)
  const roomReady = roomsStatus === STATUS.succeeded && roomOptions.some(([id]) => id === roomId)
  const busy = pending !== null

  function refreshList() {
    setLoadingList(true)
    setListError(null)
    setListRevision((current) => current + 1)
  }

  async function run(action: Action, request: () => Promise<void>) {
    if (inFlight.current) return
    inFlight.current = true
    setPending(action)
    setDialogError(null)
    try {
      await request()
      if (action !== 'detail') refreshList()
    } catch (cause) {
      setDialogError(errorMessage(cause))
    } finally {
      inFlight.current = false
      setPending(null)
    }
  }

  function openInvite() {
    setRoomId('')
    setDialogError(null)
    setDialog({ kind: 'invite' })
  }

  function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!roomReady) return
    const email = String(new FormData(event.currentTarget).get('intake_email') ?? '').trim()
    void run('invite', async () => {
      const { data } = await contractIntakesApi.invite({ room_id: roomId, email })
      setDialog({ kind: 'link', result: data })
    })
  }

  function openDetail(id: string) {
    if (inFlight.current) return
    setDialog({ kind: 'detail', id })
    setReason('')
    setEditingReason(false)
    void run('detail', async () => {
      const { data } = await contractIntakesApi.detail(id)
      setDialog({ kind: 'detail', id, intake: data })
    })
  }

  function revise(event: FormEvent, intake: ContractIntake) {
    event.preventDefault()
    const message = reason.trim()
    if (!message) return
    void run('requestRevision', async () => {
      const { data } = await contractIntakesApi.requestRevision(intake.id, {
        revision: intake.revision,
        reason: message,
      })
      setDialog({ kind: 'link', result: data })
    })
  }

  function reissue(intake: ContractIntake) {
    void run('reissue', async () => {
      const { data } = await contractIntakesApi.reissue(intake.id, intake.revision)
      setDialog({ kind: 'link', result: data })
    })
  }

  function cancel(intake: ContractIntake) {
    if (!window.confirm(copy.cancelConfirm)) return
    void run('cancel', async () => {
      const { data } = await contractIntakesApi.cancel(intake.id, intake.revision)
      setDialog({ kind: 'detail', id: data.id, intake: data })
      setEditingReason(false)
    })
  }

  function approve(intake: ContractIntake, payload: ContractIntakeApproval) {
    void run('approve', async () => {
      const { data } = await contractIntakesApi.approve(intake.id, payload).catch(async (cause: unknown) => {
        // A business rejection can move the intake back to submitted with a new revision.
        const latest = await contractIntakesApi.detail(intake.id).catch(() => null)
        if (latest?.data.status === states.submitted) {
          setDialog({ kind: 'detail', id: intake.id, intake: latest.data })
        }
        throw cause
      })
      setDialog({ kind: 'approved', contract: data })
      void dispatch(fetchContracts())
      void dispatch(fetchContractRooms(buildingId))
    })
  }

  const detail = dialog?.kind === 'detail' ? dialog.intake : undefined
  const canReissue = detail?.status === states.invited || detail?.status === states.needsRevision
  const submitted = detail?.status === states.submitted
  const dialogTitle = dialog?.kind === 'invite' ? copy.invite
    : dialog?.kind === 'link' ? copy.link : copy.detail

  return (
    <section className="card intake-management">
      <div className="section-head">
        <h2>{copy.heading}</h2>
        {canCreate && <Button size="sm" variant="accent" onClick={openInvite}>{copy.invite}</Button>}
      </div>
      <div className="toolbar intake-filters">
        <SelectField
          label={labels.statusLabel}
          name="intake_status"
          value={filter}
          options={statusOptions}
          disabled={loadingList}
          onChange={(value) => {
            setFilter(value as ContractIntakeStatus | '')
            setPage(PAGINATION.defaultPage)
            refreshList()
          }}
        />
        <Button loading={loadingList} loadingLabel={STRINGS.common.loading} onClick={refreshList}>
          {copy.refresh}
        </Button>
      </div>
      {listError && <Notice message={listError} tone="danger" />}
      {loadingList && <Spinner label={STRINGS.common.loading} />}
      {!loadingList && !listError && list && (
        list.data.length === 0 ? <EmptyState message={copy.empty} /> : (
          <>
            <div className="table-scroll table-cards">
              <table>
                <thead>
                  <tr>
                    <th>{labels.roomLabel}</th>
                    <th>{labels.emailLabel}</th>
                    <th>{labels.statusLabel}</th>
                    <th>{copy.submittedAt}</th>
                    <th>{STRINGS.common.actions}</th>
                  </tr>
                </thead>
                <tbody>
                  {list.data.map((item) => (
                    <tr key={item.id}>
                      <td data-label={labels.roomLabel}><strong className="num">{roomLabel(item)}</strong></td>
                      <td data-label={labels.emailLabel}>{item.email}</td>
                      <td data-label={labels.statusLabel}>
                        <StatusBadge label={contractIntakeStatusLabel(item.status)} tone={contractIntakeStatusTone(item.status)} />
                      </td>
                      <td className="num" data-label={copy.submittedAt}>
                        {item.status === states.submitted ? formatDateTime(item.updated_at) : STRINGS.common.unknown}
                      </td>
                      <td>
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-haspopup="dialog"
                          loading={pending === 'detail' && dialog?.kind === 'detail' && dialog.id === item.id}
                          loadingLabel={STRINGS.common.loading}
                          disabled={busy}
                          onClick={() => openDetail(item.id)}
                        >
                          {copy.detail}
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {list.meta.total > list.meta.size && (
              <div className="toolbar">
                <Button disabled={page === PAGINATION.defaultPage} onClick={() => { setPage(page - 1); refreshList() }}>
                  {copy.previous}
                </Button>
                <span className="num">{list.meta.page} / {Math.ceil(list.meta.total / list.meta.size)}</span>
                <Button disabled={page * list.meta.size >= list.meta.total} onClick={() => { setPage(page + 1); refreshList() }}>
                  {copy.next}
                </Button>
              </div>
            )}
          </>
        )
      )}
      {dialog && (
        <Modal
          title={dialogTitle} busy={busy}
          busyLabel={pending === 'detail' ? STRINGS.common.loading : STRINGS.common.saving}
          onClose={() => setDialog(null)}
        >
          <div className="stack">
            {dialogError && <Notice message={dialogError} tone="danger" />}
            {dialog.kind === 'invite' && (
              <form className="stack" onSubmit={invite}>
                {roomsError && <Notice message={roomsError} tone="danger" />}
                {roomsStatus === STATUS.succeeded && roomOptions.length === 0 && <Notice message={copy.noRooms} />}
                <SelectField
                  label={labels.roomLabel} name="intake_room" placeholder={labels.selectRoom}
                  value={roomId} options={roomOptions} onChange={setRoomId}
                  required disabled={busy || roomsStatus !== STATUS.succeeded}
                />
                {roomsStatus === STATUS.failed && (
                  <div className="toolbar">
                    <Button onClick={() => void dispatch(fetchContractRooms(buildingId))}>
                      {STRINGS.common.retry}
                    </Button>
                  </div>
                )}
                <FormField label={labels.emailLabel} name="intake_email" type="email" required disabled={busy} />
                <Button type="submit" variant="primary" loading={pending === 'invite'} disabled={!roomReady} loadingLabel={STRINGS.common.submitting}>
                  {copy.invite}
                </Button>
              </form>
            )}
            {dialog.kind === 'link' && <IssuedLink result={dialog.result} />}
            {dialog.kind === 'approved' && (
              <>
                <Notice message={copy.approvalSuccess} tone="success" />
                <dl>
                  <dt>{copy.contractReference}</dt>
                  <dd className="num">{dialog.contract.id}</dd>
                  <dt>{labels.roomLabel}</dt>
                  <dd className="num">{roomLabel(dialog.contract)}</dd>
                  <dt>{labels.tenantNameLabel}</dt>
                  <dd>{dialog.contract.tenant_name}</dd>
                </dl>
              </>
            )}
            {dialog.kind === 'detail' && dialogError && (
              <div className="toolbar">
                <Button loading={pending === 'detail'} onClick={() => openDetail(dialog.id)}>{copy.refreshDetail}</Button>
              </div>
            )}
            {detail && (
              <>
                <div className="toolbar">
                  <strong className="num">{roomLabel(detail)}</strong>
                  <span>{detail.email}</span>
                  <StatusBadge label={contractIntakeStatusLabel(detail.status)} tone={contractIntakeStatusTone(detail.status)} />
                </div>
                <dl className="field-row">
                  <div>
                    <dt>{copy.updatedAt}</dt>
                    <dd className="num">{formatDateTime(detail.updated_at)}</dd>
                  </div>
                  {canReissue && detail.expires_at && (
                    <div>
                      <dt>{copy.expiresAt}</dt>
                      <dd className="num">{formatDateTime(detail.expires_at)}</dd>
                    </div>
                  )}
                  {detail.status === states.approved && detail.contract_id && (
                    <div>
                      <dt>{copy.contractReference}</dt>
                      <dd className="num">{detail.contract_id}</dd>
                    </div>
                  )}
                  {detail.submission && CONTRACT_INTAKE_FIELDS.map(({ name, label, type }) => {
                    const value = detail.submission?.[name]
                    return (
                      <div key={name}>
                        <dt>{label}</dt>
                        <dd className={type || name === 'tenant_id_card' ? 'num' : undefined}>
                          {type === 'date' ? formatDate(value ?? null) : value || STRINGS.common.unknown}
                        </dd>
                      </div>
                    )
                  })}
                </dl>
                {!!detail.consent_history?.length && (
                  <section className="stack">
                    <h3>{copy.consentHistory}</h3>
                    {detail.consent_history.map((entry) => (
                      <details key={entry.submission_revision}>
                        <summary>
                          {entry.tenant_name} · {entry.email} · {formatDateTime(entry.accepted_at)}
                          {' · '}{copy.policyVersion(entry.policy.version)}
                        </summary>
                        <p>{entry.policy.title}</p>
                        {entry.policy.paragraphs.map((paragraph) => <p key={paragraph}>{paragraph}</p>)}
                        <p>{entry.policy.consent_label}</p>
                      </details>
                    ))}
                  </section>
                )}
                {detail.reason && <Notice message={detail.reason} />}
                <div className="toolbar">
                  {submitted && (
                    <Button disabled={busy} aria-expanded={editingReason} onClick={() => setEditingReason(!editingReason)}>
                      {copy.requestRevision}
                    </Button>
                  )}
                  {canReissue && (
                    <Button loading={pending === 'reissue'} disabled={busy} loadingLabel={STRINGS.common.submitting} onClick={() => reissue(detail)}>
                      {copy.reissue}
                    </Button>
                  )}
                  {(canReissue || submitted) && (
                    <Button variant="danger" loading={pending === 'cancel'} disabled={busy} loadingLabel={STRINGS.common.saving} onClick={() => cancel(detail)}>
                      {copy.cancel}
                    </Button>
                  )}
                </div>
                {submitted && editingReason && (
                  <form className="stack" onSubmit={(event) => revise(event, detail)}>
                    <TextareaField label={copy.reason} name="intake_reason" required value={reason} disabled={busy} onChange={(event) => setReason(event.target.value)} />
                    <div className="toolbar">
                      <Button
                        type="submit" variant="primary" loading={pending === 'requestRevision'}
                        disabled={busy || !reason.trim()} loadingLabel={STRINGS.common.submitting}
                      >
                        {copy.requestRevision}
                      </Button>
                    </div>
                  </form>
                )}
                {submitted && !editingReason && (
                  <ContractIntakeTerms
                    key={detail.id} revision={detail.revision} busy={busy} approving={pending === 'approve'}
                    onApprove={(payload) => approve(detail, payload)}
                  />
                )}
              </>
            )}
          </div>
        </Modal>
      )}
    </section>
  )
}

export function ContractIntakeManager() {
  const { admin, editable } = useBuildingAccess()
  return admin || editable.length > 0 ? <StaffIntakes /> : null
}
