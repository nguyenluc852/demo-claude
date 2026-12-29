import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useLocation } from 'react-router-dom'

import { ApiError } from '../../api/client'
import { publicContractIntakeApi } from '../../api/endpoints'
import { QUERY_PARAM, STATUS, STRINGS } from '../../constants'
import { CONTRACT_INTAKE_FIELDS } from '../../constants/contractIntakeFields'
import type { ContractIntakeSubmission, ContractIntakeSubmissionRequest, PublicContractIntake } from '../../types/models'
import { formatDateTime } from '../../utils/format'
import { Button, Spinner } from '../atoms'
import { FormField, Notice } from '../molecules'

const copy = STRINGS.contractIntake

type LinkState =
  | { status: typeof STATUS.loading }
  | { status: typeof STATUS.succeeded; details: PublicContractIntake }
  | { status: typeof STATUS.failed; message: string; retryable: boolean }

function isInvalidLink(error: unknown) {
  return error instanceof ApiError && [401, 403, 404, 410].includes(error.status)
}

function IntakeForm() {
  const token = useRef<string | null>(null)
  const [link, setLink] = useState<LinkState>({ status: STATUS.loading })
  const [attempt, setAttempt] = useState(0)
  const [formError, setFormError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const requestInFlight = useRef(false)
  const [submitted, setSubmitted] = useState(false)

  // Preserve the router's history state and remove the fragment before the request.
  useLayoutEffect(() => {
    const { pathname, search, hash } = window.location
    if (hash) {
      token.current = new URLSearchParams(hash.slice(1)).get(QUERY_PARAM.token)
      window.history.replaceState(window.history.state, '', pathname + search)
    }
  }, [])

  useEffect(() => {
    const value = token.current
    if (!value) {
      setLink({ status: STATUS.failed, message: copy.invalid, retryable: false })
      return
    }

    const controller = new AbortController()
    void publicContractIntakeApi.get(value, controller.signal).then(({ data }) => {
      if (!controller.signal.aborted) setLink({ status: STATUS.succeeded, details: data })
    }).catch((cause: unknown) => {
      if (controller.signal.aborted) return
      const invalid = isInvalidLink(cause)
      if (invalid) token.current = null
      setLink({
        status: STATUS.failed,
        message: invalid ? copy.invalid : cause instanceof Error ? cause.message : STRINGS.errors.generic,
        retryable: !invalid,
      })
    })
    return () => controller.abort()
  }, [attempt])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = token.current
    if (!value || requestInFlight.current || link.status !== STATUS.succeeded) return

    const form = event.currentTarget
    const fields = new FormData(form)
    if (fields.get('consent_accepted') !== 'on') {
      setFormError(copy.consentRequired)
      return
    }
    const read = (name: keyof ContractIntakeSubmission) => String(fields.get(name) ?? '').trim()
    const date = (name: keyof ContractIntakeSubmission) => {
      const input = read(name)
      return input ? new Date(input).toISOString() : null
    }
    const payload: ContractIntakeSubmissionRequest = {
      consent_accepted: true,
      policy_version: link.details.policy.version,
      tenant_name: read('tenant_name'),
      tenant_id_card: read('tenant_id_card'),
      tenant_id_card_date: date('tenant_id_card_date'),
      tenant_id_card_place: read('tenant_id_card_place') || null,
      tenant_birth_date: date('tenant_birth_date'),
      tenant_address: read('tenant_address') || null,
      tenant_occupation: read('tenant_occupation') || null,
      tenant_phone: read('tenant_phone'),
    }

    requestInFlight.current = true
    setSubmitting(true)
    setFormError(null)
    try {
      await publicContractIntakeApi.submit(value, payload)
      token.current = null
      form.reset()
      setSubmitted(true)
    } catch (cause) {
      if (isInvalidLink(cause)) {
        token.current = null
        setLink({ status: STATUS.failed, message: copy.invalid, retryable: false })
      } else {
        setFormError(cause instanceof Error ? cause.message : STRINGS.errors.generic)
      }
    } finally {
      requestInFlight.current = false
      setSubmitting(false)
    }
  }

  return (
    <section className="auth-card contract-intake-card">
      <h1>{copy.publicHeading}</h1>
      {submitted ? (
        <Notice message={copy.submitted} tone="success" />
      ) : link.status === STATUS.loading ? (
        <Spinner label={STRINGS.common.loading} />
      ) : link.status === STATUS.failed ? (
        <>
          <Notice message={link.message} tone="danger" />
          {link.retryable && (
            <Button onClick={() => { setLink({ status: STATUS.loading }); setAttempt(attempt + 1) }}>
              {STRINGS.common.retry}
            </Button>
          )}
        </>
      ) : (
        <>
          <div>
            {STRINGS.contract.roomLabel} <strong className="num">{link.details.room_number ?? STRINGS.common.unknown}</strong>
          </div>
          <div>{copy.expiresAt} <time className="num" dateTime={link.details.expires_at}>{formatDateTime(link.details.expires_at)}</time></div>
          {link.details.reason && <Notice message={link.details.reason} />}
          <form onSubmit={submit}>
            <div className="field-row">
              {CONTRACT_INTAKE_FIELDS.map((field) => <FormField key={field.name} {...field} disabled={submitting} />)}
            </div>
            <div className="stack">
              <section className="card" aria-label={link.details.policy.title}>
                <h2>{link.details.policy.title}</h2>
                <p>{copy.policyVersion(link.details.policy.version)}</p>
                {link.details.policy.paragraphs.map((paragraph) => <p key={paragraph}>{paragraph}</p>)}
              </section>
              <label className="field checkbox-field">
                <input type="checkbox" name="consent_accepted" required disabled={submitting} />
                <span>{link.details.policy.consent_label}</span>
              </label>
            </div>
            {formError && <Notice message={formError} tone="danger" />}
            <Button type="submit" variant="primary" loading={submitting} loadingLabel={STRINGS.common.submitting}>
              {copy.submit}
            </Button>
          </form>
        </>
      )}
    </section>
  )
}

export function PublicContractIntakeForm() {
  const { key } = useLocation()
  return <IntakeForm key={key} />
}
