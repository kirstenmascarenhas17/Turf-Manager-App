import { useState } from 'react'
import { api, gameURL, whatsapp } from './shared'

import { useAuthOptions } from './useAuthOptions'

export function SendCode({ phone }) {
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  async function send() {
    setBusy(true)
    setMessage('')
    try {
      await api('/auth/phone/start', { body: { phone } })
      setMessage('Verification code sent.')
    } catch (error) {
      setMessage(error.message)
    } finally {
      setBusy(false)
    }
  }
  return <div className="button-row">
    <button className="secondary" type="button" disabled={busy || !/^[6-9][0-9]{9}$/.test(phone)} onClick={send}>Send SMS code</button>
    {message && <p role="status">{message}</p>}
  </div>
}

export function ProviderLogin() {
  const options = useAuthOptions()
  const [phone, setPhone] = useState('')
  const [error, setError] = useState('')
  if (!options?.phone && !options?.google) return null
  return <section className="card smart">
    <h2>Sign in with your phone or Google</h2>
    {options.google && <a className="secondary" href="/api/auth/google">Continue with Google</a>}
    {options.phone && <form onSubmit={async event => {
      event.preventDefault()
      const code = new FormData(event.currentTarget).get('code')
      try {
        await api('/auth/phone/check', { body: { phone, code } })
        location.replace('/profile')
      } catch (problem) {
        setError(problem.message)
      }
    }}>
      <label>Indian mobile number<input required inputMode="tel" pattern="[6-9][0-9]{9}" value={phone} onChange={e => setPhone(e.target.value)}/></label>
      <SendCode phone={phone}/>
      <label>SMS code<input required name="code" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}"/></label>
      <button className="primary">Verify and sign in</button>
      {error && <p role="alert">{error}</p>}
    </form>}
  </section>
}

export function PrivateInvite({ game, manager }) {
  const [invite, setInvite] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  async function change(revoke) {
    setBusy(true)
    setMessage('')
    try {
      const data = await api('/games/'+game.key+'/private-invite'+(revoke?'/revoke':''), {
        method: 'POST', headers: { 'X-Game-Manager': manager },
      })
      setInvite(data ? gameURL(game.key)+'#invite='+data.code : '')
      setMessage(revoke ? 'Previous invite revoked. Players who already joined keep access.' : 'Valid until kickoff or for 24 hours, whichever comes first.')
    } catch (error) {
      setMessage(error.message)
    } finally {
      setBusy(false)
    }
  }
  return <section className="card">
    <h2>Private match invitation</h2>
    <button className="primary" disabled={busy} onClick={() => change(false)}>Create or rotate invite</button>
    <button className="quiet" disabled={busy} onClick={() => change(true)}>Revoke invite</button>
    {invite && <><label>Invitation link<input readOnly value={invite} onFocus={event => event.target.select()}/></label>
      <a className="secondary" href={whatsapp(invite)} rel="noreferrer" target="_blank">Share invitation on WhatsApp</a></>}
    {message && <p role="status">{message}</p>}
  </section>
}

export function AdminPage() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  async function refresh() {
    try {
      setData(await api('/admin/overview'))
      setError('')
    } catch (problem) {
      setData(null)
      setError(problem.message)
    }
  }
  return <section className="card smart">
    <h1>Administration</h1>
    <a href="/owner">Owner sign-in</a>
    <button className="secondary" onClick={refresh}>Load platform overview</button>
    {error && <p role="alert">{error}</p>}
    {data && <>
      <h2>Venue bookings</h2>
      {data.venues.map(venue => <p key={venue.venue}>{venue.venue} · {venue.bookings}</p>)}
      <h2>Recent server errors</h2>
      {data.errors.length ? data.errors.map(error => <p key={error.id}>
        {new Date(error.created * 1000).toLocaleString()} · {error.kind} · {error.id}
      </p>) : <p>No reports recorded.</p>}
    </>}
  </section>
}
