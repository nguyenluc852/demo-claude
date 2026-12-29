import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { CONTACT_FORM_ANCHOR, CONTACT_TEL, SLICE, STRINGS, VISIT_TIME_MAX, VISIT_TIME_MIN } from '../../constants'
import { useAppDispatch, useAppSelector } from '../../store/hooks'
import { clearLeadMessage, submitLead } from '../../store/slices/publicSlice'
import type { PublicRoom } from '../../types/models'
import { Button, Icon, Text } from '../atoms'
import { FormField, MapEmbed, Notice, TextareaField } from '../molecules'

interface ContactFormProps {
  /** Set when the visitor arrived here from a room's "book this room" button. */
  preselectedRoom: PublicRoom | null
}

const EMPTY = { name: '', phone: '', email: '', message: '', visit_date: '', visit_time: '' }

/** Local `YYYY-MM-DD` for the date input's `min`; toISOString would be UTC. */
function today(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

export function ContactForm({ preselectedRoom }: ContactFormProps) {
  const dispatch = useAppDispatch()
  const { submitting, leadMessage, leadError } = useAppSelector((state) => state[SLICE.publicSite])
  const [form, setForm] = useState(EMPTY)
  const contactPhone = preselectedRoom?.contact_phone || STRINGS.home.contactPhone
  const tel = preselectedRoom?.contact_phone?.replace(/[^+0-9]/g, '')

  useEffect(() => {
    if (preselectedRoom) {
      setForm((current) => ({
        ...current,
        message: `${STRINGS.room.bookThisRoom}: ${preselectedRoom.room_number}`,
      }))
    }
  }, [preselectedRoom])

  function update(field: keyof typeof EMPTY, value: string) {
    setForm((current) => ({
      ...current,
      [field]: value,
      // The API rejects a time without a date, so clearing the date clears the time.
      ...(field === 'visit_date' && !value ? { visit_time: '' } : {}),
    }))
    if (leadMessage) {
      dispatch(clearLeadMessage())
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    const result = await dispatch(
      submitLead({
        name: form.name,
        phone: form.phone,
        email: form.email || null,
        message: form.message || null,
        visit_date: form.visit_date || null,
        visit_time: form.visit_time || null,
        room_id: preselectedRoom?.id ?? null,
      }),
    )
    if (submitLead.fulfilled.match(result)) {
      setForm(EMPTY)
    }
  }

  return (
    <section className="site-section contact-section" id={CONTACT_FORM_ANCHOR}>
      <div className="site-wrap">
        <h2>{STRINGS.home.contactHeading}</h2>
        <p>{STRINGS.home.contactBody}</p>

        <div className="contact-layout">
          <form className="card stack" onSubmit={onSubmit}>
            <FormField
              label={STRINGS.lead.nameLabel}
              name="lead-name"
              value={form.name}
              placeholder={STRINGS.lead.namePlaceholder}
              required
              disabled={submitting}
              onChange={(event) => update('name', event.target.value)}
            />
            <FormField
              label={STRINGS.lead.phoneLabel}
              name="lead-phone"
              value={form.phone}
              placeholder={STRINGS.lead.phonePlaceholder}
              required
              disabled={submitting}
              onChange={(event) => update('phone', event.target.value)}
            />
            <FormField
              label={STRINGS.lead.emailLabel}
              name="lead-email"
              type="email"
              value={form.email}
              placeholder={STRINGS.lead.emailPlaceholder}
              disabled={submitting}
              onChange={(event) => update('email', event.target.value)}
            />
            <div className="field-row">
              <FormField
                label={STRINGS.lead.visitDateLabel}
                name="lead-visit-date"
                type="date"
                value={form.visit_date}
                min={today()}
                disabled={submitting}
                onChange={(event) => update('visit_date', event.target.value)}
              />
              <FormField
                label={STRINGS.lead.visitTimeLabel}
                name="lead-visit-time"
                type="time"
                value={form.visit_time}
                min={VISIT_TIME_MIN}
                max={VISIT_TIME_MAX}
                disabled={submitting || !form.visit_date}
                onChange={(event) => update('visit_time', event.target.value)}
              />
            </div>
            <Text tone="muted">{STRINGS.lead.visitHint}</Text>
            <TextareaField
              label={STRINGS.lead.messageLabel}
              name="lead-message"
              value={form.message}
              placeholder={STRINGS.lead.messagePlaceholder}
              disabled={submitting}
              onChange={(event) => update('message', event.target.value)}
            />

            {leadError ? <Notice message={leadError} tone="danger" /> : null}
            {leadMessage ? <Notice message={leadMessage} tone="success" /> : null}

            <Button
              type="submit"
              variant="accent"
              loading={submitting}
              loadingLabel={STRINGS.common.submitting}
            >
              {STRINGS.lead.submitAction}
            </Button>
          </form>

          <aside className="contact-info">
            <dl>
              <div>
                <dt>
                  <Icon name="pin" />
                  {STRINGS.home.contactAddressLabel}
                </dt>
                <dd>{STRINGS.home.contactAddress}</dd>
              </div>
              <div>
                <dt>
                  <Icon name="phone" />
                  {STRINGS.home.contactPhoneLabel}
                </dt>
                <dd>
                  <a className="num" href={tel ? `tel:${tel}` : CONTACT_TEL}>
                    {contactPhone}
                  </a>
                </dd>
              </div>
              <div>
                <dt>
                  <Icon name="clock" />
                  {STRINGS.home.contactHoursLabel}
                </dt>
                <dd className="num">{STRINGS.home.contactHours}</dd>
              </div>
            </dl>
            <MapEmbed address={STRINGS.home.contactAddress} />
            <p className="contact-promise">
              <Icon name="check" />
              {STRINGS.home.contactPromise}
            </p>
          </aside>
        </div>
      </div>
    </section>
  )
}
