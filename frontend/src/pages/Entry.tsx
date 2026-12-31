import { useEffect, useState, type FormEvent } from 'react'
import { WorkspaceIcon } from '../components/Icon'
import { api, errorText } from '../services/api'
import { useLanguage } from '../services/Language'
import hero from '../styles/hero.jpg'

export function Landing() {
  const { t } = useLanguage()
  return <>
    <section className="hero">
      <div className="hero-copy">
        <h1>{t('Health information, with sources.')}</h1>
        <p>{t('Ask a health question, understand a report, or find doctors and hospitals in India.')}</p>
        <div className="actions"><a className="button" href="#assistant">{t('Open assistant')} <WorkspaceIcon name="arrow" /></a><a className="button secondary" href="#discovery">{t('Find care')}</a></div>
      </div>
      <div className="hero-media"><img src={hero} alt="Two people looking at a phone together" /></div>
    </section>
    <div className="landing-features">
      <a href="#assistant?topic=medication" className="card"><WorkspaceIcon name="pill" /><h2>{t('Medication information')}</h2><p>{t('Look up a medicine')}</p></a>
      <a href="#discovery" className="card"><WorkspaceIcon name="pin" /><h2>{t('Find care')}</h2><p>Browse mapped hospitals, clinics and doctor practices with source links.</p></a>
      <a href="#reports" className="card"><WorkspaceIcon name="file" /><h2>{t('Review a report')}</h2><p>Upload, check the extracted values, and correct the transcription.</p></a>
    </div>
  </>
}

export function Authentication({ register, signedIn }: { register: boolean; signedIn: () => Promise<void> }) {
  const { t } = useLanguage()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [role,setRole] = useState('patient')
  const [transferAvailable,setTransferAvailable] = useState(false)
  useEffect(() => {
    if (!register) return
    const controller = new AbortController()
    void api<{available:boolean}>('/guest-transfer',{signal:controller.signal})
      .then(result => setTransferAvailable(result.available)).catch(() => {})
    return () => controller.abort()
  }, [register])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const form = new FormData(event.currentTarget)
    const { transfer_guest, ...data } = Object.fromEntries(form)
    try {
      const created = await api<{ role: 'patient' | 'doctor' } | undefined>(
        register ? '/register' : '/login', { method: 'POST', body: JSON.stringify(register ? { ...data, transfer_guest: transfer_guest === 'yes' } : data) },
      )
      await signedIn()
      location.hash = register && created ? (created.role === 'doctor' ? 'professional' : 'settings') : 'assistant'
    } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  return <section className="auth card">
    <div className="square-icon"><WorkspaceIcon name="shield" /></div>
    <h1>{t(register ? 'Create an account' : 'Sign in')}</h1>
    <p className="muted">{t(register ? 'Choose a patient or doctor account to set up your workspace.' : 'Access your reports, appointments and care team.')}</p>
    <form className="form" onSubmit={submit}>
      {register && <label>{t('Display name')}<input name="name" required maxLength={70} autoComplete="name" /></label>}
      <label>{t('Email')}<input name="email" type="email" maxLength={254} required autoComplete="email" /></label>
      <label>{t('Password')}<input name="password" type="password" maxLength={128} minLength={register ? 12 : 1} required autoComplete={register ? 'new-password' : 'current-password'} /></label>
      {register && <label>{t('Account type')}<select name="role" value={role} onChange={event => setRole(event.target.value)}><option value="patient">{t('Patient')}</option><option value="doctor">{t('Doctor')}</option></select>
        <small>{t('Doctor accounts need a credential review before accepting consultations.')}</small></label>}
      {register && role === 'patient' && transferAvailable && <label className="check"><input type="checkbox" name="transfer_guest" value="yes" />
        {t('I consent to saving my guest reports and measurements to this patient account and enabling local record access.')}
        {' '}{t('This also saves the latest reported symptom details, when available.')}</label>}
      {error && <p className="error" role="alert">{error}</p>}
      <button className="button" disabled={busy}>{t(busy ? 'Working…' : register ? 'Create account' : 'Sign in')}</button>
    </form>
    <p>{t(register ? 'Already have an account?' : 'New to EzCare?')}{' '}<a href={register ? '#login' : '#register'}>{t(register ? 'Sign in' : 'Create an account')}</a></p>
    {!register && <a href="#recover">{t('Recover account with a code')}</a>}
  </section>
}

export function Recovery() {
  const [failure,setFailure] = useState('')
  const [saved,setSaved] = useState(false)
  const [busy,setBusy] = useState(false)
  return <section className="card auth stack"><h1>Recover local account</h1>
    <p>Use the one-time code saved in Settings or issued to you by your local administrator.</p>
    {saved ? <p role="status">Password reset. <a href="#login">Sign in with the new password</a>.</p> :
      <form className="form" onSubmit={event => {
        event.preventDefault(); setBusy(true); setFailure('')
        const values = Object.fromEntries(new FormData(event.currentTarget))
        void api('/recovery',{method:'POST',body:JSON.stringify(values)}).then(() => setSaved(true), error => setFailure(errorText(error)))
          .finally(() => setBusy(false))
      }}><label>Email<input type="email" name="email" required maxLength={254} autoComplete="email" /></label>
        <label>Recovery code<input name="code" required minLength={32} maxLength={32} autoComplete="one-time-code" /></label>
        <label>New password<input type="password" name="password" minLength={12} maxLength={128} required autoComplete="new-password" /></label>
        {failure && <p role="alert" className="error">{failure}</p>}
        <button className="button" disabled={busy}>Reset password</button></form>}
  </section>
}
