import { StrictMode } from 'react'
import { fireEvent, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, it, vi } from 'vitest'

import App from '../../App'
import { setAuthToken } from '../../api/client'
import { API_PREFIX, API_ROUTES, ERROR_CODE, HTTP_HEADER, HTTP_METHOD, ROUTE_PATH, STRINGS } from '../../constants'
import { renderWithStore, stubMemoryStorage } from '../../test/utils'

const copy = STRINGS.contractIntake
const labels = STRINGS.contract
const token = 'fixture+intake'
const expires_at = '2026-03-01T01:00:00Z'

function openIntake() {
  window.history.replaceState(null, '', `${ROUTE_PATH.contractIntake}#token=${encodeURIComponent(token)}`)
  return renderWithStore(<StrictMode><App /></StrictMode>)
}

afterEach(() => {
  setAuthToken(null)
  vi.unstubAllGlobals()
  window.history.replaceState(null, '', ROUTE_PATH.home)
})

it('opens a revision link without signing in and submits only the allowed personal fields', async () => {
  stubMemoryStorage()
  const policy = {
    version: '1.0',
    title: 'Chính sách xử lý thông tin hồ sơ thuê nhà',
    paragraphs: ['An Cư Home tiếp nhận hồ sơ.'],
    consent_label: 'Tôi đã đọc và đồng ý.',
  }
  const formData = { room_number: '101', reason: 'Vui lòng kiểm tra lại số CCCD.', expires_at, policy }
  let finish!: (response: Response) => void
  const fetcher = vi.fn(async (url: string, init: RequestInit) => {
    expect(url).toBe(`${API_PREFIX}${API_ROUTES.publicContractIntake}`)
    expect(window.location.hash).toBe('')
    const headers = new Headers(init.headers)
    expect(headers.get(HTTP_HEADER.contractIntakeToken)).toBe(token)
    expect(headers.has(HTTP_HEADER.authorization)).toBe(false)
    if (init.method === HTTP_METHOD.post) {
      return new Promise<Response>((resolve) => { finish = resolve })
    }
    return Response.json({ data: formData })
  })
  vi.stubGlobal('fetch', fetcher)
  const user = userEvent.setup()
  const { store } = openIntake()

  expect(await screen.findByText(formData.reason)).toBeVisible()
  expect(window.location.pathname).toBe(ROUTE_PATH.contractIntake)
  expect(window.location.search).toBe('')
  expect(window.location.hash).toBe('')
  expect(screen.queryByLabelText(labels.emailLabel)).toBeNull()
  expect(screen.queryByLabelText(labels.startLabel)).toBeNull()
  expect(screen.getByLabelText(labels.tenantNameLabel)).toHaveValue('')
  expect(store.getState().auth.user).toBeNull()
  // A storefront session on the same browser must not be forwarded to the public endpoint.
  setAuthToken('unrelated-fixture-session')
  await user.type(screen.getByLabelText(labels.tenantNameLabel), 'Khách thuê')
  await user.type(screen.getByLabelText(labels.idCardLabel), '111222333')
  await user.type(screen.getByLabelText(labels.phoneLabel), '0900000000')
  await user.type(screen.getByLabelText(labels.birthDateLabel), '1996-04-03')
  const submit = screen.getByRole('button', { name: copy.submit })
  const consent = screen.getByRole('checkbox', { name: policy.consent_label })
  expect(consent).not.toBeChecked()
  expect(screen.getByText(policy.paragraphs[0])).toBeVisible()
  await user.click(submit)
  expect(fetcher.mock.calls.some(([, init]) => init.method === HTTP_METHOD.post)).toBe(false)
  await user.click(consent)
  await user.click(submit)
  expect(submit).toBeDisabled()
  fireEvent.submit(submit.closest('form')!)
  const posts = fetcher.mock.calls.filter(([, init]) => init.method === HTTP_METHOD.post)
  expect(posts).toHaveLength(1)
  expect(JSON.parse(String(posts[0][1].body))).toEqual({
    consent_accepted: true,
    policy_version: policy.version,
    tenant_name: 'Khách thuê',
    tenant_id_card: '111222333',
    tenant_phone: '0900000000',
    tenant_birth_date: '1996-04-03T00:00:00.000Z',
    tenant_id_card_date: null,
    tenant_id_card_place: null,
    tenant_occupation: null,
    tenant_address: null,
  })
  finish(Response.json({ data: { message: copy.submitted } }))
  expect(await screen.findByText(copy.submitted)).toBeVisible()
  expect(screen.queryByRole('button', { name: copy.submit })).toBeNull()
  expect(JSON.stringify(store.getState())).not.toContain(token)
})

it('directs guests with an unusable link to the administrator', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => Response.json({
    error: { code: ERROR_CODE.notFound, message: 'Invalid link' },
  }, { status: 404 })))
  openIntake()
  expect(await screen.findByRole('alert')).toHaveTextContent(copy.invalid)
  expect(screen.queryByRole('button', { name: copy.submit })).toBeNull()
  expect(window.location.hash).toBe('')
})
