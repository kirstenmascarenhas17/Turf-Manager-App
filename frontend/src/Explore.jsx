import { useEffect, useState } from 'react'
import { t, lang, locale } from './locale'
import { api, venueKey, dateTime, dateKey, today, tz, localDate } from './shared'

let promptEvent
window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault()
  promptEvent = event
})

export function Preferences() {
  const [dark, setDark] = useState(document.documentElement.dataset.theme === 'dark')
  const [hint, setHint] = useState(false)
  const [installed, setInstalled] = useState(matchMedia('(display-mode: standalone)').matches || navigator.standalone)
  useEffect(() => {
    const done = () => setInstalled(true)
    window.addEventListener('appinstalled', done)
    return () => window.removeEventListener('appinstalled', done)
  }, [])
  return <div className="prefs">
    <select aria-label="Language / भाषा" defaultValue={lang} onChange={e => {
      localStorage.setItem('language', e.target.value)
      location.reload()
    }}>
      <option value="en">English</option><option value="hi">हिन्दी</option><option value="mr">मराठी</option>
    </select>
    <button className="secondary" title={t(dark ? 'Light mode' : 'Dark mode')} aria-label={t(dark ? 'Light mode' : 'Dark mode')} onClick={() => {
      const theme = dark ? 'light' : 'dark'
      document.documentElement.dataset.theme = theme
      localStorage.setItem('theme', theme)
      setDark(!dark)
    }}>{dark ? '☀' : '☾'}</button>
    {!installed && <button className="secondary install" aria-label={t('Install app')} title={t('Install app')} onClick={() => {
      if (!promptEvent) return setHint(!hint)
      promptEvent.prompt()
      promptEvent = null
      setHint(false)
    }}>⇩<span>{t('Install app')}</span></button>}
    {hint && !installed && <button className="install-help card" onClick={() => setHint(false)}>{t('Use your browser menu to install or add to Home Screen.')} ×</button>}
  </div>
}

export function Skeleton() {
  return <div role="status" aria-label={t('Loading Turf Manager…')} className="skeleton"><i/><i/><i/><i/></div>
}

const venues = [
  { name:'Five Yard Football Club', path:'/', x:36, y:34, formats:'5v5 · 6v6' },
  { name:'Harbour Football Park', path:'/harbour', x:68, y:67, formats:'6v6' },
]

export function Discovery({ slots = [], date = today() }) {
  const [expanded, setExpanded] = useState(false)
  const [nearby, setNearby] = useState(null)
  const [error, setError] = useState('')
  const active = venueKey === 'harbour' ? 1 : 0
  useEffect(() => {
    if (!expanded) return
    const controller = new AbortController()
    api('/slots?venue=' + (active ? 'five-yard' : 'harbour'), { signal: controller.signal })
      .then(rows => { setNearby(rows); setError('') })
      .catch(problem => { if (!controller.signal.aborted) setError(problem.message) })
    return () => controller.abort()
  }, [expanded, active])
  const [selected, select] = useState(venueKey === 'harbour' ? 1 : 0)
  const [zoom, scale] = useState(1)
  const venue = venues[selected]
  const rows = selected === active ? slots : nearby
  const open = rows?.filter(slot => slot.status === 'open' && dateKey.format(dateTime(slot.starts)) === date)
  return <details className="discovery card" onToggle={event => setExpanded(event.currentTarget.open)}>
    <summary>{t('Explore venues')} <span> Mumbai · 02</span></summary>
    <div className="atlas">
      <div className="map">
        <div className="land" style={{transform:'scale('+zoom+')', transformOrigin:venue.x+'% '+venue.y+'%'}}>
          <svg viewBox="0 0 600 300" preserveAspectRatio="none" aria-hidden="true">
            <defs><pattern id="streets" width="58" height="42" patternUnits="userSpaceOnUse" patternTransform="rotate(-24)">
              <rect width="58" height="42" fill="#e5eddc" stroke="#fff" strokeWidth="5"/>
            </pattern></defs>
            <path d="M40 0H520L482 54L515 95L446 152L480 195L365 281L260 300L184 248L202 206L111 172L136 76Z" fill="url(#streets)"/>
            <path d="M265 12L335 26L319 86L244 62ZM376 100L420 76L444 116L392 135Z" fill="#a7d7ae"/>
            <path d="M190 0L214 106L375 160L409 202L282 295M120 130L215 106L430 25M253 0L311 155L216 250" fill="none" stroke="white" strokeWidth="11"/>
            <path d="M190 0L214 106L375 160L409 202L282 295" fill="none" stroke="#f3b752" strokeWidth="4"/>
          </svg>
        </div>
        {venues.map((v,i) => <button key={v.name} className="pin" title={v.name} aria-label={v.name} aria-pressed={selected===i}
          style={{left:venue.x+(v.x-venue.x)*zoom+'%',top:venue.y+(v.y-venue.y)*zoom+'%'}}
          onClick={() => select(i)}>{i+1}</button>)}
        <div className="zoom">{[1,-1].map(n => <button key={n} aria-label={t(n>0?'Zoom in':'Zoom out')} disabled={n>0?zoom>=2:zoom<=1}
          onClick={() => scale(zoom+n*.5)}>{n>0?'+':'−'}</button>)}</div>
      </div>
      <div className="venue-list">
        <small>{t('Illustrative map · fictional venues')}</small>
        {venues.map((v,i) => <button className="secondary" key={v.name} aria-pressed={selected===i} onClick={() => select(i)}>{i+1}. {v.name} · {v.formats}</button>)}
        <div aria-live="polite" className="map-availability">
          <strong>{venue.name}</strong>
          <small>{localDate(Date.parse(date+'T12:00:00+05:30')/1000)}</small>
          {selected !== active && error ? <p role="alert">{error}</p> : open
            ? <span>{t('Open slots')} · {open.length}</span>
            : <span>{t('Loading pitch availability…')}</span>}
        </div>
        <a className="primary" href={selected===active ? '#availability' : venue.path+'?date='+date+'#availability'}>{t('Find a slot')} →</a>
      </div>
    </div>
  </details>
}

export function Calendar({ rows, date, onChange }) {
  const [expanded, toggle] = useState(false)
  const days = new Map()
  for (const row of rows) {
    const key = dateKey.format(dateTime(row.starts))
    if (!days.has(key)) days.set(key, {open:0,total:0})
    const counts = days.get(key)
    counts.total++
    if (row.status === 'open') counts.open++
  }
  const weekday = new Intl.DateTimeFormat(locale, {weekday:'short',timeZone:tz})
  const month = new Intl.DateTimeFormat(locale, {month:'short',timeZone:tz})
  if (!days.size) return null
  return <section className="calendar">
    <div className="cal-head"><button className="secondary" aria-expanded={expanded} onClick={() => toggle(!expanded)}>{t('Calendar')} {expanded?'−':'+'}</button>
      <strong>{localDate(Date.parse(date+'T12:00:00+05:30')/1000)}</strong>
      <div className="legend">{['Open','Limited','Closed'].map(label => <small key={label} className={label}>{t(label)}</small>)}</div>
    </div>
    <div className={'date-strip'+(expanded?' expanded':'')} aria-label={t('Choose a date')}>
      {[...days].sort(([a],[b])=>a.localeCompare(b)).map(([key,{open,total}])=>{
        const day = new Date(key+'T12:00:00+05:30')
        const state = !open?'Closed':open/total<=0.3?'Limited':'Open'
        return <button type="button" key={key} className={'day '+state+(key===date?' selected':'')}
          aria-pressed={key===date} onClick={() => onChange(key)}>
          <span>{key===today()?t('Today'):weekday.format(day)}</span><strong>{day.getDate()} {month.format(day)}</strong>
          <small>{open ? open+' '+t('open') : t('Closed')}</small>
        </button>
      })}
    </div>
  </section>
}
