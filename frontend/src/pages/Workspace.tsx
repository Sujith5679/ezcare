import { useState, type ReactNode } from 'react'
import { api, type Account, type RecordItem } from '../services/api'
import { ConnectedCare } from './ConnectedCare'
import {
  ActionStatus, ChartView, LoadError, confirmation, dateLabel, doctorPages, iso, jsonRequest, patientPages,
  useAction, useLoad, type Doctor, type HealthView, type Overview, type Professional,
} from './WorkspaceSupport'

export { doctorPages, patientPages } from './WorkspaceSupport'

function RecordEditor({ base, kind, rows, reload, canEdit }: {
  base: string; kind: 'history' | 'medication'; rows: (RecordItem & { id: string })[]; reload: () => void; canEdit: boolean
}) {
  const state = useAction(reload)
  const [edit, setEdit] = useState<(RecordItem & { id: string })>()
  return <section className="card stack">
    <h2>{kind === 'history' ? 'Medical history' : 'Existing medications'}</h2>
    <ActionStatus state={state} />
    {!rows.length && <p className="muted">No entries yet.</p>}
    <ul className="plain-list">{rows.map(item => <li key={item.id}>
      <div className="section-heading"><strong>{item.title}</strong>{canEdit && <div className="actions">
        <button type="button" className="button secondary compact" onClick={() => setEdit(item)}>Edit</button>
        <button type="button" className="button danger compact" disabled={state.busy} onClick={() => {
          if (window.confirm('Delete this record?')) void state.act(() => api(base + '/records/' + item.id, { method: 'DELETE' }), 'Record deleted.')
        }}>Delete</button></div>}</div>{item.note && <p>{item.note}</p>}
    </li>)}</ul>
    {canEdit && <form className="form" key={edit?.id || 'new'} onSubmit={event => {
      event.preventDefault()
      const form = event.currentTarget
      const data = Object.fromEntries(new FormData(form))
      void state.act(() => api(base + '/records/' + (edit?.id || kind), jsonRequest(edit ? 'PUT' : 'POST', data)))
        .then(saved => { if (saved) { form.reset(); setEdit(undefined) } })
    }}>
      <label>{kind === 'medication' ? 'Medication name' : 'History entry'}<input name="title" required maxLength={100} defaultValue={edit?.title || ''} /></label>
      <label>Notes<textarea name="note" maxLength={1500} defaultValue={edit?.note || ''} /></label>
      <div className="actions"><button className="button" disabled={state.busy}>{edit ? 'Update entry' : 'Add entry'}</button>
        {edit && <button type="button" className="button secondary" onClick={() => setEdit(undefined)}>Cancel</button>}</div>
    </form>}
  </section>
}

function HealthProfile({ view, base, reload }: { view: HealthView; base: string; reload: () => void }) {
  const doctors = useLoad<Doctor[]>(view.owned ? '/workspace/doctors' : undefined)
  const state = useAction(reload)
  const canEdit = view.owned || view.permission === 'manage'
  return <div className="workspace-grid">
    <section className="card stack"><h2>{view.profile.name}</h2>
      <a className="button secondary" href={`#reports?profile=${encodeURIComponent(view.profile.id)}`}>Open profile reports</a>
      <ActionStatus state={state} />
      {canEdit ? <form className="form" onSubmit={event => {
        event.preventDefault()
        const values = new FormData(event.currentTarget)
        void state.act(() => api(base, jsonRequest('PUT', {
          name: values.get('name'), relationship: view.profile.relationship, allergies: values.get('allergies'),
          year_of_birth: values.get('year') ? Number(values.get('year')) : null,
          preferred_doctor: view.owned && doctors.value ? values.get('doctor') || null : view.profile.preferred_doctor,
        })))
      }}>
        <label>Display name<input name="name" defaultValue={view.profile.name} maxLength={100} required /></label>
        <label>Year of birth<input name="year" type="number" min="1900" max="2100" defaultValue={view.profile.year_of_birth ?? ''} /></label>
        <label>Reported allergies<textarea name="allergies" maxLength={1200} defaultValue={view.profile.allergies} /></label>
        {view.owned && <label>Preferred EzCare doctor<select name="doctor" defaultValue={view.profile.preferred_doctor || ''}>
          <option value="">None selected</option>{doctors.value?.map(doctor => <option key={doctor.id} value={doctor.id}>{doctor.name} · {doctor.specialty}</option>)}
        </select></label>}
        <button className="button" disabled={state.busy}>Save health profile</button>
      </form> : <p><strong>Reported allergies</strong> {view.profile.allergies || 'No entries recorded.'}</p>}
      {view.owned && <details><summary>Family and caregiver permissions</summary>
        <ul className="plain-list">{view.grants.map(grant => <li key={grant.email}>{grant.email} · {grant.permission}
          {' '}<button className="button danger compact" disabled={state.busy} onClick={() => {
            if (window.confirm('Revoke this caregiver’s access to this profile?')) void state.act(() => api(base + '/caregiver',
              jsonRequest('PUT', { ...confirmation, email: grant.email, permission: grant.permission, granted: false })))
          }}>Revoke</button></li>)}</ul>
        <form className="form" onSubmit={event => {
          event.preventDefault()
          const data = Object.fromEntries(new FormData(event.currentTarget))
          if (window.confirm('Share this profile with the specified EzCare patient account?')) void state.act(() => api(base + '/caregiver',
            jsonRequest('PUT', { ...data, ...confirmation, granted: true })))
        }}>
          <label>Caregiver account email<input name="email" type="email" required /></label>
          <label>Permission<select name="permission"><option value="read">View this profile</option><option value="manage">View and update this profile</option></select></label>
          <button className="button secondary" disabled={state.busy}>Share this profile</button>
        </form>
      </details>}
    </section>
    <RecordEditor base={base} kind="history" rows={view.chart.history || []} reload={reload} canEdit={canEdit} />
  </div>
}

function Tracking({ view, base, reload, intake }: { view: HealthView; base: string; reload: () => void; intake: boolean }) {
  const state = useAction(reload)
  const [result, setResult] = useState<{ urgent: boolean; message: string }>()
  const [support, setSupport] = useState<{ urgent: boolean; message?: string; questions: string[]; origin: string }>()
  const assistance = useAction(() => {})
  const canEdit = view.owned || view.permission === 'manage'
  return <div className="workspace-grid">
    {canEdit && <section className="card stack">
      <h2>{intake ? 'Add a symptom intake' : 'Log a measurement'}</h2>
      <ActionStatus state={state} />
      {result && <p className={result.urgent ? 'error' : 'notice'} role={result.urgent ? 'alert' : 'status'}>{result.message}{result.urgent && ' '} {result.urgent && <a href="tel:112">Call 112</a>}</p>}
      <form className="form" onSubmit={event => {
        event.preventDefault()
        const form = event.currentTarget
        const data = new FormData(form)
        if (intake) {
          void state.act(async () => setResult(await api(base + '/intake', jsonRequest('POST', {
            description: data.get('description'), duration: data.get('duration'), severity: Number(data.get('severity')), red_flag: data.has('urgent'),
          }))), 'Symptom intake saved.')
        } else {
          void state.act(() => api(base + '/tracking', jsonRequest('POST', {
            kind: data.get('kind'), value: data.get('value'), unit: data.get('unit'), observed: iso(data, 'observed'), note: data.get('note'),
          })), 'Measurement saved.')
        }
      }}>
        {intake ? <>
          <label>Symptoms and when they started<textarea name="description" required maxLength={1200} /></label>
          <label>Duration<input name="duration" required maxLength={100} /></label>
          <label>Severity (0 to 10)<input name="severity" type="number" min="0" max="10" required /></label>
          <label className="check"><input name="urgent" type="checkbox" /> Emergency signs are present, such as difficulty breathing or severe bleeding</label>
        </> : <>
          <label>Measurement<select name="kind"><option value="weight">Weight</option><option value="systolic_pressure">Systolic blood pressure</option>
            <option value="diastolic_pressure">Diastolic blood pressure</option><option value="pulse">Pulse</option><option value="temperature">Temperature</option>
            <option value="glucose">Glucose</option><option value="other">Other measurement</option></select></label>
          <label>Value<input name="value" inputMode="decimal" required pattern="[0-9]+(\.[0-9]+)?" /></label>
          <label>Unit as measured<input name="unit" required maxLength={100} /></label>
          <label>Date and time<input name="observed" type="datetime-local" required /></label>
          <label>Notes<textarea name="note" maxLength={400} /></label>
        </>}
        <button className="button" disabled={state.busy}>Save {intake ? 'intake' : 'measurement'}</button>
      </form>
    </section>}
    <section className="card"><ChartView chart={intake ? { intake: view.chart.intake } : { tracking: view.chart.tracking }} />
      {intake && view.chart.intake?.length ? <div className="stack">
        <button className="button secondary" disabled={assistance.busy} onClick={() => {
          const latest = view.chart.intake?.[0]
          if (latest) void assistance.act(async () => setSupport(await api(base + '/intake/' + latest.id + '/support', { method: 'POST' })),
            'Intake preparation ready.')
        }}>Prepare the latest intake for review</button>
        <ActionStatus state={assistance} />
        {support?.urgent && <p className="error" role="alert">{support.message} <a href="tel:112">Call 112</a></p>}
        {support && !support.urgent && <section><h3>Questions to prepare for your visit</h3>
          <ul>{support.questions.map(question => <li key={question}>{question}</li>)}</ul>
          <small>{support.origin === 'local_ai_selection' ? 'Selected by the local AI from a fixed question list' : 'Standard preparation questions'}</small>
        </section>}
      </div> : null}
    </section>
  </div>
}

function Notifications() {
  const found = useLoad<{ id: string; body: string; created: number; read: number; page: string }[]>('/workspace/notifications')
  const state = useAction(found.refresh)
  return <section className="card stack"><LoadError message={found.error} /><ActionStatus state={state} />
    {found.value?.length === 0 && <p>No notifications yet.</p>}
    {found.value?.map(item => <article className="section-heading" key={item.id}><div><a href={`#${item.page}`}>{item.body}</a><small>{dateLabel(item.created)}</small></div>
      {!item.read && <button className="button secondary compact" disabled={state.busy} onClick={() => void state.act(
        () => api('/workspace/notifications/' + item.id, { method: 'PUT' }), 'Marked as read.')}>Mark as read</button>}</article>)}</section>
}

function ProfessionalForm({ profile, reload }: { profile: Professional; reload: () => void }) {
  const state = useAction(reload)
  const fields: [keyof Professional, string][] = [
    ['qualification', 'Qualifications'], ['specialty', 'Specialty'], ['registration', 'Medical registration number'],
    ['authority', 'Issuing authority'], ['affiliation', 'Hospital or clinic affiliation'], ['preferences', 'Consultation preferences'],
  ]
  return <section className="card stack"><h2>{profile.name}</h2>
    <p role="status">Credential review · {profile.status === 'demo' ? 'Fictional demo account' :
      profile.status === 'verified' ? 'Approved by the local reviewer' : profile.status === 'rejected' ? 'Changes requested' : 'Pending manual review'}
      {' '}· Version {profile.revision}</p>
    {profile.review_note && <p>{profile.review_note}</p>}
    <ActionStatus state={state} />
    <form className="form" onSubmit={event => {
      event.preventDefault()
      const data = Object.fromEntries(new FormData(event.currentTarget))
      void state.act(() => api('/workspace/professional', jsonRequest('PUT', data)), 'Professional profile saved.')
    }}>{fields.map(([name, label]) => <label key={name}>{label}<input name={name} required={name !== 'preferences'}
      maxLength={name === 'preferences' ? 300 : 100} defaultValue={String(profile[name] || '')} /></label>)}
      <button className="button" disabled={state.busy}>Save professional profile</button></form>
  </section>
}

export function WorkspaceNavigation({ account, route }: { account: Account; route: string }) {
  const items = account.role === 'doctor' ? doctorPages : patientPages
  return <nav className="workspace-nav" aria-label={account.role === 'doctor' ? 'Doctor workspace' : 'Patient workspace'}>
    {items.map(([path, label]) => <a key={path} href={`#${path}`} aria-current={route === path ? 'page' : undefined}>{label}</a>)}
  </nav>
}

export function Workspace({ route, account }: { route: string; account: Account }) {
  const source = useLoad<Overview>('/workspace')
  const [selected, setSelected] = useState('')
  const showProfile = ['health-profile', 'medications', 'tracking', 'symptoms'].includes(route)
  const active = selected || source.value?.profiles?.[0]?.id
  const base = active ? '/workspace/profiles/' + active : ''
  const details = useLoad<HealthView>(showProfile && base ? base : undefined)
  const state = useAction(source.refresh)
  const label = [...patientPages, ...doctorPages].find(([key]) => key === route)?.[1] || 'Workspace'
  let page: ReactNode = null
  if (route === 'notifications') page = <Notifications />
  else if (route === 'professional' && source.value?.professional) {
    page = <ProfessionalForm key={source.value.professional.revision} profile={source.value.professional} reload={source.refresh} />
  } else if (route === 'settings' && source.value) {
    page = <section className="card stack"><h2>Record consent</h2>
      <p>{source.value.consent ? 'Local record access is enabled.' : 'Local record access is paused.'}</p>
      <ActionStatus state={state} />
      <button className="button" disabled={state.busy} onClick={() => {
        if (!source.value?.consent || window.confirm('Revoke record consent, end all sharing and cancel upcoming shared appointments?')) {
          void state.act(() => api('/consent/records', jsonRequest('PUT', { granted: !source.value?.consent })))
        }
      }}>{source.value.consent ? 'Revoke record consent' : 'Enable record consent'}</button>
      <p><a href="#dashboard">Edit account display name</a></p></section>
  } else if (showProfile) {
    page = <div className="stack">
      <LoadError message={details.error} />
      <label>Active profile<select value={active || ''} onChange={event => setSelected(event.target.value)}>
        {source.value?.profiles?.map(profile => <option value={profile.id} key={profile.id}>{profile.name} · {profile.relationship}{profile.owned ? '' : ' · shared'}</option>)}
      </select></label>
      {details.value && (route === 'health-profile'
        ? <HealthProfile key={active} view={details.value} base={base} reload={details.refresh} />
        : route === 'medications'
          ? <RecordEditor key={active} base={base} kind="medication" canEdit={details.value.owned || details.value.permission === 'manage'}
              rows={details.value.chart.medication || []} reload={details.refresh} />
          : <Tracking key={active} view={details.value} base={base} reload={details.refresh} intake={route === 'symptoms'} />)}
      {route === 'health-profile' && source.value?.consent && <details className="card"><summary>Add a family profile</summary>
        <ActionStatus state={state} />
        <form className="form" onSubmit={event => {
          event.preventDefault()
          const form = event.currentTarget
          void state.act(() => api('/workspace/profiles', jsonRequest('POST', Object.fromEntries(new FormData(form)))), 'Family profile added.')
        }}><label>Profile name<input name="name" required maxLength={100} /></label>
          <label>Relationship<select name="relationship"><option value="child">Child</option><option value="parent">Parent</option>
            <option value="partner">Partner</option><option value="other">Other family member</option></select></label>
          <button className="button" disabled={state.busy}>Create family profile</button></form>
      </details>}
    </div>
  } else if (source.value) {
    page = <ConnectedCare route={route} account={account} overview={source.value} refresh={source.refresh} />
  }
  return <section>
    <header className="page-heading"><div><p className="eyebrow">{account.role === 'doctor' ? 'Doctor workspace' : 'Patient workspace'}</p>
      <h1>{label}</h1></div></header>
    <WorkspaceNavigation account={account} route={route} />
    <LoadError message={source.error} />
    {!source.error && !source.value ? <p role="status">Loading workspace…</p> : page}
  </section>
}
