import { useEffect, useState } from 'react'
import QRCode from 'qrcode-terminal/vendor/QRCode/index.js'
import { api, gameURL, labels, localDate, localTime, money, whatsapp } from './shared'

function CheckCode({ gameKey }) {
  const target = '/checkin/' + gameKey
  const code = new QRCode(-1, 1)
  code.addData(new URL(target, location.origin).href)
  code.make()
  const size = code.getModuleCount() + 8
  return <a href={target} className="check-code">
    <svg viewBox={'0 0 ' + size + ' ' + size} shapeRendering="crispEdges" aria-label="Match check-in QR">
      <rect width={size} height={size} fill="white"/>
      {code.modules.map((row, y) => row.map((dark, x) => dark &&
        <rect key={x} x={x + 4} y={y + 4} width="1" height="1"/>))}
    </svg>Open staff check-in</a>
}

export function MatchTools({ game, manager, reload }) {
  const [weeks, setWeeks] = useState(2)
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const headers = { 'X-Game-Manager': manager }
  const path = '/games/' + game.key
  async function run(work) {
    setBusy(true)
    setError('')
    try { await work() }
    catch (problem) { setError(problem.message) }
    finally { setBusy(false) }
  }
  function plan(duplicate) {
    run(async () => {
      const body = { weeks: duplicate ? 1 : weeks, duplicate }
      const dates = await api(path + '/repeat', { body, headers })
      setPreview({ body, dates })
    })
  }
  function book() {
    run(async () => {
      const body = { ...preview.body, prices: preview.dates.map((date) => date.price) }
      const games = await api(path + '/repeat', { headers, body })
      for (const item of games) sessionStorage.setItem('manager:' + item.key, item.manager)
      location.assign('/organizer')
    })
  }
  function cancel(following) {
    if (!window.confirm('Apply the cancellation policy to ' + (following ? 'this and all later dates?' : 'this match?'))) return
    run(async () => {
      await api(path + '/cancel?following=' + following, { method: 'POST', headers })
      await reload()
    })
  }
  return <section className="card roster tools">
    <div><h2>Manage match</h2>
      {game.substitute ? <div>
        <label>Single-use link · valid up to 15 minutes<input readOnly onFocus={(e) => e.target.select()} value={gameURL(game.key) + '?sub=' + game.substitute}/></label>
        <a className="secondary" href={whatsapp('One spot open! ' + gameURL(game.key) + '?sub=' + game.substitute)}>Find a substitute ↗</a>
      </div> : game.available > 0 && <button disabled={busy} className="secondary" onClick={() => run(async () => {
        await api(path + '/substitute', { method: 'POST', headers })
        await reload()
      })}>Create substitute link</button>}
      {!game.gateway && <><div className="button-row">
        <button className="secondary" disabled={busy} onClick={() => plan(true)}>Duplicate next week</button>
        <select aria-label="Additional weeks" value={weeks} onChange={(e) => { setWeeks(Number(e.target.value)); setPreview(null) }}>
          {[1, 2, 3, 4].map((n) => <option key={n} value={n}>{n} more {n === 1 ? 'week' : 'weeks'}</option>)}
        </select>
        <button className="secondary" disabled={busy} onClick={() => plan(false)}>Preview weekly dates</button>
      </div>
      {preview && <div className="notice">
        {preview.dates.map((date) => <p key={date.starts}>{localDate(date.starts)} · {localTime(date.starts)} · {date.open ? money(date.price) : 'Unavailable'}</p>)}
        {preview.dates.every((date) => date.open) && <button className="primary" disabled={busy} onClick={book}>
          Book and simulate {money(preview.dates.reduce((sum, date) => sum + date.price / 4, 0))} advance</button>}
      </div>}
      <p className="input-help">Full refund at least {game.free_hours} hours before kick-off. Later cancellations retain the advance.</p>
      <button className="quiet" disabled={busy} onClick={() => cancel(false)}>Cancel this date</button>
      {game.series && <button className="quiet" disabled={busy} onClick={() => cancel(true)}>Cancel this and later dates</button>}</>}
      {error && <p role="alert" className="notice error">{error}</p>}
    </div><CheckCode gameKey={game.key}/>
  </section>
}

export function Organizer() {
  const [games, setGames] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const keys = Object.keys(sessionStorage).filter((key) => key.startsWith('manager:'))
    const load = async () => {
      const results = await Promise.allSettled(keys.map((key) => api('/games/' + key.slice(8), {
        headers: { 'X-Game-Manager': sessionStorage.getItem(key) },
      })))
      setGames(results.filter((row) => row.value?.manage).map((row) => row.value).sort((a, b) => a.starts - b.starts))
      if (results.some((row) => row.reason && row.reason.status !== 404)) setError('Some matches could not be loaded.')
    }
    load()
    const timer = setInterval(load, 10000)
    return () => clearInterval(timer)
  }, [])
  return <div className="workspace"><div className="dash-head"><div><h1>My games</h1>
    <p>Matches organized in this browser tab</p></div><a className="primary" href="/">Book a pitch</a></div>
    {error && <p role="alert">{error}</p>}
    {games?.length === 0 && <p className="card">Book your first match to start tracking attendance and payments.</p>}
    <div className="pitch-grid">{games?.map((game) => <article className="card" key={game.key}>
      <p className="kicker">{game.venue} · {labels[game.status]}</p>
      <h3>{localDate(game.starts)} · {localTime(game.starts)}</h3>
      <p>{game.pitch} · {game.count}/{game.capacity} in · {game.available} open</p>
      <p>{money(game.received)} received of {money(game.total)}</p>
      {game.rsvp_open && game.roster.filter((person) => person.balance > 0).map((person, index) =>
        <p key={index}>{person.name} owes {money(person.balance)}</p>)}
      <a className="secondary" href={'/game/' + game.key}>Open match</a>
    </article>)}</div></div>
}

export function CheckIn({ gameKey }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const path = '/checkin/' + gameKey
  useEffect(() => {
    api(path).then(setData).catch((problem) => setError(problem.message))
  }, [path])
  async function mark(id) {
    try {
      await api(path + '/' + id, { method: 'POST' })
      setData(await api(path))
      setError('')
    } catch (problem) { setError(problem.message) }
  }
  return <section className="card narrow"><h1>Match check-in</h1>
    {error && <p className="notice error">{error} <a href={'/owner?checkin=' + encodeURIComponent(gameKey)}>Staff sign-in</a></p>}
    {data && <><p>{data.pitch} · {localDate(data.starts)} · {localTime(data.starts)}</p>
      <CheckCode gameKey={gameKey}/>
      <h3>{data.players.filter((player) => player.created).length} of {data.players.length} arrived</h3>
      {data.players.map((player) => <div className="card-heading" key={player.id}>{player.name}
        <button className="secondary" disabled={!!player.created || data.status !== 'confirmed'} onClick={() => mark(player.id)}>
          {player.created ? 'Arrived ' + localTime(player.created) : 'Mark arrived'}</button></div>)}</>}
  </section>
}

export function Operations() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  async function open() {
    try {
      const [rows, log] = await Promise.all([api('/owner/report'), api('/owner/activity')])
      setData({ rows, log })
    } catch (problem) { setError(problem.message) }
  }
  return <section className="card roster"><div className="card-heading">
    <button className="secondary" onClick={open}>View analytics and activity</button>
    <a href="/api/owner/report?download=true" className="secondary">Export CSV</a></div>
    {error && <p role="alert">{error}</p>}
    {data && <><h3>Occupancy and test payments</h3><p>Past 27 days through six days ahead · IST</p>
      <div className="table-wrap report"><table><thead><tr><th>Day</th><th>Hour</th><th>Occupancy</th><th>Booked</th><th>Cancelled</th><th>No-shows</th><th>Net demo receipts</th></tr></thead>
        <tbody>{data.rows.map((row) => <tr key={row.day + row.hour}><td>{row.day}</td><td>{row.hour}</td>
          <td><meter value={row.occupancy_pct} max="100"/> {row.occupancy_pct}%</td><td>{row.booked}/{row.slots}</td>
          <td>{row.cancelled}</td><td>{row.no_shows}</td><td>{money(row.net_paise)}</td></tr>)}</tbody></table></div>
      <h3>Staff activity</h3>
      {data.log.map((row) => <p key={row.id}>{localDate(row.created)} · {localTime(row.created)} · {row.actor} · {row.action}</p>)}
    </>}
  </section>
}

export function Demo() {
  const [clips, setClips] = useState([])
  useEffect(() => {
    api('/demo/clips').then(setClips).catch(() => setClips([]))
  }, [])
  const [error, setError] = useState('')
  async function play() {
    try {
      const game = await api('/demo/player', { method: 'POST' })
      location.assign('/game/' + game.key)
    } catch (problem) { setError(problem.message) }
  }
  return <section className="workspace"><div className="dash-head"><div><p className="kicker">Turf Manager</p>
    <h1>Try a match</h1><p>Three ways to explore a football booking</p></div></div>
    <div className="stat-grid personas">
      <article className="card"><h3>Organizer</h3><p>Pick a slot using 9000000000 and demo code 123456.</p><a className="primary" href="/">Try as organizer</a></article>
      <article className="card"><h3>Player</h3><p>Create or join a local sample booking with nine players.</p><button className="primary" onClick={play}>Try as player</button></article>
      <article className="card"><h3>Owner</h3><p>See pitch occupancy and manage bookings. Local PIN 246810.</p><a className="primary" href="/owner">Try as owner</a></article>
    </div>{error && <p className="notice error">{error}</p>}
    <article className="card roster"><h3>One slot, 12 simultaneous requests</h3>
      <p>SQLite integration test · 1 successful hold · 11 conflicts · 0 duplicate bookings</p>
      {clips.map((clip) => <figure key={clip}>
        <figcaption>{clip === 'player' ? 'Mobile player' : 'Organizer and owner'}</figcaption>
        <video controls preload="metadata" width="100%" src={'/api/demo/clips/' + clip}/>
      </figure>)}
      <a className="secondary" href="https://github.com/kirstenmascarenhas17/Turf-Manager-App/actions/workflows/checks.yml">Walkthrough recordings in successful CI runs ↗</a>
    </article>
  </section>
}
