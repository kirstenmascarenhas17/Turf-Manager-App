import { locale, t } from './locale'
import { createContext } from 'react'
export const Account = createContext(null)
const money = (paise) => new Intl.NumberFormat(locale, {
  style: 'currency', currency: 'INR', maximumFractionDigits: paise % 100 ? 2 : 0,
}).format(paise / 100)
const venueKey = window.location.pathname === '/harbour' ? 'harbour' : 'five-yard'
const tz = 'Asia/Kolkata'
const dateFormat = new Intl.DateTimeFormat(locale, { timeZone: tz, weekday: 'long', day: 'numeric', month: 'long' })
const timeFormat = new Intl.DateTimeFormat(locale, { timeZone: tz, hour: 'numeric', minute: '2-digit' })
const dateKey = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' })
const dateTime = (value) => new Date(value * 1000)
const localTime = (value) => timeFormat.format(dateTime(value))
const localDate = (value) => dateFormat.format(dateTime(value))
const today = () => dateKey.format(new Date())
const newKey = () => Array.from(crypto.getRandomValues(new Uint8Array(20)), (byte) => byte.toString(16).padStart(2, '0')).join('')
const gameURL = (key) => new URL('/game/' + key, window.location.origin).href
const whatsapp = (message) => 'https://wa.me/?text=' + encodeURIComponent(message)

const labels = {
  open: 'Open', blocked: 'Blocked', held: 'Held', confirmed: 'Booked', past: 'Closed',
  completed: 'Completed', no_show: 'No-show', expired: 'Expired', cancelled: 'Cancelled',
}

for (const key of Object.keys(labels)) labels[key] = t(labels[key])

async function api(path, { body, headers, method, signal } = {}) {
  const response = await fetch('/api' + path, {
    method: method || (body ? 'POST' : 'GET'),
    headers: body ? { ...headers, 'Content-Type': 'application/json' } : headers,
    body: body ? JSON.stringify(body) : undefined,
    signal,
  })
  if (response.status === 204) return null
  const data = await response.json()
  if (!response.ok) {
    const message = typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg
    const support = data.request_id ? ' (Reference '+data.request_id+')' : ''
    throw Object.assign(new Error((t(message) || 'The request could not be completed.') + support), { status: response.status })
  }
  return data
}

export { money, localDate, localTime, api, gameURL, venueKey, dateKey, dateTime, today, newKey, whatsapp, labels, tz }
