import { useEffect, useState } from 'react'
import { api, dateKey, dateTime, localDate, localTime, money, labels } from './shared'
import { lang, t } from './locale'
import { classify } from './intents'
import './smart.css'

const say = (en, hi, mr) => ({en,hi,mr})[lang]
const when = start => localDate(start)+' · '+localTime(start)
const questions = {
  next:say('Upcoming bookings','अगला मैच कब है','पुढचा सामना कधी आहे'),
  unpaid:say('Who has not paid?','किसका भुगतान बाकी है','कोणाचे पैसे बाकी आहेत'),
  mine:say('My share','मेरा हिस्सा','माझा वाटा'),
  spots:say('Open places','कितनी जगह खाली है','किती जागा आहेत'),
  history:say('Past matches','पिछले मैच','मागील सामने'),
}

function answer(game,intent) {
  if (['paid','unpaid'].includes(intent)) {
    if (!game.manage) return say('Only the organizer can see individual payments.','केवल आयोजक भुगतान देख सकते हैं।','फक्त आयोजक भरणे पाहू शकतात.')
    const key = intent === 'paid' ? 'paid' : 'balance'
    const rows = game.roster.filter(p=>p[key]>0)
    return rows.map(p=>p.name+' · '+money(p[key])).join(', ') || say('No matching payments.','कोई भुगतान नहीं मिला।','नोंदी नाहीत.')
  }
  if (intent === 'mine') {
    const p = game.player
    return p ? [t('Your share')+' '+money(p.share),t('Paid')+' '+money(p.paid),
      t(p.balance<0?'Credit':'Amount due')+' '+money(Math.abs(p.balance))].join(' · ')
      : say('No player share linked.','खिलाड़ी का हिस्सा नहीं है।','खेळाडूचा वाटा नाही.')
  }
  if (intent === 'spots') return game.count+'/'+game.capacity+' · '+game.available+' '+t('open')
  if (intent === 'cancel') return t('Free cancellation cutoff (hours)')+' · '+game.free_hours
  if (intent === 'total') return [t('Pitch total')+' '+money(game.total),t('Received')+' '+money(game.received),
    game.status === 'cancelled' ? t('Cancelled') : t('Outstanding')+' '+money(Math.max(0,game.total-game.received))].join(' / ')
  return game.pitch+' · '+labels[game.status]
}

export function Assistant({games, single=false}) {
  const [query,setQuery] = useState('')
  const [asked,setAsked] = useState('')
  const intent = classify(asked)
  const matches = games.filter(g=>intent==='history' ? g.ended : intent==='next'
    ? g.upcoming && ['confirmed','held'].includes(g.status) : true)
  return <details className="card smart">
    <summary>{say('Booking & payment assistant','बुकिंग और भुगतान सहायक','बुकिंग आणि पेमेंट सहाय्यक')}</summary>
    <form className="ask" onSubmit={e=>{e.preventDefault();setAsked(query.trim())}}>
      <input required maxLength={180} aria-label={t('My games')} value={query} onChange={e=>setQuery(e.target.value)} placeholder={questions.unpaid}/>
      <button className="primary">{say('Ask','पूछें','विचारा')}</button>
    </form>
    <div className="button-row">{Object.entries(questions).filter(([key])=>!single || !['next','history'].includes(key)).map(([key,text])=>
      <button className="secondary" key={key} onClick={()=>{setAsked(text);setQuery(text)}}>{text}</button>)}</div>
    {asked && <div aria-live="polite" className="answer">
      {!intent ? say('Try a suggested question.','सुझाया गया सवाल पूछें।','सुचवलेला प्रश्न विचारा.') : !matches.length
        ? say('No matching games.','कोई मैच नहीं मिला।','सामने आढळले नाहीत.')
        : matches.map(g=><div key={g.key}><strong>{g.venue} · {when(g.starts)}</strong><p>{answer(g,intent)}</p></div>)}
    </div>}
  </details>
}

export function Picks({date, choose, current}) {
  const [result,setResult] = useState(null)
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  async function find(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const params = new URLSearchParams({date,size:form.get('size'),hour:form.get('hour'),budget:Number(form.get('budget'))*100})
    setBusy(true); setError(''); setResult(null)
    try {setResult(await api('/suggestions?'+params))} catch(e){setError(e.message)}
    finally {setBusy(false)}
  }
  return <details className="card smart">
    <summary>{say('Find my best pitch','मेरे लिए मैदान खोजें','योग्य मैदान शोधा')} · {date}</summary>
    <form className="filters" onSubmit={find}>
      <label>{t('players')}<input type="number" name="size" min="1" max="12" defaultValue="10" required/></label>
      <label>{t('Time')} (IST)<select name="hour" defaultValue="19">{[7,8,16,17,18,19,20,21].map(h=><option key={h} value={h}>{h}:00</option>)}</select></label>
      <label>{say('Max total','अधिकतम किराया','कमाल भाडे')} (₹)<input type="number" name="budget" min="1" placeholder="—"/></label>
      <button disabled={busy} className="primary">{t('Find a slot')}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <>
      <p className="muted">{say('Ranked by time, fit, price and past bookings','समय, क्षमता, किराया और पिछली बुकिंग के अनुसार','वेळ, क्षमता, भाडे आणि मागील बुकिंगनुसार')} ({result.history})</p>
      {!result.picks.length && <p>{t('Unavailable')}</p>}
      {result.picks.map(p=><button key={p.id} className="pick secondary" onClick={()=>{
        if(p.venue_key===current) choose(p)
        else location.assign((p.venue_key==='harbour'?'/harbour':'/')+'?date='+date+'&slot='+p.id+'#availability')
      }}><strong>{p.venue} · {p.pitch}</strong><span>{localTime(p.starts)} · {p.capacity} {t('players')} · {money(p.price)} →</span></button>)}
    </>}
  </details>
}

export function Forecast() {
  const [data,setData]=useState(null)
  const [error,setError]=useState('')
  async function run(){
    setError('')
    try {setData(await api('/owner/forecast'))} catch(e){setError(e.message);setData(null)}
  }
  return <section className="card smart">
    <button className="secondary" onClick={run}>{say('Forecast demand & show insights','माँग का अनुमान और सुझाव','मागणीचा अंदाज आणि सूचना')}</button>
    {error && <p role="alert">{error}</p>}
    {data && <div className="answer" aria-live="polite">
      <strong>{t('Show next 7 days')} · {data.secured}/{data.upcoming} {t('Booked')}</strong>
      <p>{say('Estimated bookings','अनुमानित बुकिंग','अंदाजित बुकिंग')} · {data.expected ?? say('Need 8 past slots and upcoming inventory','8 पुराने और आगामी स्लॉट चाहिए','8 मागील आणि पुढील स्लॉट आवश्यक')}</p>
      <p>{say('Past slots booked','पुराने बुक स्लॉट','मागील बुक वेळा')} · {data.booked}/{data.history} · {data.cancelled} {t('Cancelled')}</p>
      {data.no_shows>0 && <p>{t('No-shows')} · {data.no_shows} / {data.booked}. {say('Send a confirmation request before kickoff and track whether missed sessions fall.','मैच से पहले पुष्टि माँगें और अनुपस्थिति पर नज़र रखें।','सामन्यापूर्वी पुष्टी मागा आणि गैरहजेरीचे प्रमाण तपासा.')}</p>}
      {data.cancelled>0 && <p>{t('Cancelled')} · {data.cancelled}. {say('Offer released slots to waiting groups before changing prices.','दर बदलने से पहले खाली समय प्रतीक्षा सूची को दें।','दर बदलण्याआधी रिकाम्या वेळा प्रतीक्षेतील गटांना द्या.')}</p>}
      {data.windows.map((w,i)=><p key={w.starts}><strong>{when(w.starts)} · {w.chance}%</strong> ({w.samples} {say('past slots','पुराने स्लॉट','मागील वेळा')}) · {i===0
        ? say('Stronger demand. Keep this window available before offering discounts.','अधिक माँग। छूट देने से पहले समय खुला रखें।','जास्त मागणी. सवलतीपूर्वी वेळ खुली ठेवा.')
        : say('Weaker demand. Try a group offer and track uptake.','कम माँग। समूह छूट आज़माएँ।','कमी मागणी. गट सवलत वापरून पहा.')}</p>)}
      {!data.windows.length && <p>{data.secured===data.upcoming && data.upcoming ? say('Fully booked. Start a waitlist.','सभी बुक हैं। प्रतीक्षा सूची बनाएँ।','सर्व बुक आहेत. प्रतीक्षा यादी करा.') :
        say('No reliable peak yet. Keep rates steady and collect more history.','अभी दरें स्थिर रखें और अधिक आँकड़े जुटाएँ।','दर स्थिर ठेवा आणि अधिक नोंदी गोळा करा.')}</p>}
      <small>{say('Estimate from up to 12 weeks of inventory. Includes confirmed bookings.','12 सप्ताह तक के आँकड़े। पक्की बुकिंग शामिल हैं।','12 आठवड्यांपर्यंतच्या नोंदी. निश्चित बुकिंग समाविष्ट.')}</small>
    </div>}
  </section>
}

export function Coach({game,manager,player}) {
  const [data,setData]=useState(null)
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const [saved,setSaved]=useState(false)
  const path='/games/'+game.key
  const ended=game.ended
  const headers={}
  if(manager) headers['X-Game-Manager']=manager
  if(player) headers['X-Game-Player']=player
  useEffect(()=>{
    const controller=new AbortController()
    const headers={}
    if(manager) headers['X-Game-Manager']=manager
    if(player) headers['X-Game-Player']=player
    api(path+'/coach',{headers,signal:controller.signal}).then(setData).catch(e=>{
      if(!controller.signal.aborted) setError(e.message)
    })
    return ()=>controller.abort()
  },[path,manager,player,game.count,ended])
  async function save(route,body) {
    setBusy(true);setError('');setSaved(false)
    try {
      if(route) await api(path+route,{headers,body})
      setData(await api(path+'/coach',{headers}))
      setSaved(!!route)
    } catch(e){setError(e.message)}
    finally {setBusy(false)}
  }
  const summary=data?.summary
  const best=data?.options[0]
  return <section className="card smart">
    <div className="card-heading"><h2>{summary ? say('Match recap','मैच सारांश','सामना सारांश') : say('Match planner','मैच योजना','सामना नियोजन')}</h2>
      <button className="secondary" disabled={busy} onClick={()=>save()}>{t('Refresh calendar')}</button></div>
    {error && <p role="alert">{error}</p>}
    {saved && <p role="status">{say('Saved','सहेजा गया','जतन केले')}</p>}
    {data && <>
      {summary && <div className="answer">
        <strong>{game.venue} · {when(game.starts)}</strong>
        <p>{summary.score ? summary.score.join(' – ')+' · '+(summary.score[0]===summary.score[1]?say('Draw','बराबरी','बरोबरी'):say('Winner','विजेता','विजेता')+' '+(summary.score[0]>summary.score[1]?'A':'B')) : say('Score not recorded','स्कोर दर्ज नहीं','गुण नोंदले नाहीत')}</p>
        <p>{summary.checked_in}/{data.count} {t('arrived')} · {t('Received')} {money(game.received)} / {money(game.total)}</p>
      </div>}
      {summary && <p>{summary.score && <>{say('Total goals','कुल गोल','एकूण गोल')} · {summary.score[0]+summary.score[1]}. </>}
        {game.total>game.received ? t('Outstanding')+' '+money(game.total-game.received) : say('Pitch fully paid.','मैदान का पूरा भुगतान हो गया।','मैदानाचे पूर्ण भाडे भरले.')}</p>}
      {summary?.players && <details><summary>{say('Record final score & ratings','स्कोर और रेटिंग दें','गुण आणि रेटिंग नोंदवा')}</summary>
        <form onSubmit={e=>{
          e.preventDefault()
          const form=new FormData(e.currentTarget)
          const stars={}
          for(const p of summary.players) if(form.get('p'+p.id)) stars[p.id]=Number(form.get('p'+p.id))
          save('/result',{home:Number(form.get('home')),away:Number(form.get('away')),stars})
        }}>
          <div className="form-row">{['home','away'].map((name,i)=><label key={name}>{i?'B':'A'}<input type="number" name={name} min="0" max="99" required defaultValue={summary.score?.[i]}/></label>)}</div>
          {summary.players.map(p=><label key={p.id}>{p.name}<select name={'p'+p.id} defaultValue={p.stars||''}><option value="">—</option>
            {[1,2,3,4,5].map(n=><option key={n} value={n}>{n} / 5</option>)}</select></label>)}
          <button className="primary" disabled={busy}>{say('Save result','परिणाम सहेजें','निकाल जतन करा')}</button>
        </form></details>}
      {game.manage && !summary && <div>
        <h3>{say('Suggested teams','सुझाई गई टीमें','सुचवलेले संघ')}</h3>
        {data.teams.length ? <div className="pitch-grid">{data.teams.map((side,i)=><div className="answer" key={i}><strong>{i?'B':'A'}</strong> · {side.join(', ')}</div>)}</div> : <p>{say('At least two confirmed players needed.','दो खिलाड़ियों की ज़रूरत है।','दोन खेळाडू आवश्यक.')}</p>}
        <small>{data.experienced}/{data.count} {say('with past ratings. Others start at 3/5. Positions are considered.','की पुरानी रेटिंग है। अन्य 3/5 से शुरू करते हैं। स्थान भी गिने जाते हैं।','मागील रेटिंग आहेत. इतरांसाठी 3/5. स्थानही विचारात घेतले जाते.')}</small>
      </div>}
      <h3>{say('Next match availability','अगले मैच की उपलब्धता','पुढील सामन्याची उपलब्धता')}</h3>
      {!best ? <p>{t('Unavailable')}</p> : <>
        <p>{best.votes ? when(best.starts)+' · '+best.votes+'/'+data.count+' '+t('players') : say('No votes yet. Pick all times you can play.','सभी अनुकूल समय चुनें।','जमणाऱ्या सर्व वेळा निवडा.')}</p>
        {best.votes>0 && game.manage && <a className="secondary" href={(game.venue==='Harbour Football Park'?'/harbour':'/')+'?date='+dateKey.format(dateTime(best.starts))+'&slot='+best.id+'#availability'}>{t('Book a pitch')} →</a>}
        <details><summary>{say('Compare times','समय देखें','वेळा पहा')}</summary>
          <form onSubmit={e=>{e.preventDefault(); save('/availability',{slots:new FormData(e.currentTarget).getAll('slot').map(Number)})}}>
            <div className="vote-list">{data.options.map(o=><label className="check" key={o.id}>
              {data.can_vote && <input type="checkbox" name="slot" value={o.id} defaultChecked={o.mine} onChange={()=>setSaved(false)}/>}
              {when(o.starts)} · {o.votes}/{data.count}</label>)}</div>
            {data.can_vote && <button disabled={busy} className="primary">{say('Save availability','समय सहेजें','वेळा जतन करा')}</button>}
          </form>
        </details>
      </>}
    </>}
  </section>
}
