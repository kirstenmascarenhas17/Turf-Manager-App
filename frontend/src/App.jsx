import { AdminPage, PrivateInvite, SendCode } from './Production'
import { useAuthOptions } from './useAuthOptions'
import { Assistant, Coach, Forecast, Picks } from './Smart'
import { Calendar, Preferences, Discovery, Skeleton } from './Explore'
import Invite from './Invite'
import { t } from './locale'
import Profile from './Profile'
import { Account } from './shared'
import { useContext } from 'react'
import { CheckIn, Operations, MatchTools, Organizer, Demo } from './Features'
import { openTestCheckout } from './checkout'
import { useCallback, useEffect, useState } from 'react'
import './App.css'

import { money, localDate, localTime, api, gameURL, venueKey, dateKey, dateTime, today, newKey, whatsapp, labels } from './shared'

function Frame({ children }) {
  const account = useContext(Account)
  return <>
    <header className="site-head">
      <div className="shell head-inner">
        <a className="brand" href="/"><span className="brand-mark" aria-hidden="true">↗</span>{t("Turf Manager")}</a>
        <nav aria-label={t("Main")}>
          <a href="/">{t("Book a pitch")}</a>
          <a href="/organizer">{t("My games")}</a>
          <a href="/profile">{account ? t("Profile") : t("Sign in")}</a>
          <a href="/demo">{t("Demo")}</a>
          <a className="owner-link" href="/owner">{t("Owner desk")} <span aria-hidden="true">↗</span></a>
        </nav>
        <Preferences/>
      </div>
    </header>
    <nav className="mobile-tabs" aria-label={t("Player navigation")}>
      {['/', '/organizer', '/profile'].map((path, index) => <a key={path} href={path}
        aria-current={(location.pathname === path || (!index && location.pathname === '/harbour')) ? 'page' : undefined}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d={[
          'M3 5H21V19H3Z M12 5V19 M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0',
          'M4 5H20V21H4Z M4 10H20 M8 3V7 M16 3V7 M8 15H12',
          'M8 8a4 4 0 1 0 8 0a4 4 0 1 0 -8 0 M4 21a8 7 0 0 1 16 0'
        ][index]}/></svg>
        {[t("Book"), t("My games"), account ? t("Profile") : t("Sign in")][index]}</a>)}
    </nav>
    <main className="shell">{children}</main>
    <footer className="shell footer"><strong>{t("Turf Manager")}</strong><span>{t("Football pitches · Mumbai")}</span></footer>
  </>
}

function PitchArt() {
  return <svg className="pitch-art" aria-hidden="true" viewBox="0 0 620 420">
    <defs>
      <pattern id="grass" width="120" height="420" patternUnits="userSpaceOnUse">
        <rect width="60" height="420" fill="#1c6446"/>
        <rect x="60" width="60" height="420" fill="#205c42"/>
      </pattern>
      <linearGradient id="shade">
        <stop stopColor="#052d22"/><stop offset=".65" stopColor="#052d22" stopOpacity="0"/>
      </linearGradient>
      <marker id="pass" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
        <path d="M0 0L10 5L0 10Z" fill="#c4fa60"/>
      </marker>
    </defs>
    <rect width="620" height="420" fill="url(#grass)" rx="22"/>
    <g stroke="#d0fbd9" strokeOpacity=".46" strokeWidth="2" fill="none">
      <rect x="25" y="25" width="570" height="370"/>
      <circle cx="310" cy="210" r="59"/>
      <path d="M310 25V395 M25 106H125V314H25 M595 106H495V314H595 M595 158H558V262H595 M25 158H62V262H25 M495 166Q453 210 495 254 M125 166Q167 210 125 254"/>
    </g>
    <rect width="620" height="420" fill="url(#shade)"/>
    <g fill="none" stroke="#c4fa60" strokeWidth="3" strokeDasharray="7 7" markerEnd="url(#pass)">
      <path d="M235 270Q280 142 362 118"/>
      <path d="M393 131Q445 175 445 256"/>
      <path d="M463 272Q533 256 576 211"/>
    </g>
    {[[228,287],[380,113],[445,276],[180,146],[348,329]].map(([x,y])=>
      <g key={x}><circle cx={x} cy={y} r="21" fill="#c4fa60" opacity=".15"/>
        <circle cx={x} cy={y} r="11" fill="#c4fa60" stroke="#092f24" strokeWidth="3"/></g>)}
    {[[329,216],[417,194],[518,143],[532,297],[261,93]].map(([x,y])=>
      <path key={x} transform={'translate('+x+' '+y+')'} d="M-6 -6L6 6M6 -6L-6 6" stroke="white" strokeWidth="4" strokeLinecap="round"/>)}
  </svg>
}

function Notice({ error, children }) {
  return children ? <p className={error ? 'notice error' : 'notice'} role={error ? 'alert' : 'status'}>{children}</p> : null
}

function Badge({ status }) {
  return <span className={'status ' + status}><i/>{labels[status] || status}</span>
}

function BookingForm({ slot, onClose }) {
  const account = useContext(Account)
  const [name, setName] = useState(account?.name || '')
  const [phone, setPhone] = useState('')
  const [otp, setOTP] = useState('')
  const [privateMatch, setPrivateMatch] = useState(false)
  const [verifiedPhone, setVerifiedPhone] = useState(null)
  const auth = useAuthOptions()
  const [playing, setPlaying] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [requestKey] = useState(newKey)

  async function reserve(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      if ((auth.hosted || auth.phone) && verifiedPhone !== phone) {
        await api('/auth/phone/check', { body: { phone, code: otp } })
        setVerifiedPhone(phone)
      }
      const booking = await api('/reservations', {
        body: { slot_id: slot.id, expected_total: slot.price, name, phone, otp, playing, private: privateMatch, request_key: requestKey },
      })
      if (!account && !auth?.hosted && !auth?.phone) sessionStorage.setItem('manager:' + booking.key, booking.manager)
      window.location.assign('/game/' + booking.key)
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  useEffect(() => {
    document.querySelector('.booking-form')?.scrollIntoView({ block: 'nearest' })
  }, [])

  return <section className="card booking-form" aria-label={t("Reserve your slot")}>
    <div className="card-heading"><div><p className="kicker">{t("Your selection")}</p><h2>{slot.pitch} · {localTime(slot.starts)}</h2></div>
      <button className="quiet" onClick={onClose}>{t("Clear")}</button></div>
    <p className="muted">{localDate(slot.starts)} · {money(slot.price)} {t("total ·")} {money(slot.price / 4)} {t("advance")}</p>
    <p className="input-help">{t("Cancel at least")} {slot.free_hours} {t("hours before kick-off for a full demo refund. Later cancellations retain the advance.")}</p>
    <form onSubmit={reserve}>
      <label>{t("Organizer name")}<input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required autoComplete="name"/></label>
      <div className="form-row">
        <label>{t("Mobile number")}<input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel"
          autoComplete="tel-national" pattern="[6-9][0-9]{9}" maxLength={10} placeholder={t("10-digit number")} required/></label>
        <label>{t("Verification code")}<input value={otp} onChange={(e) => setOTP(e.target.value)} inputMode="numeric"
          autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} placeholder={auth && !auth.hosted && !auth.phone ? "123456" : undefined} required/></label>
      </div>
      {auth?.phone ? <SendCode phone={phone}/> : !auth?.hosted && <p className="input-help">{t("Try 9000000000 and code")} <strong>123456</strong>{t(". Use fictional details. No SMS is sent.")}</p>}
      {auth?.hosted && !auth?.phone && <p role="status">SMS verification is temporarily unavailable.</p>}
      <label className="check"><input type="checkbox" checked={privateMatch} onChange={event => setPrivateMatch(event.target.checked)}/> Private match</label>
      <label className="check"><input type="checkbox" checked={playing} onChange={(e) => setPlaying(e.target.checked)}/> {t("Count me as a player")}</label>
      <Notice error>{error}</Notice>
      <button className="primary" disabled={busy || !auth || (auth.hosted && !auth.phone)}>{busy ? t("Holding slot…") : t("Hold slot and continue")} <span aria-hidden="true">→</span></button>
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
      const requested = new URLSearchParams(location.search).get('date')
      if (requested && rows.some(slot => dateKey.format(dateTime(slot.starts)) === requested)) setDate(requested)
      const slot = Number(new URLSearchParams(location.search).get('slot'))
      const match = rows.find(s => s.id === slot && dateKey.format(dateTime(s.starts)) === requested && s.status === 'open')
      if (match) setSelection(match)
      else if (slot) setError(t('This slot is no longer open. Choose another time.'))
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
  useEffect(() => {
    if (!loading && !selection && location.hash === '#availability') document.getElementById('availability')?.scrollIntoView()
  }, [loading, selection])
  const selectedDay = slots.filter((slot) => dateKey.format(dateTime(slot.starts)) === date)
  const pitches = [...new Set(selectedDay.map((slot) => slot.pitch))]

  return <>
    <section className="hero">
      <div className="hero-copy"><p className="kicker"><i/> {t("Mumbai · Football")}</p><h1>{venueKey === 'harbour' ? 'Harbour' : 'Five Yard'}<br/>{venueKey === 'harbour' ? 'Football Park' : 'Football Club'}<span>.</span></h1>
        <p>{t("Book a pitch, send one link to your team, and split the cost.")}</p>
        <a href="#availability" className="primary">{t("Find a slot")} <span aria-hidden="true">↓</span></a>
      </div>
      <PitchArt/>
    </section>

    <Picks key={date} date={date} choose={setSelection} current={venueKey}/>
    <Discovery slots={slots} date={date}/>
    <section className="availability" id="availability">
      <div className="section-heading"><div><p className="kicker">{t("Pitch availability")}</p><h2>{t("Pick a kick-off time")}</h2></div><a className="secondary" href={venueKey === 'harbour' ? '/' : '/harbour'}>
        {venueKey === 'harbour' ? 'Five Yard' : 'Harbour'} ↗</a></div>
      <Notice error>{error}</Notice>
      {loading && <Skeleton/>}
      <Calendar rows={slots} date={date} onChange={(value) => { setDate(value); setSelection(null) }}/>
      <div className="pitch-grid" key={date}>
        {pitches.map((pitch) => {
          const times = selectedDay.filter((slot) => slot.pitch === pitch)
          return <article className="card pitch-card" key={pitch}>
            <div className="card-heading"><div><h3>{pitch}</h3><p className="muted">{times[0].capacity / 2}{t("-a-side ·")} {times[0].capacity} {t("players")}</p></div>
              <div className="rate"><strong>{money(times[0].base_price)}</strong><span>{t("/ hr")}</span>
                {times[0].evening_price && <p className="muted">{t("From 6 PM ·")} {money(times[0].evening_price)}</p>}</div></div>
            <div className="times">{times.map((slot) => <button type="button" key={slot.id}
              className={'time ' + slot.status + ' ' + (selection?.id === slot.id ? 'selected' : '')} disabled={slot.status !== 'open'}
              aria-label={localTime(slot.starts) + " " + labels[slot.status]} title={labels[slot.status]} aria-pressed={selection?.id === slot.id}
              onClick={() => setSelection(slot)}>{localTime(slot.starts)}</button>)}</div>
          </article>
        })}
      </div>
      {selection && <BookingForm key={selection.id} slot={selection} onClose={() => setSelection(null)}/>}
    </section>
  </>
}

function GamePage({ gameKey }) {
  const invitation = new URLSearchParams(window.location.hash.slice(1)).get('invite')
  const invite = new URLSearchParams(window.location.search).get('sub')
  const account = useContext(Account)
  const access = account?.games[gameKey]
  const manager = account ? access?.manager : sessionStorage.getItem('manager:' + gameKey)
  const [playerToken, setPlayerToken] = useState(() => account ? access?.player : localStorage.getItem('player:' + gameKey))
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
    if (invitation) headers['X-Match-Invite'] = invitation
    try {
      const latest = await api('/games/' + gameKey, { headers, signal })
      setGame(latest)
      setLoadError('')
      return latest
    } catch (problem) {
      if (problem.name !== 'AbortError') setLoadError(problem.message)
    }
  }, [gameKey, manager, playerToken, invitation])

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
    const playerName = (name ?? game.player?.name ?? account?.name ?? '').trim()
    if (!playerName) { setError(t("Enter your name first.")); return }
    act(async () => {
      const result = await api('/games/' + gameKey + '/rsvp', {
        headers: invitation ? { 'X-Match-Invite': invitation } : {},
        body: { name: playerName, status, substitute: status === 'in' ? invite : null, player_token: playerToken || game.player_token },
      })
      if (invite) window.history.replaceState(null, '', '/game/' + gameKey)
      if (!account) localStorage.setItem('player:' + gameKey, result.player_token)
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
    catch { setError(t("Copy the game link from your address bar.")) }
  }

  if (!game && !loadError) return <Skeleton/>
  if (!game) return <section className="narrow card"><h1>{t("Game link")}</h1><Notice error={!!loadError}>{loadError || t("Loading game…")}</Notice><a href="/">{t("Back to pitch availability")}</a></section>

  const isOpen = game.rsvp_open
  const publicLink = gameURL(gameKey)
  const shareMessage = [t("Football at") + " " + game.venue, game.pitch + ' · ' + localDate(game.starts) + ' · ' + localTime(game.starts), t("RSVP and check your share:") + " " + publicLink].join('\n')
  const minutes = Math.floor(remaining / 60)
  const seconds = String(remaining % 60).padStart(2, '0')

  return <div className="workspace">
    <section className="dash-head">
      <div><p className="kicker">{game.venue}</p><h1>{game.status === 'held' ? t("Complete your booking") : game.pitch + " " + t("football")}</h1>
        <p>{localDate(game.starts)} · {localTime(game.starts)}–{localTime(game.ends)}</p></div>
      <Badge status={game.status}/>
    </section>
    <Notice error>{error || loadError}</Notice>
    {pending === game.received && <Notice>{t("Awaiting the signed payment confirmation. This page refreshes automatically.")}</Notice>}
    {game.status === 'held' ? <section className="card narrow">
      <div className="card-heading"><h2>{t("Advance checkout")}</h2><span className="clock">{minutes}:{seconds}</span></div>
      <p className="muted">{t("Your pitch is held for up to 10 minutes.")}</p>
      <dl className="receipt"><div><dt>{t("Pitch total")}</dt><dd>{money(game.total)}</dd></div><div><dt>{t("Advance due now")}</dt><dd>{money(game.advance)}</dd></div></dl>
      <p className="input-help">{game.gateway ? t("Razorpay test mode. Confirmation follows the signed payment event.") : t("Simulated payment. No money will move.")}</p>
      <button className="primary" onClick={() => pay(game.advance, true)} disabled={busy || !remaining || pending === game.received}>{game.gateway ? t("Open test checkout") : t("Pay demo advance")} <span aria-hidden="true">→</span></button>
    </section> : game.status === 'expired' ? <section className="card narrow"><h2>{t("Your hold expired")}</h2>
      <p className="muted">{t("Choose an open slot to start again.")}</p><a href="/" className="primary">{t("Find a slot")}</a></section> : <>
      <div className="stat-grid">
        <article className="card stat"><span>{t("Players in")}</span><strong>{game.count}<small> / {game.capacity}</small></strong></article>
        <article className="card stat"><span>{t("Pitch total")}</span><strong>{money(game.total)}</strong></article>
        <article className="card stat"><span>{t("Payments received")}</span><strong>{money(game.received)}</strong></article>
      </div>
      <div className="game-grid">
        <section className="card"><h2>{t("Your RSVP")}</h2>
          {isOpen ? <>
            <label>{t("Display name")}<input value={name ?? game.player?.name ?? account?.name ?? ''} maxLength={60} onChange={(e) => setName(e.target.value)}/></label>
            <p className="muted">{game.waiting} {t("waiting ·")} {game.available} {t("open")}</p>
            {game.player?.offer && <Notice>{game.player.offer.expires
              ? t("Spot offered until") + " " + localTime(game.player.offer.expires) + " " + t("IST")
              : t("Waitlist position") + " " + game.player.offer.position}</Notice>}
            <div className="button-row">
              {invite || game.available || game.player?.offer?.expires || game.player?.status === 'in'
                ? <button className="primary" disabled={busy} onClick={() => submitRSVP('in')}>
                    {invite ? t("Claim substitute spot") : game.player?.offer ? t("Accept spot") : t("I’m in")}</button>
                : <button className="secondary" disabled={busy || !!game.player?.offer} onClick={() => submitRSVP('waiting')}>{t("Join waitlist")}</button>}
              <button className="secondary" disabled={busy} onClick={() => submitRSVP('out')}>{t("I’m out")}</button>
            </div>
          </> : <p className="muted">{t("RSVPs and checkout are closed.")}</p>}
          {game.player && <dl className="receipt"><div><dt>{t("Your share")}</dt><dd>{money(game.player.share)}</dd></div>
            <div><dt>{t("Paid")}</dt><dd>{money(game.player.paid)}</dd></div>
            <div><dt>{game.player.balance < 0 ? t("Credit") : t("Amount due")}</dt><dd>{money(Math.abs(game.player.balance))}</dd></div></dl>}
          {isOpen && game.player?.balance > 0 && <button className="primary" disabled={busy || pending === game.received}
            onClick={() => pay(game.player.balance)}>{t("Pay")} {money(game.player.balance)} {game.gateway ? t("in test mode") : t("in demo")}</button>}
          <p className="input-help">{t("Shares update as players RSVP. Any overpayment appears as a credit.")}</p>
        </section>
        {game.manage && isOpen && game.private && <PrivateInvite game={game} manager={manager}/>}
        {game.manage && isOpen && !game.private && <section className="card"><h2>{t("Share the game")}</h2>
          <p className="muted">{t("Send this link to your squad so they can RSVP in their browser.")}</p>
          <Invite game={game}/>
          <input className="share-field" aria-label={t("Game link")} value={publicLink} readOnly onFocus={(e) => e.target.select()}/>
          <div className="button-row"><button className="secondary" onClick={copy}>{copied ? t("Copied") : t("Copy link")}</button>
            <a className="primary" href={whatsapp(shareMessage)} target="_blank" rel="noreferrer">{t("Share on WhatsApp ↗")}</a></div>
          {game.unassigned_credit > 0 && <Notice>{t("Organizer advance credit")} {money(game.unassigned_credit)}</Notice>}
        </section>}
      </div>
      {(game.manage || game.player) && <Assistant games={[game]} single/>}
      {(game.manage || game.player?.status === 'in') && ['confirmed','completed'].includes(game.status) &&
        <Coach game={game} manager={manager} player={playerToken || game.player_token}/>}
      {game.manage && isOpen && <MatchTools game={game} manager={manager} reload={reload}/>}
      {game.manage && game.settlements.length > 0 && <details className="card roster">
        <summary>{t("Payment history (")}{game.settlements.length})</summary>
        <dl className="receipt">{game.settlements.map((entry, index) =>
          <div key={index}><dt>{entry.kind === 'advance' ? t("Booking advance") : entry.kind === 'refund' ? t("Refund") : t("Player share")}</dt>
            <dd>{money(entry.amount)}</dd></div>)}</dl>
      </details>}
      {game.manage && <section className="card roster"><div className="card-heading"><h2>{t("Live roster")}</h2>
        {!game.private && <a className="secondary" href={whatsapp(t("Football reminder: check your RSVP and outstanding share at") + " " + publicLink)} target="_blank" rel="noreferrer">{t("Share reminder ↗")}</a>}</div>
        {game.roster.length ? <div className="table-wrap"><table><thead><tr><th>{t("Player")}</th><th>{t("RSVP")}</th><th>{t("Share")}</th><th>{t("Paid")}</th><th>{t("Balance")}</th></tr></thead>
          <tbody>{game.roster.map((player, index) => <tr key={index}><td>{player.name}{player.organizer ? " " + t("· Organizer") : ''}</td>
            <td>{player.offer?.expires ? t("Offered") : t(player.status)}</td><td>{money(player.share)}</td><td>{money(player.paid)}</td>
            <td>{player.balance < 0 ? money(-player.balance) + " " + t("credit") : money(player.balance)}</td></tr>)}</tbody></table></div> : <p className="muted">{t("Nobody has joined yet.")}</p>}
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
      const checkin = new URLSearchParams(location.search).get('checkin')
      if (checkin && /^[a-zA-Z0-9_-]+$/.test(checkin)) location.assign('/checkin/' + checkin)
      setPin('')
      setPassword('')
      await load()
    } catch (problem) { setError(problem.message) }
  }

  if (!rows) return <section className="card narrow owner-login">
    <p className="kicker">{t("Turf Manager")}</p><h1>{t("Owner desk")}</h1>
    <form onSubmit={login}>
      <label>{t("Owner email")}<input type="email" required={hosted} value={email} autoComplete="username" onChange={(e) => setEmail(e.target.value)}/></label>
      {email || hosted ? <label>{t("Password")}<input type="password" value={password} autoComplete="current-password" required onChange={(e) => setPassword(e.target.value)}/></label> :
        <label>{t("Local demo PIN")}<input value={pin} type="password" inputMode="numeric" onChange={(e) => setPin(e.target.value)} required/></label>}
      {!hosted && <p className="input-help">{t("Use your owner email or leave it empty for the local demo PIN 246810.")}</p>}<Notice error>{error}</Notice>
      <button className="primary">{t("Open owner desk")} <span aria-hidden="true">→</span></button></form>
  </section>

  const staff = rows[0]?.role === "staff"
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
    <section className="dash-head"><div><p className="kicker">{rows[0]?.venue}</p><h1>{t("Owner desk")}</h1>
      <p>{t("Manage your pitches and track bookings.")}</p></div><button className="secondary" onClick={async () => {
        try { await api('/owner/logout', { method: 'POST' }); setRows(null); setHistory(null) }
        catch (problem) { setError(problem.message) }
      }}>{t("Sign out")}</button></section>
    {!staff && <>
    <div className="card-heading"><h2>{t("Booking summary")}</h2><button className="secondary" aria-pressed={weekly} onClick={() => setWeekly(!weekly)}>
      {weekly ? t("Show selected day") : t("Show next 7 days")}</button></div>
    <p className="muted">{weekly ? t("Available dates over the next seven days from") + " " : t("Totals for") + " "}{date}</p>
    <div className="stat-grid owner-stats">
      <article className="card stat"><span>{t("Bookings")}</span><strong>{booked.length}</strong></article>
      <article className="card stat"><span>{t("Received")}</span><strong>{money(received)}</strong></article>
      <article className="card stat"><span>{t("Outstanding")}</span><strong>{money(due)}</strong></article>
      <article className="card stat"><span>{t("Open slots")}</span><strong>{summaryRows.filter((row) => row.status === 'open').length}</strong></article>
      <article className="card stat"><span>{t("No-shows")}</span><strong>{booked.filter((row) => row.status === 'no_show').length}</strong></article>
    </div>
    <div className="button-row"><button className="secondary" aria-expanded={editPrice}
      onClick={() => setEditPrice(!editPrice)}>{editPrice ? t("Hide pitch rates") : t("Edit pitch rates")}</button></div>
    {editPrice && <section className="card roster"><h2>{t("Pitch rates")}</h2>
      <p className="muted">{t("New bookings use the updated rate. Existing booking totals stay fixed.")}</p>
      <div className="pitch-grid">{pitchOptions.map((pitch) => <form key={pitch.court_id} onSubmit={(event) => savePrice(event, pitch)}>
        <label>{pitch.pitch} {t("per hour (₹)")}<input name="base" type="number" required min="100" max="50000" defaultValue={pitch.base_price / 100}/></label>
        <label>{t("From 6 PM (₹)")}<input name="evening" type="number" min="100" max="50000" placeholder={t("Use daytime rate")} defaultValue={pitch.evening_price ? pitch.evening_price / 100 : ''}/></label>
        <label>{t("Free cancellation cutoff (hours)")}<input name="windowHours" type="number" min="0" max="168" required defaultValue={pitch.free_hours}/></label>
        <button className="primary" disabled={busy}>{t("Save rate")}</button>
      </form>)}</div>
    </section>}
    <div className="button-row">
      <button className="secondary" onClick={async () => {
        try {
          const [jobs, events] = await Promise.all([api('/owner/reminders'), api('/owner/events')])
          setHistory({ jobs, events })
        } catch (problem) { setError(problem.message) }
      }}>{t("View reminders and payments")}</button>
      <button className="secondary" onClick={() => load()}>{t("Refresh calendar")}</button>
    </div>
    {history && <section className="card roster">
      <h3>{t("Reminder previews")}</h3>
      {!history.jobs.length && <p>{t("No upcoming previews.")}</p>}
      {history.jobs.map((job) => <p key={job.id}>{job.organizer} · {localDate(job.due)} · {localTime(job.due)} · {job.status} · {job.message || job.hours + t("h reminder")}</p>)}
      <h3>{t("Razorpay test events")}</h3>
      {!history.events.length && <p>{t("No test gateway events.")}</p>}
      {history.events.map((item, index) => <p key={index}>{item.organizer} · {money(item.amount)} · {item.status}</p>)}
    </section>}
    <Forecast/>
    <Operations/>
    </>}
    <section className="card roster"><h2>{t("Pitch calendar")}</h2><Calendar rows={rows} date={date} onChange={(value) => { setDate(value); setManual(null) }}/>
      <Notice error>{error}</Notice>
      {manual && <form className="manual" onSubmit={(event) => { event.preventDefault(); change(manual, 'manual', organizer) }}>
        <label>{manual.pitch} {t("at")} {localTime(manual.starts)}<input placeholder={t("Organizer name")} value={organizer} maxLength={60} required onChange={(e) => setOrganizer(e.target.value)}/></label>
        <button className="primary" disabled={busy}>{t("Save booking")}</button><button type="button" className="quiet" onClick={() => setManual(null)}>{t("Cancel")}</button>
      </form>}
      <div className="table-wrap"><table><thead><tr><th>{t("Time")}</th><th>{t("Pitch")}</th><th>{t("Status")}</th><th>{t("Organizer")}</th>{!staff && <th>{t("Received")}</th>}<th>{t("Actions")}</th></tr></thead>
        <tbody>{visible.map((slot) => <tr key={slot.id}><td>{localTime(slot.starts)}</td><td>{slot.pitch}</td>
          <td><Badge status={slot.status}/></td><td>{slot.organizer || '—'}</td>{!staff && <td>{slot.received == null ? '—' : money(slot.received)}</td>}
          <td><div className="table-actions">
            {slot.game_key && !staff && <a className="quiet" href={'/game/' + slot.game_key}>{t("Open game")}</a>}
            {slot.game_key && <a className="quiet" href={'/checkin/' + slot.game_key}>{t("Check in")}</a>}
            {slot.status === 'open' && <><button className="quiet" disabled={busy} onClick={() => { setManual(slot); setOrganizer('') }}>{t("Book")}</button>
              {!staff && <button className="quiet" disabled={busy} onClick={() => change(slot, 'block')}>{t("Block")}</button>}</>}
            {!staff && slot.status === 'blocked' && <button className="quiet" disabled={busy} onClick={() => change(slot, 'unblock')}>{t("Unblock")}</button>}
            {!staff && slot.status === 'confirmed' && slot.cancellable && <button className="quiet" disabled={busy} onClick={() => {
              if (window.confirm(t("Cancel this booking and apply its refund policy?"))) change(slot, 'cancel')
            }}>{t("Cancel booking")}</button>}
            {slot.status === 'confirmed' && slot.ended && <>
              <button className="quiet" disabled={busy} onClick={() => change(slot, 'complete')}>{t("Complete")}</button>
              <button className="quiet" disabled={busy} onClick={() => change(slot, 'no_show')}>{t("No-show")}</button></>}
          </div></td></tr>)}</tbody></table></div>
    </section>
  </div>
}

export default function App() {
  const [account, setAccount] = useState()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    api('/player/me', { signal: controller.signal }).then(setAccount).catch(problem => {
      if (!controller.signal.aborted) setError(problem.message)
    })
    function changed(event) {
      if (event.key === 'account-change' || event.persisted) location.reload()
    }
    window.addEventListener('storage', changed)
    window.addEventListener('pageshow', changed)
    return () => {
      controller.abort()
      window.removeEventListener('storage', changed)
      window.removeEventListener('pageshow', changed)
    }
  }, [])
  if (error) return <div className="shell"><Notice error>{error}</Notice><button onClick={() => location.reload()}>{t("Retry")}</button></div>
  if (account === undefined) return <div className="shell"><Skeleton/></div>
  return <Account.Provider value={account}><Routes/></Account.Provider>
}

function Routes() {
  const account = useContext(Account)
  if (location.pathname === '/admin') return <Frame><AdminPage/></Frame>
  if (location.pathname === '/profile') return <Frame><Profile account={account}/></Frame>
  const page = window.location.pathname
  if (page === '/demo') return <Frame><Demo/></Frame>
  if (page === '/organizer') return <Frame><Organizer/></Frame>
  if (page.startsWith('/checkin/')) return <Frame><CheckIn gameKey={page.split('/')[2]}/></Frame>
  const gameKey = /^\/game\/([\w-]+)\/?$/.exec(page)?.[1]
  return <Frame>{gameKey ? <GamePage gameKey={gameKey}/> : page === '/owner' ? <OwnerPage/> : <BookPage/>}</Frame>
}
