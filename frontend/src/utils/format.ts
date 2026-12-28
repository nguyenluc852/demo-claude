import { CURRENCY, LOCALE, STRINGS } from '../constants'

const currencyFormatter = new Intl.NumberFormat(LOCALE, {
  style: 'currency',
  currency: CURRENCY,
  maximumFractionDigits: 0,
})

const numberFormatter = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 })

const dateFormatter = new Intl.DateTimeFormat(LOCALE, {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
})

const dateTimeFormatter = new Intl.DateTimeFormat(LOCALE, {
  dateStyle: 'short',
  timeStyle: 'short',
})

export function formatDateTime(iso: string): string {
  return dateTimeFormatter.format(new Date(iso))
}

export function formatMoney(amount: number): string {
  return currencyFormatter.format(amount)
}

export function formatNumber(value: number | null): string {
  return value === null ? STRINGS.common.unknown : numberFormatter.format(value)
}

export function formatDate(iso: string | null): string {
  return iso ? dateFormatter.format(new Date(iso)) : STRINGS.common.unknown
}

/** `YYYY-MM` for an <input type="month"> and for the period filters. */
export function currentPeriod(): string {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`
}

/** Trims a datetime to the `YYYY-MM-DD` an <input type="date"> expects. */
export function toDateInput(iso: string): string {
  return iso.slice(0, 10)
}

/** Today as a local `YYYY-MM-DD`; `toISOString()` would give the UTC date. */
export function todayInput(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}
