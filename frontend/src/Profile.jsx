import { ProviderLogin } from './Production'
import { t } from './locale'
import { useState } from 'react'
import { api } from './shared'

export default function Profile({ account }) {
  const [register, setRegister] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const action = account ? 'profile' : register ? 'register' : 'login'

  async function send(path, body) {
    setBusy(true)
    setError('')
    try {
      await api('/player/' + path, { body })
      localStorage.setItem('account-change', String(Date.now()))
      location.replace(path === 'logout' || path === 'profile' ? '/profile' : '/organizer')
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  return <> <ProviderLogin/> <section className="account-panel">
    <div className="player-card">
      <p className="kicker">{account ? '@' + account.username : t("Player account")}</p>
      <h1>{account ? account.name : t("Keep your games together")}</h1>
      {account ? <>
        <p>{account.position === 'Any' ? t("Any position") : t(account.position)}</p>
        <a className="primary" href="/organizer">{t("My games (")}{Object.keys(account.games).length}) →</a>
      </> : <p>{t("Sign in before booking or joining a game to access it on another device. Guest games stay in the original browser.")}</p>}
    </div>
    <form className="card account-form" onSubmit={e => {
      e.preventDefault()
      send(action, Object.fromEntries(new FormData(e.currentTarget)))
    }}>
      <h2>{account ? t("Your profile") : register ? t("Create your account") : t("Sign in")}</h2>
      {!account && <><label>{t("Username")}<input name="username" required pattern="[a-zA-Z0-9_]{3,32}" autoComplete="username"/>
        <small>{t("3–32 letters, numbers or underscores")}</small></label>
        <label>{t("Password")}<input type="password" name="password" required minLength={12} maxLength={128}
          autoComplete={register ? 'new-password' : 'current-password'}/><small>{t("At least 12 characters")}</small></label></>}
      {(account || register) && <>
        <label>{t("Display name")}<input name="name" required maxLength={60} defaultValue={account?.name}/></label>
        <label>{t("Preferred position")}<select name="position" defaultValue={account?.position || 'Any'}>
          {['Any', 'Goalkeeper', 'Defender', 'Midfielder', 'Forward'].map(value =>
            <option key={value} value={value}>{t(value)}</option>)}
        </select></label>
        <small>{t("Your name will be suggested for future games.")}</small>
      </>}
      {error && <p role="alert" className="notice error">{error}</p>}
      <button className="primary" disabled={busy}>{account ? t("Save profile") : register ? t("Create account") : t("Sign in")}</button>
      <button className="quiet" type="button" disabled={busy} onClick={() => {
        if (account) return send('logout', {})
        setError('')
        setRegister(!register)
      }}>{account ? t("Sign out") : register ? t("Already registered? Sign in") : t("Create a player account")}</button>
    </form>
  </section></>
}
