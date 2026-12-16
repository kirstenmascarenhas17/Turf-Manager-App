import { useRef, useEffect, useState } from 'react'
import QRCode from 'qrcode-terminal/vendor/QRCode/index.js'
import { t } from './locale'
import { gameURL, localDate, localTime } from './shared'

export default function Invite({ game }) {
  const canvas = useRef(null)
  const [error, setError] = useState('')
  const { key, starts, pitch, venue } = game
  const url = gameURL(key)
  useEffect(() => {
    const ctx = canvas.current.getContext('2d')
    ctx.fillStyle = '#0b3227'
    ctx.fillRect(0,0,1080,540)
    ctx.strokeStyle = '#27654b'
    ctx.lineWidth = 3
    for (let r=160;r<550;r+=60) {
      ctx.beginPath()
      ctx.arc(930,440,r,0,Math.PI*2)
      ctx.stroke()
    }
    function line(text,y,size,color='#ffffff') {
      ctx.fillStyle=color
      ctx.font='bold '+size+'px system-ui'
      ctx.fillText(text,52,y,620)
    }
    line('TURF MANAGER   /   '+t('Match invitation'),84,30,'#d8f85c')
    line(venue,192,54)
    line(pitch,250,34)
    line(localDate(starts),365,38)
    line(localTime(starts)+' IST',455,66,'#d8f85c')
    const code=new QRCode(-1,1)
    code.addData(url)
    code.make()
    const unit=Math.floor(340/(code.getModuleCount()+8))
    const size=unit*(code.getModuleCount()+8)
    const x=880-Math.floor(size/2)
    ctx.fillStyle='#fff'
    ctx.fillRect(x,88,size,size)
    ctx.fillStyle='#071910'
    code.modules.forEach((row,j)=>row.forEach((dark,i)=>{
      if (dark) ctx.fillRect(x+(i+4)*unit,88+(j+4)*unit,unit,unit)
    }))
    ctx.fillStyle='#fff'
    ctx.textAlign='center'
    ctx.font='bold 28px system-ui'
    ctx.fillText(t('Scan to join'),880,476,320)
    ctx.textAlign='left'
  }, [starts, pitch, venue, url])

  async function exportCard(share) {
    setError('')
    try {
      const blob = await new Promise(resolve => canvas.current.toBlob(resolve))
      if (!blob) throw Error(t('Retry'))
      const file = new File([blob], 'turf-match.png', {type:'image/png'})
      if (share && navigator.canShare?.({ files:[file] })) {
        await navigator.share({ files:[file], text:venue+' '+url })
        return
      }
      const link = document.createElement('a')
      link.href = URL.createObjectURL(file)
      link.download = file.name
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href),30000)
    } catch (e) {
      if (e.name !== 'AbortError') setError(e.message)
    }
  }
  return <div className="invite">
    <canvas width="1080" height="540" ref={canvas} aria-label={t('Match invitation')+' '+venue+' '+localDate(starts)+' '+localTime(starts)}/>
    <div className="button-row">
      {navigator.canShare && <button className="secondary" onClick={()=>exportCard(true)}>{t('Share card')}</button>}
      <button className="secondary" onClick={()=>exportCard(false)}>{t('Download PNG')}</button>
    </div>
    {error && <p role="alert">{error}</p>}
  </div>
}
