import { useState } from 'react'
import { api, errorText } from '../services/api'
import { ActionStatus, dateLabel, jsonRequest, LoadError, useAction, useLoad } from './WorkspaceSupport'

type AdminAccount = { id: string; name: string; email: string; role: string; active: boolean; demo: boolean }
type Candidate = { doctor: string; name: string; status: string; revision: number; specialty: string; active: boolean }
type Overview = {
  metrics: Record<string, number>; care_states: Record<string, number>; accounts: AdminAccount[]; candidates: Candidate[]
  activity: { event: string; target: string | null; name: string | null; created: number }[]
  visits: { id: string; status: string; starts: number; mode: string }[]
}
type Credentials = {
  profile: Candidate & { qualification: string; registration: string; authority: string; affiliation: string; review_note: string }
  documents: { id: string; revision: number; label: string }[]
  reviews: { decision: string; reference: string; revision: number; reviewed: number }[]
  versions: { revision: number; snapshot: Record<string, string> }[]
}
type System = { provider: string; model: string; configuration: string; retrieval: string; knowledge: string;
  tesseract: boolean; paddle: boolean; verified_files: number }

function CredentialReview({ doctor, onChanged }: { doctor: string; onChanged: () => void }) {
  const view = useLoad<Credentials>(`/admin/doctors/${doctor}`)
  const action = useAction(() => { view.refresh(); onChanged() })
  const profile = view.value?.profile
  return <section className="card stack">
    <LoadError message={view.error} /><ActionStatus state={action} />
    {!profile && !view.error && <p role="status">Loading credential submission…</p>}
    {profile && <>
      <h2>{profile.name}</h2>
      <p>{profile.qualification} · {profile.specialty}</p>
      <p>{profile.registration} · {profile.authority} · {profile.affiliation}</p>
      <p>Revision {profile.revision} · {profile.status === 'verified' ? 'Locally reviewed' : profile.status}</p>
      <p><a target="_blank" rel="noreferrer" href="https://nmr.nmc.org.in/search-doctor">Open the National Medical Register for manual reference</a></p>
      <ul className="plain-list">{view.value?.documents.map(doc => <li key={doc.id}>
        <a href={`/api/admin/documents/${doc.id}`}>{doc.label} · revision {doc.revision}</a></li>)}</ul>
      {profile.status === 'pending' && <form className="form" onSubmit={event => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        if (window.confirm('Record this decision against the displayed credential revision?')) void action.act(
          () => api(`/admin/doctors/${doctor}/review`, jsonRequest('PUT', {
            confirmed: true, revision: profile.revision, decision: data.get('decision'), note: data.get('note'),
          })), 'Credential decision recorded.')
      }}>
        <label>Decision<select name="decision"><option value="clarification">Request clarification</option>
          <option value="verified">Approve local profile</option><option value="rejected">Reject</option></select></label>
        <label>Review notes<textarea name="note" required maxLength={500} /></label>
        <button className="button" disabled={action.busy}>Record decision</button>
      </form>}
      {Boolean(view.value?.reviews.length || view.value?.versions.length) && <details><summary>Revision history</summary>
        <ul className="plain-list">{view.value?.reviews.map(row => <li key={row.revision}>
          <strong>Revision {row.revision} · {row.decision === 'verified' ? 'Locally reviewed' : row.decision}</strong><p>{row.reference}</p>
          <small>{dateLabel(row.reviewed)}</small></li>)}</ul>
        {view.value?.versions.map(row => <details key={row.revision}><summary>Submission {row.revision}</summary>
          {Object.entries(row.snapshot).map(([key,value]) => <p key={key}>{key}: {value}</p>)}</details>)}
      </details>}
    </>}
  </section>
}

export function Admin({ route }: { route: string }) {
  const [query,setQuery] = useState('')
  const [filter,setFilter] = useState('pending')
  const [selected,setSelected] = useState('')
  const [code,setCode] = useState('')
  const [system,setSystem] = useState<System>()
  const [failure,setFailure] = useState('')
  const [checking,setChecking] = useState(false)
  const view = useLoad<Overview>(route === 'admin-system' ? undefined : `/admin?q=${encodeURIComponent(query)}&state=${filter}`)
  const systemView = useLoad<System>(route === 'admin-system' ? '/admin/system' : undefined)
  const action = useAction(view.refresh)
  const titles: Record<string,string> = {
    'admin-users':'Account management', 'admin-credentials':'Professional verification',
    'admin-activity':'Activity and oversight','admin-system':'System status',
  }
  async function checkAssets() {
    setChecking(true); setFailure('')
    try { setSystem(await api<System>('/admin/system?verify=true')) }
    catch (error) { setFailure(errorText(error)) }
    finally { setChecking(false) }
  }
  const status = system || systemView.value
  return <section className="stack">
    <header className="page-heading"><h1>{titles[route] || 'Administration'}</h1></header>
    <LoadError message={view.error || systemView.error || failure} /><ActionStatus state={action} />
    {!view.value && route !== 'admin-system' && !view.error && <p role="status">Loading administration…</p>}
    {route === 'admin-system' && <section className="card stack"><h2>Local services and reference assets</h2>
      {!status && !systemView.error && <p role="status">Loading system status…</p>}
      {status && <dl className="metrics-list">
        <div><dt>Inference provider</dt><dd>{status.provider} · {status.model}</dd></div>
        <div><dt>Provider configuration</dt><dd>{status.configuration}</dd></div>
        <div><dt>Retrieval index</dt><dd>{status.retrieval}</dd></div>
        <div><dt>Tesseract / PaddleOCR</dt><dd>{status.tesseract ? 'Available' : 'Unavailable'} / {status.paddle ? 'Available' : 'Unavailable'}</dd></div>
        <div><dt>Knowledge bundle</dt><dd>{status.knowledge.replaceAll('_',' ')}{status.verified_files ? ` · ${status.verified_files} files` : ''}</dd></div>
      </dl>}
      <button className="button" disabled={checking} onClick={() => void checkAssets()}>{checking ? 'Checking files…' : 'Verify asset integrity'}</button>
    </section>}
    {view.value && route === 'admin-users' && <section className="card stack"><h2>Local accounts</h2>
      <label>Search by name or email<input value={query} maxLength={80} onChange={event => setQuery(event.target.value)} /></label>
      {!view.value.accounts.length && <p>No matching accounts.</p>}
      {code && <section className="notice" role="status"><p>One-time recovery code. Give it to the account owner at the workstation. It expires in 24 hours.</p>
        <p><code>{code}</code></p><button className="button secondary" onClick={() => setCode('')}>Hide code</button></section>}
      {view.value.accounts.map(user => <article className="care-row section-heading" key={user.id}>
        <div><strong>{user.name}</strong><p>{user.email}</p><small>{user.role} · {user.active ? 'Active' : 'Suspended'}</small></div>
        {user.role !== 'admin' && <div className="actions">
          <button className="button secondary" disabled={action.busy} onClick={() => {
            if (window.confirm(user.active ? 'Suspend this account and revoke its sessions?' : 'Activate this account?'))
              void action.act(() => api(`/admin/accounts/${user.id}/state`, jsonRequest('PUT',{confirmed:true,active:!user.active})), 'Account status updated.')
          }}>{user.active ? 'Suspend' : 'Activate'}</button>
          {user.active && !user.demo && <button className="button secondary" disabled={action.busy} onClick={() => {
            if (window.confirm('Issue a one-time recovery code for this account?')) void action.act(async () => {
              const response = await api<{code:string}>(`/admin/accounts/${user.id}/recovery`, jsonRequest('POST',{confirmed:true}))
              setCode(response.code)
            })
          }}>Issue recovery code</button>}
        </div>}
      </article>)}
    </section>}
    {view.value && route === 'admin-credentials' && <div className="workspace-grid">
      <section className="card stack"><h2>Submissions</h2>
        <label>Review status<select value={filter} onChange={event => setFilter(event.target.value)}>
          <option value="pending">Pending</option><option value="clarification">Needs clarification</option>
          <option value="verified">Locally reviewed</option><option value="rejected">Rejected</option><option value="all">All</option></select></label>
        {!view.value.candidates.length && <p>No matching submissions.</p>}
        {view.value.candidates.map(row => <button key={row.doctor} className="list-button"
          onClick={() => setSelected(row.doctor)}>{row.name} · {row.specialty} · revision {row.revision}</button>)}</section>
      {selected && <CredentialReview key={selected} doctor={selected} onChanged={view.refresh} />}
    </div>}
    {view.value && route === 'admin-activity' && <div className="workspace-grid">
      <section className="card stack"><h2>Consultation and appointment status</h2>
        {Object.entries(view.value.care_states).map(([key,count]) => <p key={key}>{key}: {count}</p>)}
        {!view.value.visits.length && <p>No appointments.</p>}
        {view.value.visits.map(row => <p className="care-row" key={row.id}>{dateLabel(row.starts)} · {row.mode.replaceAll('_',' ')} · {row.status}</p>)}</section>
      <section className="card stack"><h2>Application activity</h2>
        {!view.value.activity.length && <p>No activity recorded.</p>}
        {view.value.activity.map((event,index) => <p className="care-row" key={index}>{event.event.replaceAll('_',' ')} · {event.name || 'Former account'}<small>{dateLabel(event.created)}</small></p>)}</section>
    </div>}
    {view.value && (route === 'dashboard' || route === 'home') && <div className="overview-shortcuts">
      <a className="card dashboard-link" href="#admin-users"><strong>Accounts</strong><span>{view.value.metrics.users}</span></a>
      <a className="card dashboard-link" href="#admin-credentials"><strong>Credential submissions</strong><span>{view.value.candidates.length} pending</span></a>
      <a className="card dashboard-link" href="#admin-activity"><strong>Consultations</strong><span>{view.value.metrics.care_requests}</span></a>
    </div>}
  </section>
}
