import { useEffect, useState, type FormEvent } from 'react'
import { WorkspaceIcon, type IconName } from '../components/Icon'
import { api, errorText, type Account, type RecordItem } from '../services/api'

type Records = Record<string, RecordItem[]>
type DashboardData = { consent?: boolean; report_count?: number; records?: Records
  reports?: { id: string; label: string }[]
  patients?: { id: string; name: string; demo: number; records: Records }[] }
const groups: { key: string; title: string; icon: IconName; empty: string }[] = [
  { key: 'medication', title: 'Medications', icon: 'pill', empty: 'No medication records yet.' },
  { key: 'appointment', title: 'Appointments', icon: 'calendar', empty: 'No appointments listed.' },
  { key: 'followup', title: 'Follow-ups', icon: 'clock', empty: 'No follow-ups listed.' },
  { key: 'history', title: 'Medical history', icon: 'activity', empty: 'No history entries yet.' },
]

function RecordCards({ data }: { data?: Records }) {
  return <div className="dashboard-grid">{groups.map(group => <section className="card" key={group.key}>
    <div className="square-icon"><WorkspaceIcon name={group.icon} /></div>
    <h2>{group.title}</h2>
    {data?.[group.key]?.length
      ? <ul className="plain-list">{data[group.key].map(item => <li key={item.title}><strong>{item.title}</strong><p>{item.note}</p></li>)}</ul>
      : <p className="muted">{group.empty}</p>}
  </section>)}</div>
}

export function Dashboard({ account, refresh }: { account: Account; refresh: () => Promise<void> }) {
  const [data, setData] = useState<DashboardData>()
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  async function load() { setData(await api<DashboardData>('/dashboard')) }
  useEffect(() => { void load().catch(failure => setError(errorText(failure))) }, [])
  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true); setError(''); setNote('')
    try {
      await api('/profile', { method: 'PATCH', body: JSON.stringify(values) })
      await refresh()
      setNote('Profile saved.')
    } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  async function toggleConsent() {
    if (data?.consent && !window.confirm('Revoke record consent, end sharing and cancel upcoming shared appointments?')) return
    setBusy(true); setError('')
    try {
      await api('/consent/records', { method: 'PUT', body: JSON.stringify({ granted: !data?.consent }) })
      await load()
    } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  return <section>
    <header className="page-heading"><div><p className="eyebrow">{account.role === 'doctor' ? 'Doctor dashboard' : 'Patient dashboard'}</p>
      <h1>{account.name}</h1><p>{account.demo ? 'Fictional demonstration account' : 'Your local account'}</p></div>
      <a className="button secondary" href="#assistant"><WorkspaceIcon name="sparkles" /> Open assistant</a></header>
    {error && <p className="error" role="alert">{error}</p>}
    {!data && !error && <p role="status">Loading records…</p>}
    {data && account.role === 'patient' && <>
      <div className="card consent"><div><h2>Local record consent</h2><p>{data.consent ? 'Record and report access is enabled for this account.' : 'Enable consent to view records or upload fictional reports.'}</p></div>
        <button className="button secondary" disabled={busy} onClick={() => void toggleConsent()}>{data.consent ? 'Revoke consent' : 'Enable consent'}</button>
      </div>
      {data.consent && <>
        <RecordCards data={data.records} />
        <section className="card consent"><div><h2>Reports</h2>
          {data.report_count ? <ul className="plain-list">
            {data.reports?.map(report => <li key={report.id}>{report.label}</li>)}
            {data.report_count > 3 && <li>{data.report_count - 3} more reports</li>}
          </ul> : <p>No saved reports yet.</p>}
        </div><a className="button" href="#reports">Open reports</a></section>
      </>}
    </>}
    {data && account.role === 'doctor' && <section>
      <h2>Patients</h2>
      {!data.patients?.length && <p className="card muted">No patients have shared records with this account.</p>}
      {data.patients?.map(patient => <div className="patient" key={patient.id}><h3>{patient.name}{Boolean(patient.demo) && ' · Fictional demo'}</h3><RecordCards data={patient.records} /></div>)}
    </section>}
    <section className="card profile">
      <h2>Profile</h2>
      <form className="form" onSubmit={saveProfile}>
        <label>Display name<input name="name" defaultValue={account.name} required maxLength={70} /></label>
        <label>Email<input readOnly value={account.email ?? ''} /></label>
        <button className="button secondary" disabled={busy}>Save profile</button>
      </form>
      {note && <p role="status">{note}</p>}
    </section>
  </section>
}
