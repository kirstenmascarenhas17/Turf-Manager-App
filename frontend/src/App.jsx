import { openTestCheckout } from './checkout'
import { useCallback, useEffect, useState } from 'react'
import './App.css'

const money = (paise) => new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: paise % 100 ? 2 : 0,
}).format(paise / 100)
const venueKey = window.location.pathname === '/harbour' ? 'harbour' : 'five-yard'
const tz = 'Asia/Kolkata'
const dateFormat = new Intl.DateTimeFormat('en-IN', { timeZone: tz, weekday: 'long', day: 'numeric', month: 'long' })
const timeFormat = new Intl.DateTimeFormat('en-IN', { timeZone: tz, hour: 'numeric', minute: '2-digit' })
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
    throw Object.assign(new Error(message || 'The request could not be completed.'), { status: response.status })
  }
  return data
}

function Frame({ children }) {
  return <>
    <header className="site-head">
      <div className="shell head-inner">
        <a className="brand" href="/"><span className="brand-mark" aria-hidden="true">↗</span>Turf Manager</a>
        <nav aria-label="Main">
          <a href="/">Book a pitch</a>
          <a className="owner-link" href="/owner">Owner desk <span aria-hidden="true">↗</span></a>
        </nav>
      </div>
    </header>
    <main className="shell">{children}</main>
    <footer className="shell footer"><strong>Turf Manager</strong><span>Football pitches · Mumbai</span></footer>
  </>
}

function PitchArt() {
  return <div className="pitch-art" aria-hidden="true">
    <div className="pitch-outline"><i className="half"/><i className="circle"/><i className="box left"/><i className="box right"/>
      <b className="ball one"/><b className="ball two"/><b className="ball three"/>
    </div>
  </div>
}

function Notice({ error, children }) {
  return children ? <p className={error ? 'notice error' : 'notice'} role={error ? 'alert' : 'status'}>{children}</p> : null
}

function DayPicker({ rows, date, onChange }) {
  const dates = [...new Set(rows.map((slot) => dateKey.format(dateTime(slot.starts))))]
  const weekday = new Intl.DateTimeFormat('en-IN', { weekday: 'short', timeZone: tz })
  return <div className="date-strip" aria-label="Choose a date">
    {dates.map((item) => {
      const value = new Date(item + 'T12:00:00+05:30')
      return <button className={'day' + (item === date ? ' selected' : '')} key={item} type="button"
        onClick={() => onChange(item)} aria-pressed={item === date}>
        <span>{item === today() ? 'Today' : weekday.format(value)}</span><strong>{item.slice(-2)}</strong>
      </button>
    })}
  </div>
}

function Badge({ status }) {
  return <span className={'status ' + status}><i/>{labels[status] || status}</span>
}

function BookingForm({ slot, onClose }) {
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [otp, setOTP] = useState('')
  const [playing, setPlaying] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [requestKey] = useState(newKey)

  async function reserve(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const booking = await api('/reservations', {
        body: { slot_id: slot.id, expected_total: slot.price, name, phone, otp, playing, request_key: requestKey },
      })
      sessionStorage.setItem('manager:' + booking.key, booking.manager)
      window.location.assign('/game/' + booking.key)
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  useEffect(() => {
    document.querySelector('.booking-form')?.scrollIntoView({ block: 'nearest' })
  }, [])

  return <section className="card booking-form" aria-label="Reserve your slot">
    <div className="card-heading"><div><p className="kicker">Your selection</p><h2>{slot.pitch} · {localTime(slot.starts)}</h2></div>
      <button className="quiet" onClick={onClose}>Clear</button></div>
    <p className="muted">{localDate(slot.starts)} · {money(slot.price)} total · {money(slot.price / 4)} advance</p>
    <p className="input-help">Cancel through the owner at least {slot.free_hours} hours before kick-off for a full demo refund. Later cancellations retain the advance.</p>
    <form onSubmit={reserve}>
      <label>Organizer name<input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required autoComplete="name"/></label>
      <div className="form-row">
        <label>Mobile number<input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel"
          autoComplete="tel-national" pattern="[6-9][0-9]{9}" maxLength={10} placeholder="10-digit number" required/></label>
        <label>Verification code<input value={otp} onChange={(e) => setOTP(e.target.value)} inputMode="numeric"
          autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} placeholder="123456" required/></label>
      </div>
      <p className="input-help">Try 9000000000 and code <strong>123456</strong>. Use fictional details. No SMS is sent.</p>
      <label className="check"><input type="checkbox" checked={playing} onChange={(e) => setPlaying(e.target.checked)}/> Count me as a player</label>
      <Notice error>{error}</Notice>
      <button className="primary" disabled={busy}>{busy ? 'Holding slot…' : 'Hold slot and continue'} <span aria-hidden="true">→</span></button>
    </form>
  </section>
}

function BookPage() {
  const [slots, setSlots] = useState([])
  const [date, setDate] = useState(today)
  const [selection, setSelection] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    const controller = new AbortController()
    api('/slots?venue=' + venueKey, { signal: controller.signal }).then((rows) => {
      setSlots(rows)
      setLoading(false)
    }).catch((problem) => {
      if (problem.name !== 'AbortError') {
        setError(problem.message)
        setLoading(false)
      }
    })
    return () => controller.abort()
  }, [])
  const selectedDay = slots.filter((slot) => dateKey.format(dateTime(slot.starts)) === date)
  const pitches = [...new Set(selectedDay.map((slot) => slot.pitch))]

  return <>
    <section className="hero">
      <div className="hero-copy"><p className="kicker"><i/> Mumbai · Football</p><h1>{venueKey === 'harbour' ? 'Harbour' : 'Five Yard'}<br/>{venueKey === 'harbour' ? 'Football Park' : 'Football Club'}<span>.</span></h1>
        <p>Book a pitch, send one link to your team, and split the cost.</p>
        <a href="#availability" className="primary">Find a slot <span aria-hidden="true">↓</span></a>
      </div>
      <PitchArt/>
    </section>

    <section className="availability" id="availability">
      <div className="section-heading"><div><p className="kicker">Pitch availability</p><h2>Pick a kick-off time</h2></div><a className="secondary" href={venueKey === 'harbour' ? '/' : '/harbour'}>
        {venueKey === 'harbour' ? 'Five Yard' : 'Harbour'} ↗</a></div>
      <Notice error>{error}</Notice>
      {loading && <Notice>Loading pitch availability…</Notice>}
      <DayPicker rows={slots} date={date} onChange={(value) => { setDate(value); setSelection(null) }}/>
      <div className="pitch-grid">
        {pitches.map((pitch) => {
          const times = selectedDay.filter((slot) => slot.pitch === pitch)
          return <article className="card pitch-card" key={pitch}>
            <div className="card-heading"><div><h3>{pitch}</h3><p className="muted">{times[0].capacity / 2}-a-side · {times[0].capacity} players</p></div>
              <div className="rate"><strong>{money(times[0].base_price)}</strong><span>/ hr</span>
                {times[0].evening_price && <p className="muted">From 6 PM · {money(times[0].evening_price)}</p>}</div></div>
            <div className="times">{times.map((slot) => <button type="button" key={slot.id}
              className={'time ' + (selection?.id === slot.id ? 'selected' : '')} disabled={slot.status !== 'open'}
              title={labels[slot.status]} aria-pressed={selection?.id === slot.id}
              onClick={() => setSelection(slot)}>{localTime(slot.starts)}</button>)}</div>
          </article>
        })}
      </div>
      {selection && <BookingForm key={selection.id} slot={selection} onClose={() => setSelection(null)}/>}
    </section>
  </>
}

function GamePage({ gameKey }) {
  const manager = sessionStorage.getItem('manager:' + gameKey)
  const [playerToken, setPlayerToken] = useState(() => localStorage.getItem('player:' + gameKey))
  const [game, setGame] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [name, setName] = useState(null)
  const [copied, setCopied] = useState(false)
  const [remaining, setRemaining] = useState(0)
  const [eventKey, setEventKey] = useState(newKey)
  const [pending, setPending] = useState(null)

  const reload = useCallback(async (signal) => {
    const headers = {}
    if (manager) headers['X-Game-Manager'] = manager
    if (playerToken) headers['X-Game-Player'] = playerToken
    try {
      const latest = await api('/games/' + gameKey, { headers, signal })
      setGame(latest)
      setLoadError('')
      return latest
    } catch (problem) {
      if (problem.name !== 'AbortError') setLoadError(problem.message)
    }
  }, [gameKey, manager, playerToken])

  useEffect(() => {
    const controller = new AbortController()
    const first = window.setTimeout(() => reload(controller.signal), 0)
    const interval = window.setInterval(() => reload(controller.signal), 5000)
    return () => { controller.abort(); window.clearTimeout(first); window.clearInterval(interval) }
  }, [reload])

  useEffect(() => {
    if (!game?.expires) return
    const calculate = () => setRemaining(Math.max(0, game.expires - Math.floor(Date.now() / 1000)))
    calculate()
    const interval = window.setInterval(calculate, 1000)
    return () => window.clearInterval(interval)
  }, [game?.expires])

  async function act(action) {
    setError('')
    setBusy(true)
    try { await action() } catch (problem) { setError(problem.message); await reload() }
    finally { setBusy(false) }
  }

  function submitRSVP(status) {
    const playerName = (name ?? game.player?.name ?? '').trim()
    if (!playerName) { setError('Enter your name first.'); return }
    act(async () => {
      const result = await api('/games/' + gameKey + '/rsvp', {
        body: { name: playerName, status, player_token: playerToken || game.player_token },
      })
      localStorage.setItem('player:' + gameKey, result.player_token)
      setPlayerToken(result.player_token)
      if (playerToken === result.player_token) await reload()
    })
  }

  function pay(amount, advance = false) {
    act(async () => {
      const order = await api('/games/' + gameKey + '/payments', {
        headers: manager ? { 'X-Game-Manager': manager } : {},
        body: { event_key: eventKey, player_token: advance ? null : playerToken || game.player_token, expected_amount: amount },
      })
      if (order) {
        await openTestCheckout(order, (submitted) => {
          if (submitted) {
            setPending(game.received)
            setEventKey(newKey())
          }
          reload()
        })
        return
      }
      setEventKey(newKey())
      await reload()
    })
  }

  async function copy() {
    try { await navigator.clipboard.writeText(gameURL(gameKey)); setCopied(true) }
    catch { setError('Copy the game link from your address bar.') }
  }

  if (!game) return <section className="narrow card"><h1>Game link</h1><Notice error={!!loadError}>{loadError || 'Loading game…'}</Notice><a href="/">Back to pitch availability</a></section>

  const isOpen = game.rsvp_open
  const publicLink = gameURL(gameKey)
  const shareMessage = ['Football at ' + game.venue, game.pitch + ' · ' + localDate(game.starts) + ' · ' + localTime(game.starts), 'RSVP and check your share: ' + publicLink].join('\n')
  const minutes = Math.floor(remaining / 60)
  const seconds = String(remaining % 60).padStart(2, '0')

  return <div className="workspace">
    <section className="dash-head">
      <div><p className="kicker">{game.venue}</p><h1>{game.status === 'held' ? 'Complete your booking' : game.pitch + ' football'}</h1>
        <p>{localDate(game.starts)} · {localTime(game.starts)}–{localTime(game.ends)}</p></div>
      <Badge status={game.status}/>
    </section>
    <Notice error>{error || loadError}</Notice>
    {pending === game.received && <Notice>Awaiting the signed payment confirmation. This page refreshes automatically.</Notice>}
    {game.status === 'held' ? <section className="card narrow">
      <div className="card-heading"><h2>Advance checkout</h2><span className="clock">{minutes}:{seconds}</span></div>
      <p className="muted">Your pitch is held for up to 10 minutes.</p>
      <dl className="receipt"><div><dt>Pitch total</dt><dd>{money(game.total)}</dd></div><div><dt>Advance due now</dt><dd>{money(game.advance)}</dd></div></dl>
      <p className="input-help">{game.gateway ? 'Razorpay test mode. Confirmation follows the signed payment event.' : 'Simulated payment. No money will move.'}</p>
      <button className="primary" onClick={() => pay(game.advance, true)} disabled={busy || !remaining || pending === game.received}>{game.gateway ? 'Open test checkout' : 'Pay demo advance'} <span aria-hidden="true">→</span></button>
    </section> : game.status === 'expired' ? <section className="card narrow"><h2>Your hold expired</h2>
      <p className="muted">Choose an open slot to start again.</p><a href="/" className="primary">Find a slot</a></section> : <>
      <div className="stat-grid">
        <article className="card stat"><span>Players in</span><strong>{game.count}<small> / {game.capacity}</small></strong></article>
        <article className="card stat"><span>Pitch total</span><strong>{money(game.total)}</strong></article>
        <article className="card stat"><span>Payments received</span><strong>{money(game.received)}</strong></article>
      </div>
      <div className="game-grid">
        <section className="card"><h2>Your RSVP</h2>
          {isOpen ? <>
            <label>Display name<input value={name ?? game.player?.name ?? ''} maxLength={60} onChange={(e) => setName(e.target.value)}/></label>
            <div className="button-row"><button className={'secondary ' + (game.player?.status === 'in' ? 'active' : '')}
              disabled={busy} onClick={() => submitRSVP('in')}>I’m in</button>
              <button className={'secondary ' + (game.player?.status === 'out' ? 'active' : '')} disabled={busy} onClick={() => submitRSVP('out')}>I’m out</button></div>
          </> : <p className="muted">RSVPs and checkout are closed.</p>}
          {game.player && <dl className="receipt"><div><dt>Your share</dt><dd>{money(game.player.share)}</dd></div>
            <div><dt>Paid</dt><dd>{money(game.player.paid)}</dd></div>
            <div><dt>{game.player.balance < 0 ? 'Credit' : 'Amount due'}</dt><dd>{money(Math.abs(game.player.balance))}</dd></div></dl>}
          {isOpen && game.player?.balance > 0 && <button className="primary" disabled={busy || pending === game.received}
            onClick={() => pay(game.player.balance)}>Pay {money(game.player.balance)} {game.gateway ? 'in test mode' : 'in demo'}</button>}
          <p className="input-help">Shares update as players RSVP. Any overpayment appears as a credit.</p>
        </section>
        {game.manage && isOpen && <section className="card"><h2>Share the game</h2>
          <p className="muted">Send this link to your squad so they can RSVP in their browser.</p>
          <input className="share-field" aria-label="Game link" value={publicLink} readOnly onFocus={(e) => e.target.select()}/>
          <div className="button-row"><button className="secondary" onClick={copy}>{copied ? 'Copied' : 'Copy link'}</button>
            <a className="primary" href={whatsapp(shareMessage)} target="_blank" rel="noreferrer">Share on WhatsApp ↗</a></div>
          {game.unassigned_credit > 0 && <Notice>Organizer advance credit {money(game.unassigned_credit)}</Notice>}
        </section>}
      </div>
      {game.manage && game.settlements.length > 0 && <details className="card roster">
        <summary>Payment history ({game.settlements.length})</summary>
        <dl className="receipt">{game.settlements.map((entry, index) =>
          <div key={index}><dt>{entry.kind === 'advance' ? 'Booking advance' : entry.kind === 'refund' ? 'Refund' : 'Player share'}</dt>
            <dd>{money(entry.amount)}</dd></div>)}</dl>
      </details>}
      {game.manage && <section className="card roster"><div className="card-heading"><h2>Live roster</h2>
        <a className="secondary" href={whatsapp('Football reminder: check your RSVP and outstanding share at ' + publicLink)} target="_blank" rel="noreferrer">Share reminder ↗</a></div>
        {game.roster.length ? <div className="table-wrap"><table><thead><tr><th>Player</th><th>RSVP</th><th>Share</th><th>Paid</th><th>Balance</th></tr></thead>
          <tbody>{game.roster.map((player, index) => <tr key={index}><td>{player.name}{player.organizer ? ' · Organizer' : ''}</td>
            <td>{player.status === 'in' ? 'In' : 'Out'}</td><td>{money(player.share)}</td><td>{money(player.paid)}</td>
            <td>{player.balance < 0 ? money(-player.balance) + ' credit' : money(player.balance)}</td></tr>)}</tbody></table></div> : <p className="muted">Nobody has joined yet.</p>}
      </section>}
    </>}
  </div>
}

function OwnerPage() {
  const [rows, setRows] = useState(null)
  const [date, setDate] = useState(today)
  const [weekly, setWeekly] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [history, setHistory] = useState(null)
  const [hosted, setHosted] = useState(true)
  const [pin, setPin] = useState('')
  const [error, setError] = useState('')
  const [manual, setManual] = useState(null)
  const [editPrice, setEditPrice] = useState(false)
  const [organizer, setOrganizer] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async (signal) => {
    try { setRows(await api('/owner/slots', { signal })) }
    catch (problem) {
      if (problem.name === 'AbortError') return
      if (problem.status !== 401) setError(problem.message)
      setRows(null)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    api('/health', { signal: controller.signal }).then((data) => setHosted(data.mode === 'hosted-demo'))
      .catch((problem) => { if (problem.name !== 'AbortError') setError(problem.message) })
    const first = window.setTimeout(() => load(controller.signal), 0)
    return () => { controller.abort(); window.clearTimeout(first) }
  }, [load])

  async function change(slot, action, name) {
    setBusy(true)
    setError('')
    try {
      await api('/owner/slots/' + slot.id, { body: { action, organizer: name } })
      setManual(null)
      setOrganizer('')
      await load()
    } catch (problem) { setError(problem.message); await load() }
    finally { setBusy(false) }
  }

  async function savePrice(event, pitch) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api('/owner/pitches/' + pitch.court_id + '/price', {
        body: {
          hourly_rupees: Number(event.target.elements.base.value),
          evening_rupees: Number(event.target.elements.evening.value) || null,
          free_hours: Number(event.target.elements.windowHours.value),
        },
      })
      await load()
    } catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }

  async function login(event) {
    event.preventDefault()
    setError('')
    try {
      await api('/owner/login', { body: { pin, email, password } })
      setPin('')
      setPassword('')
      await load()
    } catch (problem) { setError(problem.message) }
  }

  if (!rows) return <section className="card narrow owner-login">
    <p className="kicker">Turf Manager</p><h1>Owner desk</h1>
    <form onSubmit={login}>
      <label>Owner email<input type="email" required={hosted} value={email} autoComplete="username" onChange={(e) => setEmail(e.target.value)}/></label>
      {email || hosted ? <label>Password<input type="password" value={password} autoComplete="current-password" required onChange={(e) => setPassword(e.target.value)}/></label> :
        <label>Local demo PIN<input value={pin} type="password" inputMode="numeric" onChange={(e) => setPin(e.target.value)} required/></label>}
      {!hosted && <p className="input-help">Use your owner email or leave it empty for the local demo PIN 246810.</p>}<Notice error>{error}</Notice>
      <button className="primary">Open owner desk <span aria-hidden="true">→</span></button></form>
  </section>

  const pitchOptions = [...new Map(rows.map((row) => [row.court_id, row])).values()]
  const visible = rows.filter((slot) => dateKey.format(dateTime(slot.starts)) === date)
  const summaryRows = weekly ? rows.filter((slot) => {
    const offset = (new Date(dateKey.format(dateTime(slot.starts))) - new Date(date)) / 86400000
    return offset >= 0 && offset < 7
  }) : visible
  const booked = summaryRows.filter((row) => ['confirmed', 'completed', 'no_show'].includes(row.status))
  const received = booked.reduce((sum, row) => sum + row.received, 0)
  const due = booked.reduce((sum, row) => sum + Math.max(0, row.booking_total - row.received), 0)
  return <div className="workspace">
    <section className="dash-head"><div><p className="kicker">{rows[0]?.venue}</p><h1>Owner desk</h1>
      <p>Manage your pitches and track bookings.</p></div><button className="secondary" onClick={async () => {
        try { await api('/owner/logout', { method: 'POST' }); setRows(null); setHistory(null) }
        catch (problem) { setError(problem.message) }
      }}>Sign out</button></section>
    <div className="card-heading"><h2>Booking summary</h2><button className="secondary" aria-pressed={weekly} onClick={() => setWeekly(!weekly)}>
      {weekly ? 'Show selected day' : 'Show next 7 days'}</button></div>
    <p className="muted">{weekly ? 'Available dates over the next seven days from ' : 'Totals for '}{date}</p>
    <div className="stat-grid owner-stats">
      <article className="card stat"><span>Bookings</span><strong>{booked.length}</strong></article>
      <article className="card stat"><span>Received</span><strong>{money(received)}</strong></article>
      <article className="card stat"><span>Outstanding</span><strong>{money(due)}</strong></article>
      <article className="card stat"><span>Open slots</span><strong>{summaryRows.filter((row) => row.status === 'open').length}</strong></article>
      <article className="card stat"><span>No-shows</span><strong>{booked.filter((row) => row.status === 'no_show').length}</strong></article>
    </div>
    <div className="button-row"><button className="secondary" aria-expanded={editPrice}
      onClick={() => setEditPrice(!editPrice)}>{editPrice ? 'Hide pitch rates' : 'Edit pitch rates'}</button></div>
    {editPrice && <section className="card roster"><h2>Pitch rates</h2>
      <p className="muted">New bookings use the updated rate. Existing booking totals stay fixed.</p>
      <div className="pitch-grid">{pitchOptions.map((pitch) => <form key={pitch.court_id} onSubmit={(event) => savePrice(event, pitch)}>
        <label>{pitch.pitch} per hour (₹)<input name="base" type="number" required min="100" max="50000" defaultValue={pitch.base_price / 100}/></label>
        <label>From 6 PM (₹)<input name="evening" type="number" min="100" max="50000" placeholder="Use daytime rate" defaultValue={pitch.evening_price ? pitch.evening_price / 100 : ''}/></label>
        <label>Free cancellation cutoff (hours)<input name="windowHours" type="number" min="0" max="168" required defaultValue={pitch.free_hours}/></label>
        <button className="primary" disabled={busy}>Save rate</button>
      </form>)}</div>
    </section>}
    <div className="button-row">
      <button className="secondary" onClick={async () => {
        try {
          const [jobs, events] = await Promise.all([api('/owner/reminders'), api('/owner/events')])
          setHistory({ jobs, events })
        } catch (problem) { setError(problem.message) }
      }}>View reminders and payments</button>
      <button className="secondary" onClick={() => load()}>Refresh calendar</button>
    </div>
    {history && <section className="card roster">
      <h3>Reminder previews</h3>
      {!history.jobs.length && <p>No upcoming previews.</p>}
      {history.jobs.map((job) => <p key={job.id}>{job.organizer} · {localDate(job.due)} · {localTime(job.due)} · {job.status} · {job.message || job.hours + 'h reminder'}</p>)}
      <h3>Razorpay test events</h3>
      {!history.events.length && <p>No test gateway events.</p>}
      {history.events.map((item, index) => <p key={index}>{item.organizer} · {money(item.amount)} · {item.status}</p>)}
    </section>}
    <section className="card roster"><h2>Pitch calendar</h2><DayPicker rows={rows} date={date} onChange={(value) => { setDate(value); setManual(null) }}/>
      <Notice error>{error}</Notice>
      {manual && <form className="manual" onSubmit={(event) => { event.preventDefault(); change(manual, 'manual', organizer) }}>
        <label>{manual.pitch} at {localTime(manual.starts)}<input placeholder="Organizer name" value={organizer} maxLength={60} required onChange={(e) => setOrganizer(e.target.value)}/></label>
        <button className="primary" disabled={busy}>Save booking</button><button type="button" className="quiet" onClick={() => setManual(null)}>Cancel</button>
      </form>}
      <div className="table-wrap"><table><thead><tr><th>Time</th><th>Pitch</th><th>Status</th><th>Organizer</th><th>Received</th><th>Actions</th></tr></thead>
        <tbody>{visible.map((slot) => <tr key={slot.id}><td>{localTime(slot.starts)}</td><td>{slot.pitch}</td>
          <td><Badge status={slot.status}/></td><td>{slot.organizer || '—'}</td><td>{slot.received == null ? '—' : money(slot.received)}</td>
          <td><div className="table-actions">
            {slot.game_key && <a className="quiet" href={'/game/' + slot.game_key}>Open game</a>}
            {slot.status === 'open' && <><button className="quiet" disabled={busy} onClick={() => { setManual(slot); setOrganizer('') }}>Book</button>
              <button className="quiet" disabled={busy} onClick={() => change(slot, 'block')}>Block</button></>}
            {slot.status === 'blocked' && <button className="quiet" disabled={busy} onClick={() => change(slot, 'unblock')}>Unblock</button>}
            {slot.status === 'confirmed' && slot.cancellable && <button className="quiet" disabled={busy} onClick={() => {
              if (window.confirm('Cancel this booking and apply its refund policy?')) change(slot, 'cancel')
            }}>Cancel booking</button>}
            {slot.status === 'confirmed' && slot.ended && <>
              <button className="quiet" disabled={busy} onClick={() => change(slot, 'complete')}>Complete</button>
              <button className="quiet" disabled={busy} onClick={() => change(slot, 'no_show')}>No-show</button></>}
          </div></td></tr>)}</tbody></table></div>
    </section>
  </div>
}

export default function App() {
  const page = window.location.pathname
  const gameKey = /^\/game\/([\w-]+)\/?$/.exec(page)?.[1]
  return <Frame>{gameKey ? <GamePage gameKey={gameKey}/> : page === '/owner' ? <OwnerPage/> : <BookPage/>}</Frame>
}
