import { useState, type ReactNode } from 'react'
import { PatientTimeline, Trends } from './Longitudinal'
import { useLanguage } from '../services/Language'
import { api, type Account, type RecordItem } from '../services/api'
import { ConnectedCare } from './ConnectedCare'
import { AccountSettings } from './AccountSettings'
import { MeasurementFields, measurementData } from './GuestTracking'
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

function HealthProfile({ view, base, reload, family }: { view: HealthView; base: string; reload: () => void; family: boolean }) {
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
          surgical_history: values.get('surgery'), family_history: values.get('family_history'),
          emergency_contact: view.owned ? values.get('emergency_contact') : undefined,
        })))
      }}>
        <label>Display name<input name="name" defaultValue={view.profile.name} maxLength={100} required /></label>
        <label>Year of birth<input name="year" type="number" min="1900" max="2100" defaultValue={view.profile.year_of_birth ?? ''} /></label>
        <label>Reported allergies<textarea name="allergies" maxLength={1200} defaultValue={view.profile.allergies} /></label>
        <label>Surgical history<textarea name="surgery" maxLength={1500} defaultValue={view.profile.surgical_history} /></label>
        <label>Family medical history<textarea name="family_history" maxLength={1500} defaultValue={view.profile.family_history} /></label>
        {view.owned && <label>Emergency contact, optional<textarea name="emergency_contact" maxLength={200}
          defaultValue={view.profile.emergency_contact} /><small>Stored on this profile. EzCare does not contact them automatically.</small></label>}
        {view.owned && <label>Preferred EzCare doctor<select name="doctor" defaultValue={view.profile.preferred_doctor || ''}>
          <option value="">None selected</option>{doctors.value?.map(doctor => <option key={doctor.id} value={doctor.id}>{doctor.name} · {doctor.specialty}</option>)}
        </select></label>}
        <button className="button" disabled={state.busy}>Save health profile</button>
      </form> : <p><strong>Reported allergies</strong> {view.profile.allergies || 'No entries recorded.'}</p>}
      {view.owned && family && <details open><summary>Caregiver permissions</summary>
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
  const {t} = useLanguage()
  const state = useAction(reload)
  const [result, setResult] = useState<{ urgent: boolean; message: string }>()
  const [support, setSupport] = useState<{ urgent: boolean; message?: string; questions: string[]; origin: string;
    prompts?:{id:string;label:string}[]; summary?:{description:string;duration:string;severity:number;answers:Record<string,string>} }>()
  const [intakeId,setIntakeId] = useState('')
  const [editing,setEditing] = useState('')
  const selected = view.chart.tracking?.find(item=>item.id===editing)
  const consultations = useLoad<{id:string;profile:string;state:string;doctor_name:string;scopes:string[]}[]>(intake ? '/care' : undefined)
  const eligible = consultations.value?.filter(item=>item.profile===view.profile.id && item.state==='accepted' && item.scopes.includes('intake'))
  const assistance = useAction(() => {})
  const canEdit = view.owned || view.permission === 'manage'
  return <div className="workspace-grid">
    {canEdit && <section className="card stack">
      <h2>{intake ? 'Add a symptom intake' : t(editing ? 'Correct a measurement' : 'Log a measurement')}</h2>
      <ActionStatus state={state} />
      {result && <p className={result.urgent ? 'error' : 'notice'} role={result.urgent ? 'alert' : 'status'}>{result.message}{result.urgent && ' '} {result.urgent && <a href="tel:112">Call 112</a>}</p>}
      <form className="form" key={editing} onSubmit={event => {
        event.preventDefault()
        const form = event.currentTarget
        const data = new FormData(form)
        if (intake) {
          void state.act(async () => {
            const entry = await api<{id:string;urgent:boolean;message:string}>(base + '/intake', jsonRequest('POST', {
              description: data.get('description'), duration: data.get('duration'), severity: Number(data.get('severity')), red_flag: data.has('urgent'),
            }))
            setResult(entry); setIntakeId(entry.id); setSupport(undefined)
          }, 'Symptom intake saved.')
        } else {
          void state.act(() => api(base + '/tracking' + (editing ? '/'+editing : ''),
            jsonRequest(editing ? 'PUT' : 'POST', measurementData(data))), 'Measurement saved.').then(ok=>{if(ok)setEditing('')})
        }
      }}>
        {intake ? <>
          <label>Symptoms and when they started<textarea name="description" required maxLength={1200} /></label>
          <label>Duration<input name="duration" required maxLength={100} /></label>
          <label>Severity (0 to 10)<input name="severity" type="number" min="0" max="10" required /></label>
          <label className="check"><input name="urgent" type="checkbox" /> Emergency signs are present, such as difficulty breathing or severe bleeding</label>
        </> : <MeasurementFields initial={selected} />}
        <button className="button" disabled={state.busy}>{intake ? 'Save intake' : t('Save measurement')}</button>
        {editing && <button type="button" className="button secondary" onClick={()=>setEditing('')}>Cancel edit</button>}
      </form>
    </section>}
    <section className="card stack"><ChartView chart={intake ? { intake: view.chart.intake } : { tracking: view.chart.tracking }} />
      {!intake && <><Trends entries={view.chart.tracking || []} />
        {canEdit && Boolean(view.chart.tracking?.length) && <details><summary>Correct or remove a measurement</summary>
          {view.chart.tracking?.map(entry=><article key={entry.id} className="care-row"><p>{entry.kind}: {entry.value} {entry.unit}</p>
            <button className="button secondary compact" onClick={()=>setEditing(entry.id)}>Edit measurement</button>{' '}
            <button className="button danger compact" onClick={()=>{
              if(window.confirm('Delete this measurement?'))void state.act(()=>api(base+'/tracking/'+entry.id,{method:'DELETE'}),'Measurement deleted.')
            }}>Delete measurement</button></article>)}</details>}</>}
      {intake && view.chart.intake?.length ? <div className="stack">
        <button className="button secondary" disabled={assistance.busy} onClick={() => {
          const latest = view.chart.intake?.[0]
          if (latest) void assistance.act(async () => {
            const selectedId = intakeId || latest.id
            setIntakeId(selectedId)
            setSupport(await api(base + '/intake/' + selectedId + '/support', { method:'POST' }))
          },
            'Intake preparation ready.')
        }}>Prepare the latest intake for review</button>
        <ActionStatus state={assistance} />
        {support?.urgent && <p className="error" role="alert">{support.message} <a href="tel:112">Call 112</a></p>}
        {support && !support.urgent && <section><h3>Questions to prepare for your visit</h3>
          {support.summary && <p>{support.summary.description} · {support.summary.duration} · {support.summary.severity}/10</p>}
          {support.prompts?.map(prompt=><form className="form care-row" key={prompt.id} onSubmit={event=>{
            event.preventDefault()
            const answer=new FormData(event.currentTarget)
            void assistance.act(async()=>{
              const response=await api<{urgent:boolean;message:string}>(base+'/intake/'+intakeId+'/answers/'+prompt.id,
                jsonRequest('PUT',{answer:answer.get('answer'),red_flag:answer.has('urgent')}))
              setResult(response)
              if(response.urgent) setSupport({urgent:true,message:response.message,origin:'emergency_rule',questions:[]})
              else setSupport(await api(base+'/intake/'+intakeId+'/support',{method:'POST'}))
            },'Answer recorded.')
          }}><label>{prompt.label}<textarea name="answer" required maxLength={600} /></label>
            <label className="check"><input type="checkbox" name="urgent" /> Emergency signs are present</label>
            <button className="button secondary" disabled={assistance.busy || !canEdit}>Save intake answer</button></form>)}
          {!!eligible?.length && view.owned && <form className="form" onSubmit={event=>{
            event.preventDefault();const care=new FormData(event.currentTarget).get('care')
            if(window.confirm('Share this intake with the selected consultation?')) void assistance.act(
              ()=>api(base+'/intake/'+intakeId+'/handoff',jsonRequest('POST',{...confirmation,care})),'Intake sent for review.')
          }}><label>Consultation for intake review<select name="care">{eligible.map(row=><option key={row.id} value={row.id}>{row.doctor_name}</option>)}</select></label>
            <button className="button" disabled={assistance.busy}>Send intake for review</button></form>}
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
  const submission = useLoad<{documents:{id:string;label:string;revision:number}[];reviews:{revision:number;decision:string;reference:string}[]}>('/workspace/professional/submission')
  const state = useAction(() => { reload(); submission.refresh() })
  const fields: [keyof Professional, string][] = [
    ['qualification', 'Qualifications'], ['specialty', 'Specialty'], ['registration', 'Medical registration number'],
    ['authority', 'Issuing authority'], ['affiliation', 'Hospital or clinic affiliation'], ['preferences', 'Consultation preferences'],
    ['location','City or locality'],['languages','Languages, separated by commas'],
  ]
  return <section className="card stack"><h2>{profile.name}</h2>
    <p role="status">{profile.status === 'demo' ? 'Sample practitioner · credentials are unverified' :
      profile.status === 'verified' ? 'Professional profile reviewed locally' : ['clarification','rejected'].includes(profile.status) ? 'Changes requested' : 'Credentials pending review'}</p>
    {profile.status !== 'demo' && <small>Profile version {profile.revision}</small>}
    {profile.review_note && <p>{profile.review_note}</p>}
    <ActionStatus state={state} />
    <form className="form" onSubmit={event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      void state.act(() => api('/workspace/professional', jsonRequest('PUT', {...Object.fromEntries(data),
        experience:data.get('experience') ? Number(data.get('experience')) : null,
        fee:data.get('fee') ? Number(data.get('fee')) : null,listed:data.has('listed')})), 'Professional profile saved.')
    }}>{fields.map(([name, label]) => <label key={name}>{label}<input name={name} required={!['preferences','location','languages'].includes(name)}
      maxLength={name === 'preferences' ? 300 : 100} defaultValue={String(profile[name] || '')} /></label>)}
      <label>Professional biography<textarea name="bio" maxLength={1000} defaultValue={profile.bio} /></label>
      <label>Years of experience<input name="experience" type="number" min="0" max="80" defaultValue={profile.experience ?? ''} /></label>
      <label>Consultation fee in INR<input name="fee" type="number" min="0" max="100000" defaultValue={profile.fee ?? ''} /></label>
      <label className="check"><input name="listed" type="checkbox" defaultChecked={Boolean(profile.listed)} /> List my approved profile in the EzCare doctor directory</label>
      <button className="button" disabled={state.busy}>Save professional profile</button></form>
    {profile.status === 'pending' && profile.registration && <form className="form" onSubmit={event=>{
      event.preventDefault();const form=event.currentTarget
      void state.act(()=>api('/workspace/professional/'+profile.revision+'/documents', {method:'POST',body:new FormData(form)}),
        'Credential file attached.').then(ok=>{if(ok)form.reset()})
    }}><label>Credential evidence for this revision<input name="file" type="file" accept=".pdf,.png,.jpg,.jpeg" required /></label>
      <button className="button secondary" disabled={state.busy}>Attach evidence</button></form>}
    <LoadError message={submission.error} />
    {submission.value?.documents.map(doc=><a key={doc.id} href={'/api/workspace/professional/documents/'+doc.id}>{doc.label} · revision {doc.revision}</a>)}
    {!!submission.value?.reviews.length && <details><summary>Credential review history</summary>
      {submission.value.reviews.map(item=><p key={item.revision}>Revision {item.revision} · {item.decision==='verified' ? 'Locally reviewed' : item.decision}: {item.reference}</p>)}</details>}
  </section>
}

export function Workspace({ route, account, refreshAccount, selection, targetDoctor, targetProfile }: {
  route: string; account: Account; refreshAccount: () => Promise<void>; selection?: string; targetDoctor?:string; targetProfile?:string
}) {
  const {t} = useLanguage()
  const source = useLoad<Overview>('/workspace')
  const [selected, setSelected] = useState('')
  const family = route === 'family'
  const showProfile = ['family', 'health-profile', 'medications', 'tracking', 'symptoms','timeline'].includes(route)
  const profiles = (source.value?.profiles || []).filter(profile => !family || profile.relationship !== 'self')
  const active = selected || profiles[0]?.id
  const base = active ? '/workspace/profiles/' + active : ''
  const details = useLoad<HealthView>(showProfile && base ? base : undefined)
  const state = useAction(source.refresh)
  const label = (account.role === 'doctor' ? doctorPages : patientPages).find(([key]) => key === route)?.[1] || 'Workspace'
  let page: ReactNode = null
  if (route === 'notifications') page = <Notifications />
  else if (route === 'professional' && source.value?.professional) {
    page = <ProfessionalForm key={source.value.professional.revision} profile={source.value.professional} reload={source.refresh} />
  } else if (route === 'settings' && source.value) {
    page = <div className="stack"><AccountSettings account={account} refresh={refreshAccount} />
      {account.role === 'patient' && <section className="card stack"><h2>Record consent</h2>
      <p>{source.value.consent ? 'Local record access is enabled.' : 'Local record access is paused.'}</p>
      <ActionStatus state={state} />
      <button className="button" disabled={state.busy} onClick={() => {
        if (!source.value?.consent || window.confirm('Revoke record consent, end all sharing and cancel upcoming shared appointments?')) {
          void state.act(() => api('/consent/records', jsonRequest('PUT', { granted: !source.value?.consent })))
        }
      }}>{source.value.consent ? 'Revoke record consent' : 'Enable record consent'}</button>
      </section>}</div>
  } else if (showProfile) {
    page = <div className="stack">
      <LoadError message={details.error} />
      {profiles.length ? <label className="profile-picker">Profile<select value={active || ''} onChange={event => setSelected(event.target.value)}>
        {profiles.map(profile => <option value={profile.id} key={profile.id}>{profile.name} · {profile.relationship}{profile.owned ? '' : ' · shared'}</option>)}
      </select></label> : family ? <p className="card muted">No family profiles. Add a family member to manage their information separately.</p> : null}
      {showProfile && !source.value?.consent && !details.value && <p><a href="#settings">Open record consent settings</a></p>}
      {details.value && (route === 'timeline' ? <PatientTimeline key={active} base={base} owned={details.value.owned} /> : route === 'health-profile' || family
        ? <HealthProfile key={active} view={details.value} base={base} reload={details.refresh} family={family} />
        : route === 'medications'
          ? <RecordEditor key={active} base={base} kind="medication" canEdit={details.value.owned || details.value.permission === 'manage'}
              rows={details.value.chart.medication || []} reload={details.refresh} />
          : <Tracking key={active} view={details.value} base={base} reload={details.refresh} intake={route === 'symptoms'} />)}
      {family && source.value?.consent && <details className="card"><summary>Add a family profile</summary>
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
    page = <ConnectedCare route={route} account={account} overview={source.value} refresh={source.refresh} selection={selection}
      targetDoctor={targetDoctor} targetProfile={targetProfile} />
  }
  return <section>
    <header className="page-heading"><h1>{t(label)}</h1></header>
    <LoadError message={source.error} />
    {!source.error && !source.value ? <p role="status">Loading workspace…</p> : page}
  </section>
}
