import { useState, type FormEvent } from 'react'
import { WorkspaceIcon } from '../components/Icon'
import { api, errorText } from '../services/api'
import hero from '../styles/hero.jpg'

export function Landing() {
  return <>
    <section className="hero">
      <div className="hero-copy">
        <h1>Health information, with sources.</h1>
        <p>Ask general health questions, find hospitals and clinics in India, and review fictional medical reports in your local workspace.</p>
        <div className="actions"><a className="button" href="#assistant">Open assistant <WorkspaceIcon name="arrow" /></a><a className="button secondary" href="#discovery">Find care</a></div>
      </div>
      <div className="hero-media"><img src={hero} alt="Two people looking at a phone together" /></div>
    </section>
    <div className="landing-features">
      <a href="#assistant" className="card"><WorkspaceIcon name="sparkles" /><h2>Health assistant</h2><p>Ask a question or look for evidence in the local reference collection.</p></a>
      <a href="#discovery" className="card"><WorkspaceIcon name="pin" /><h2>Find care</h2><p>Browse mapped hospitals, clinics and doctor practices with source links.</p></a>
      <a href="#dashboard" className="card"><WorkspaceIcon name="file" /><h2>Review reports</h2><p>Transcribe a printed sample report, review its fields and save corrections.</p></a>
    </div>
    <p className="fine-print">Experimental and for fictional records. For an emergency in India, call <a href="tel:112">112</a>.</p>
  </>
}

export function Authentication({ register, signedIn }: { register: boolean; signedIn: () => Promise<void> }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const data = Object.fromEntries(new FormData(event.currentTarget))
    try {
      const created = await api<{ role: 'patient' | 'doctor' } | undefined>(
        register ? '/register' : '/login', { method: 'POST', body: JSON.stringify(data) },
      )
      await signedIn()
      location.hash = register && created ? (created.role === 'doctor' ? 'professional' : 'settings') : 'dashboard'
    } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  return <section className="auth card">
    <div className="square-icon"><WorkspaceIcon name="shield" /></div>
    <h1>{register ? 'Create an account' : 'Sign in'}</h1>
    <p className="muted">Use fictional information for this local research app.</p>
    <form className="form" onSubmit={submit}>
      {register && <label>Display name<input name="name" required maxLength={70} autoComplete="name" /></label>}
      <label>Email<input name="email" type="email" maxLength={254} required autoComplete="email" /></label>
      <label>Password<input name="password" type="password" maxLength={128} minLength={register ? 12 : 1} required autoComplete={register ? 'new-password' : 'current-password'} /></label>
      {register && <label>Account type<select name="role"><option value="patient">Patient</option><option value="doctor">Doctor</option></select></label>}
      {error && <p className="error" role="alert">{error}</p>}
      <button className="button" disabled={busy}>{busy ? 'Working…' : register ? 'Create account' : 'Sign in'}</button>
    </form>
    <p>{register ? 'Already have an account? ' : 'New to EzCare? '}<a href={register ? '#login' : '#register'}>{register ? 'Sign in' : 'Create an account'}</a></p>
  </section>
}
