import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { STRINGS, VISIT_TIME_MAX, VISIT_TIME_MIN } from '../../constants'
import { renderWithStore } from '../../test/utils'
import { ContactForm } from './ContactForm'

afterEach(() => vi.unstubAllGlobals())

const CONFIRMATION = 'Đã nhận thông tin.'

describe('ContactForm', () => {
  it('submits the enquiry and shows the confirmation the API returned', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(Response.json({ data: { message: CONFIRMATION } }, { status: 201 }))
    vi.stubGlobal('fetch', fetchMock)

    renderWithStore(<ContactForm preselectedRoom={null} />)

    await userEvent.type(screen.getByLabelText(STRINGS.lead.nameLabel), 'Khach')
    await userEvent.type(screen.getByLabelText(STRINGS.lead.phoneLabel), '0900000000')
    await userEvent.click(
      screen.getByRole('button', { name: STRINGS.lead.submitAction }),
    )

    await waitFor(() => expect(screen.getByText(CONFIRMATION)).toBeInTheDocument())
    expect(fetchMock).toHaveBeenCalledOnce()
  })

  it('surfaces the backend message when the submission fails', async () => {
    const message = 'Số điện thoại không hợp lệ'
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json({ error: { code: 'BAD_REQUEST', message } }, { status: 400 }),
      ),
    )

    renderWithStore(<ContactForm preselectedRoom={null} />)

    await userEvent.type(screen.getByLabelText(STRINGS.lead.nameLabel), 'Khach')
    await userEvent.type(screen.getByLabelText(STRINGS.lead.phoneLabel), '0900000000')
    await userEvent.click(
      screen.getByRole('button', { name: STRINGS.lead.submitAction }),
    )

    await waitFor(() => expect(screen.getByText(message)).toBeInTheDocument())
  })
})

describe('ContactForm visit slot', () => {
  function stubOk() {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(Response.json({ data: { message: CONFIRMATION } }, { status: 201 }))
    vi.stubGlobal('fetch', fetchMock)
    return fetchMock
  }

  async function fillRequired() {
    await userEvent.type(screen.getByLabelText(STRINGS.lead.nameLabel), 'Khach')
    await userEvent.type(screen.getByLabelText(STRINGS.lead.phoneLabel), '0900000000')
  }

  function sentBody(fetchMock: ReturnType<typeof vi.fn>) {
    return JSON.parse(fetchMock.mock.calls[0][1].body as string)
  }

  it('sends the chosen visit date and time', async () => {
    const fetchMock = stubOk()
    renderWithStore(<ContactForm preselectedRoom={null} />)
    await fillRequired()
    await userEvent.type(screen.getByLabelText(STRINGS.lead.visitDateLabel), '2099-12-20')
    await userEvent.type(screen.getByLabelText(STRINGS.lead.visitTimeLabel), '09:30')
    await userEvent.click(screen.getByRole('button', { name: STRINGS.lead.submitAction }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledOnce())
    const body = sentBody(fetchMock)
    expect(body.visit_date).toBe('2099-12-20')
    expect(body.visit_time).toBe('09:30')
  })

  it('sends null when no visit slot is chosen', async () => {
    const fetchMock = stubOk()
    renderWithStore(<ContactForm preselectedRoom={null} />)
    await fillRequired()
    await userEvent.click(screen.getByRole('button', { name: STRINGS.lead.submitAction }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledOnce())
    const body = sentBody(fetchMock)
    expect(body.visit_date).toBeNull()
    expect(body.visit_time).toBeNull()
  })

  it('does not offer past dates or hours outside opening time', () => {
    renderWithStore(<ContactForm preselectedRoom={null} />)
    const now = new Date()
    const today = [
      now.getFullYear(),
      String(now.getMonth() + 1).padStart(2, '0'),
      String(now.getDate()).padStart(2, '0'),
    ].join('-')
    expect(screen.getByLabelText(STRINGS.lead.visitDateLabel)).toHaveAttribute('min', today)
    const time = screen.getByLabelText(STRINGS.lead.visitTimeLabel)
    expect(time).toHaveAttribute('min', VISIT_TIME_MIN)
    expect(time).toHaveAttribute('max', VISIT_TIME_MAX)
  })

  it('disables the time field until a date is chosen', async () => {
    renderWithStore(<ContactForm preselectedRoom={null} />)
    expect(screen.getByLabelText(STRINGS.lead.visitTimeLabel)).toBeDisabled()
    await userEvent.type(screen.getByLabelText(STRINGS.lead.visitDateLabel), '2099-12-20')
    expect(screen.getByLabelText(STRINGS.lead.visitTimeLabel)).toBeEnabled()
  })

  it('drops the time again when the date is cleared', async () => {
    const fetchMock = stubOk()
    renderWithStore(<ContactForm preselectedRoom={null} />)
    await fillRequired()
    const date = screen.getByLabelText(STRINGS.lead.visitDateLabel)
    await userEvent.type(date, '2099-12-20')
    await userEvent.type(screen.getByLabelText(STRINGS.lead.visitTimeLabel), '09:30')
    await userEvent.clear(date)
    await userEvent.click(screen.getByRole('button', { name: STRINGS.lead.submitAction }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledOnce())
    expect(sentBody(fetchMock).visit_time).toBeNull()
  })
})
