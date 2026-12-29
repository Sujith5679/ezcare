import { useState } from 'react'
import { api, safeLink, type Account, type Report, type Citation } from '../services/api'
import { CareTasks, TimelineEntries, type TimelineEvent, type CareTask } from './Longitudinal'
import {
  ActionStatus, ChartView, LoadError, confirmation, dateLabel, iso, jsonRequest, useAction, useLoad,
  type Chart, type Doctor, type Overview, type Visit,
} from './WorkspaceSupport'

type Link = {
  id: string; profile: string; doctor: string; patient: string; doctor_name: string
  reason: string; state: string; scopes: string[]
}
type Slot = { id: string; starts: number; ends: number; mode: string; open?: number; booked?: number }
type Draft = {
  id: string; body: string; origin: string; kind: 'summary' | 'care_plan' | 'followup'
  revision: number; state: string; review_note: string; due: number | null; acknowledgement: number | null
  sources?:Citation[]
}
type Reminder = { id: string; title: string; due: number; completed: number; tracks_outcome?: boolean }
const scopes = ['history', 'medication', 'reports', 'tracking', 'intake']

function Shares({ selected = [] }: { selected?: string[] }) {
  return <fieldset><legend>Share only these record categories</legend>
    {scopes.map(scope => <label className="check" key={scope}><input type="checkbox" name="scopes" value={scope}
      defaultChecked={selected.includes(scope)} />{scope === 'intake' ? 'Symptom intake' : scope}</label>)}
  </fieldset>
}

function RequestForm({ overview, refresh, targetDoctor, targetProfile }: { overview: Overview; refresh: () => void; targetDoctor?:string; targetProfile?:string }) {
  const doctors = useLoad<Doctor[]>('/workspace/doctors')
  const state = useAction(refresh)
  return <section className="card stack"><h2>Request a consultation</h2>
    <LoadError message={doctors.error} /><ActionStatus state={state} />
    {doctors.value?.length === 0 && <p>There are no approved EzCare doctors available.</p>}
    {!overview.consent && <p><a href="#settings">Enable record consent</a> to send a consultation request.</p>}
    <form className="form" onSubmit={event => {
      event.preventDefault()
      const form = event.currentTarget
      const data = new FormData(form)
      if (!window.confirm('Send this request and allow the selected record categories to be shared if accepted?')) return
      void state.act(() => api('/care', jsonRequest('POST', {
        doctor: data.get('doctor'), profile: data.get('profile'), reason: data.get('reason'),
        scopes: data.getAll('scopes'), ...confirmation,
      })), 'Consultation request sent.').then(ok => { if (ok) form.reset() })
    }}>
      <label>Patient profile<select name="profile" required defaultValue={targetProfile}>{overview.profiles?.filter(item => item.owned).map(item =>
        <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <a href="#discovery?view=registered">Compare registered doctors and availability</a>
      <label>EzCare doctor<select key={doctors.value ? targetDoctor || 'loaded' : 'loading'} name="doctor" defaultValue={targetDoctor} required>{doctors.value?.map(item =>
        <option key={item.id} value={item.id}>{item.name} · {item.specialty}{item.status === 'demo' ? ' · Fictional, credentials unverified' : ''}</option>)}</select></label>
      <label>Reason shared with doctor<textarea name="reason" required maxLength={500} /></label>
      <Shares />
      <button className="button" disabled={state.busy || !doctors.value?.length || !overview.consent}>Send consultation request</button>
    </form></section>
}

function CaseList({ links, doctor, refresh }: { links: Link[]; doctor: boolean; refresh: () => void }) {
  const state = useAction(refresh)
  const doctors=useLoad<Doctor[]>(doctor ? undefined : '/workspace/doctors')
  return <section className="card stack"><h2>{doctor ? 'Consultation requests' : 'Your consultations'}</h2>
    <ActionStatus state={state} />
    {!links.length && <p>No consultations yet.</p>}
    {links.map(link => <article key={link.id} className="care-row"><h3>{doctor ? link.patient : link.doctor_name}</h3>
      <small>{link.state}{!doctor && ' · ' + link.patient}</small>
      {link.reason && <p>{link.reason}</p>}
      <CaseHistory care={link.id} />
      {((doctor && link.state==='pending') || (!doctor && link.state==='clarification')) && <details>
        <summary>{doctor ? 'Request clarification' : 'Reply to clarification'}</summary>
        <form className="form" onSubmit={event=>{
          event.preventDefault();const note=new FormData(event.currentTarget).get('note')
          if(window.confirm('Send this message to the other participant?')) void state.act(()=>api(
            `/care/${link.id}/association/${doctor?'clarification':'responded'}`,jsonRequest('PUT',{...confirmation,note})), 'Consultation updated.')
        }}><label>Message<textarea name="note" required maxLength={500} /></label><button className="button secondary" disabled={state.busy}>Send clarification</button></form>
      </details>}
      {!doctor && ['pending','accepted','clarification','declined'].includes(link.state) && Boolean(doctors.value?.some(item=>item.id!==link.doctor)) &&
        <details><summary>Choose another doctor</summary><form className="form" onSubmit={event=>{
          event.preventDefault();const data=new FormData(event.currentTarget)
          if(window.confirm('Close this case, cancel future appointments, and send a new request with only the selected sharing categories?'))
            void state.act(()=>api(`/care/${link.id}/reassign`,jsonRequest('POST',{...confirmation,profile:link.profile,
              doctor:data.get('doctor'),reason:data.get('reason'),scopes:data.getAll('scopes')})),'New consultation requested.')
        }}><label>Alternative doctor<select name="doctor">{doctors.value?.filter(item=>item.id!==link.doctor).map(item=>
          <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label>Reason for new doctor<textarea name="reason" required maxLength={500} /></label><Shares />
          <button className="button secondary" disabled={state.busy}>Confirm reassignment</button></form></details>}
      {!doctor && link.state === 'accepted' && <details><summary>Change sharing</summary>
        <form className="form" onSubmit={event => {
          event.preventDefault()
          const data = new FormData(event.currentTarget)
          if (window.confirm('Confirm the updated sharing permissions?')) void state.act(() => api(
            `/care/${link.id}/sharing`, jsonRequest('PUT', { scopes: data.getAll('scopes'), ...confirmation }),
          ))
        }}>
          <Shares key={link.scopes.join()} selected={link.scopes} />
          <button className="button secondary" disabled={state.busy}>Save sharing permissions</button>
        </form></details>}
      <div className="actions">
        {doctor && link.state === 'pending' && ['accepted', 'declined'].map(decision =>
          <button key={decision} className="button secondary" disabled={state.busy} onClick={() => {
            if (window.confirm(decision === 'accepted' ? 'Accept this consultation?' : 'Decline this consultation?')) {
              void state.act(() => api(`/care/${link.id}/association/${decision}`, jsonRequest('PUT', confirmation)))
            }
          }}>{decision === 'accepted' ? 'Accept' : 'Decline'}</button>)}
        {!doctor && ['pending', 'accepted', 'clarification'].includes(link.state) && <button className="button danger" disabled={state.busy} onClick={() => {
          if (window.confirm('End this consultation, revoke sharing and cancel upcoming appointments?')) void state.act(
            () => api(`/care/${link.id}/association/revoked`, jsonRequest('PUT', confirmation)), 'Sharing revoked.')
        }}>End consultation and sharing</button>}
        {link.state==='accepted' && <button className="button secondary" disabled={state.busy} onClick={()=>{
          if(window.confirm('Close this consultation and end future record sharing?')) void state.act(
            ()=>api(`/care/${link.id}/association/closed`,jsonRequest('PUT',confirmation)),'Consultation closed.')
        }}>Close consultation</button>}
      </div>
    </article>)}
  </section>
}

function CaseHistory({care}:{care:string}) {
  const [open,setOpen]=useState(false)
  const rows=useLoad<{id:number;event:string;note:string;created:number}[]>(open?`/care/${care}/history`:undefined)
  return <details onToggle={event=>setOpen(event.currentTarget.open)}><summary>Consultation history</summary>
    <LoadError message={rows.error} />{rows.value?.length===0 && <p>No changes recorded.</p>}
    {rows.value?.map(row=><div key={row.id} className="care-row"><strong>{row.event.replaceAll('_',' ')}</strong>
      <small>{dateLabel(row.created)}</small>{row.note && row.event!=='intake_handoff' && <p>{row.note}</p>}</div>)}
  </details>
}

function CasePicker({ links, selected, choose, doctor }: { links: Link[]; selected: string; choose: (id: string) => void; doctor: boolean }) {
  if (!links.length) return <p>No consultations are available here.</p>
  return <label>Consultation<select value={selected} onChange={event => choose(event.target.value)}>
    {links.map(link => <option key={link.id} value={link.id}>{doctor ? link.patient : link.doctor_name + ' · ' + link.patient}</option>)}
  </select></label>
}

function Assigned({ links, initial, view = 'chart' }: { links: Link[]; initial?: string; view?: 'chart' | 'timeline' | 'reports' }) {
  const [selected, setSelected] = useState('')
  const [reportId, setReport] = useState('')
  const care = selected || links.find(link => link.id === initial)?.id || links[0]?.id || ''
  const record = useLoad<{ name: string; chart: Chart }>(care ? `/care/${care}/chart` : undefined)
  const [showTimeline,setShowTimeline]=useState(false)
  const longitudinal=useLoad<{timeline:TimelineEvent[];tasks:CareTask[]}>(care && (showTimeline || view === 'timeline') ? `/care/${care}/timeline` : undefined)
  const report = useLoad<Report>(care && reportId ? `/care/${care}/reports/${reportId}` : undefined)
  return <section className="card stack"><CasePicker links={links} selected={care} choose={id => { setSelected(id); setReport('') }} doctor />
    <LoadError message={record.error || report.error} />
    {care && !record.value && !record.error && <p role="status">Loading patient chart…</p>}
    {record.value && <><h2>{record.value.name}</h2>{view === 'chart' && <ChartView chart={record.value.chart} />}
      {view !== 'reports' && <details open={view === 'timeline' || undefined} onToggle={event=>setShowTimeline(event.currentTarget.open)}><summary>Authorized patient timeline and monitoring</summary>
        <LoadError message={longitudinal.error} />
        {longitudinal.value && <><TimelineEntries entries={longitudinal.value.timeline} />
          {longitudinal.value.tasks.map(task=><p className="care-row" key={task.id}>{task.title} · {dateLabel(task.due)} · {task.outcome || 'Scheduled'}</p>)}</>}
      </details>}
      {view === 'reports' && !record.value.chart.reports && <p>This patient hasn’t shared the reports category.</p>}
      {view !== 'timeline' && record.value.chart.reports && <div><h3>Shared reports</h3>
        {!record.value.chart.reports.length && <p>No reviewed reports have been shared.</p>}
        {record.value.chart.reports.map(item => <button key={item.id} className="list-button" onClick={() => setReport(item.id)}>{item.label}</button>)}
      </div>}
      {view !== 'timeline' && (record.value.chart.reports?.length || 0)>1 && <ReportComparison key={care} care={care} reports={record.value.chart.reports || []} />}
      {report.value && <section className="stack"><h3>{report.value.label}</h3>
        <a href={`/api/care/${care}/reports/${report.value.id}/original`}>Download original shared report</a>
        <ul className="plain-list">{report.value.findings.map((finding, index) =>
          <li key={index}><strong>{report.value?.corrections[`${index}.test_name`] ?? finding.test_name?.text}</strong> {' '}
            {report.value?.corrections[`${index}.value`] ?? finding.value?.text} {' '}
            {report.value?.corrections[`${index}.unit`] ?? finding.unit?.text}
            {finding.value && <small>Page {finding.value.page}, line {finding.value.line + 1}</small>}</li>)}</ul>
        {report.value.pages.map(page => <details key={page.number}>
          <summary>Page {page.number} · {page.method.replaceAll('_', ' ')}</summary>
          <pre>{page.lines.map(line => line.text).join('\n')}</pre>
        </details>)}
      </section>}
    </>}
  </section>
}

function ReportComparison({care,reports}:{care:string;reports:NonNullable<Chart['reports']>}) {
  const [query,setQuery]=useState('')
  type Reading={name:string;value:string;unit:string;range:string;page:number|null}
  const view=useLoad<{first:string;second:string;values:{first:Reading;second:Reading;same_unit:boolean}[]}>(query?`/care/${care}/report-comparison?`+query:undefined)
  return <details><summary>Compare shared reports</summary><form className="form" onSubmit={event=>{
    event.preventDefault();const data=new FormData(event.currentTarget)
    setQuery(new URLSearchParams({first:String(data.get('first')),second:String(data.get('second'))}).toString())
  }}>{['first','second'].map((name,index)=><label key={name}>{index===0?'First report':'Second report'}<select name={name} defaultValue={reports[index].id}>
    {reports.map(report=><option key={report.id} value={report.id}>{report.label}</option>)}</select></label>)}
    <button className="button secondary">Compare literal values</button></form><LoadError message={view.error} />
    {view.value?.values.length===0 && <p>No unambiguous matching values were found.</p>}
    {view.value?.values.map(row=><article className="care-row" key={row.first.name}><strong>{row.first.name}</strong>
      <p>{view.value?.first}: {row.first.value} {row.first.unit} · {row.first.range} · Page {row.first.page || '—'}</p>
      <p>{view.value?.second}: {row.second.value} {row.second.unit} · {row.second.range} · Page {row.second.page || '—'}</p>
      {!row.same_unit && <small>The reports use different units. Values are shown as reported.</small>}</article>)}
  </details>
}

function Availability() {
  const slots = useLoad<Slot[]>('/care/calendar/availability')
  const state = useAction(slots.refresh)
  return <div className="workspace-grid">
    <section className="card stack"><h2>Publish availability</h2><ActionStatus state={state} />
      <form className="form" onSubmit={event => {
        event.preventDefault()
        const form = event.currentTarget
        const data = new FormData(form)
        void state.act(() => api('/care/calendar/availability', jsonRequest('POST', {
          starts: iso(data, 'starts'), ends: iso(data, 'ends'), mode: data.get('mode'),
        })), 'Availability published.').then(ok => { if (ok) form.reset() })
      }}>
        <label>Start<input name="starts" type="datetime-local" required /></label>
        <label>End<input name="ends" type="datetime-local" required /></label>
        <label>Consultation method<select name="mode"><option value="in_person">In person</option><option value="phone">Phone</option><option value="video">Video</option></select></label>
        <button className="button" disabled={state.busy}>Add availability</button>
      </form></section>
    <section className="card stack"><h2>Published slots</h2><LoadError message={slots.error} />
      {slots.value?.length === 0 && <p>No upcoming availability.</p>}
      {slots.value?.map(slot => <article className="section-heading" key={slot.id}><div>{dateLabel(slot.starts)}<small>
        {slot.booked ? 'Booked' : slot.open ? 'Open' : 'Withdrawn'} · {slot.mode.replaceAll('_', ' ')}</small></div>
        {Boolean(slot.open && !slot.booked) && <button className="button danger compact" disabled={state.busy} onClick={() => {
          if (window.confirm('Withdraw this availability slot?')) void state.act(() => api('/care/calendar/availability/' + slot.id, { method: 'DELETE' }))
        }}>Withdraw</button>}</article>)}
    </section>
  </div>
}

function BookingForm({ links, reload, visit, doctor }: { links: Link[]; reload: () => void; visit?: Visit; doctor: boolean }) {
  const [selected, setSelected] = useState(visit?.care || '')
  const care = selected || links[0]?.id || ''
  const slots = useLoad<Slot[]>(care ? `/care/${care}/slots` : undefined)
  const state = useAction(() => { slots.refresh(); reload() })
  return <div className="stack">
    {!visit && <CasePicker links={links} doctor={doctor} selected={care} choose={setSelected} />}
    <ActionStatus state={state} /><LoadError message={slots.error} />
    {care && <form className="form" onSubmit={event => {
      event.preventDefault()
      const slot = new FormData(event.currentTarget).get('slot')
      if (!slot || !window.confirm(visit ? 'Confirm the new appointment time?' : 'Confirm this in-app appointment?')) return
      const path = visit ? `/care/calendar/bookings/${visit.id}/move` : '/care/calendar/bookings'
      void state.act(() => api(path, jsonRequest(visit ? 'PUT' : 'POST', visit ? { slot, ...confirmation } : { slot, care, ...confirmation })),
        visit ? 'Appointment rescheduled.' : 'Appointment booked in EzCare.')
    }}>
      <label>Available time<select name="slot" required>{slots.value?.map(slot =>
        <option key={slot.id} value={slot.id}>{dateLabel(slot.starts)} · {slot.mode.replaceAll('_', ' ')}</option>)}</select></label>
      {slots.value?.length === 0 && <p>No open slots for this consultation.</p>}
      <button className="button" disabled={state.busy || !slots.value?.length}>{visit ? 'Confirm new time' : 'Book appointment'}</button>
    </form>}
  </div>
}

function Appointments({ overview, links, doctor, reload }: { overview: Overview; links: Link[]; doctor: boolean; reload: () => void }) {
  const state = useAction(reload)
  return <div className="workspace-grid">
    {!doctor && <section className="card stack"><h2>Book an EzCare appointment</h2><p>Bookings are recorded in EzCare.</p>
      <BookingForm links={links} doctor={false} reload={reload} /></section>}
    <section className="card stack"><h2>Appointments</h2><ActionStatus state={state} />
      {!overview.visits.length && <p>No appointments have been booked.</p>}
      {overview.visits.map(visit => <article className="care-row" key={visit.id}>
        <h3>{doctor ? visit.patient : visit.doctor}</h3><p>{dateLabel(visit.starts)} · {visit.status} · {visit.mode.replaceAll('_', ' ')}</p>
        {visit.status === 'booked' && <div className="stack">
          {links.some(link => link.id === visit.care) && visit.starts * 1000 > Date.now() &&
            <details><summary>Reschedule</summary><BookingForm key={visit.slot} visit={visit} links={links} doctor={doctor} reload={reload} /></details>}
          <div className="actions">
            <button className="button danger compact" disabled={state.busy} onClick={() => {
              if (window.confirm('Cancel this appointment?')) void state.act(() => api(`/care/calendar/bookings/${visit.id}/cancelled`,
                jsonRequest('PUT', confirmation)), 'Appointment cancelled.')
            }}>Cancel appointment</button>
            {doctor && visit.starts * 1000 <= Date.now() && <button className="button secondary compact" disabled={state.busy} onClick={() => {
              if (window.confirm('Mark this appointment complete?')) void state.act(() => api(`/care/calendar/bookings/${visit.id}/completed`,
                jsonRequest('PUT', confirmation)))
            }}>Mark complete</button>}
          </div></div>}
      </article>)}
    </section>
  </div>
}

function draftData(data: FormData) {
  return { kind: data.get('kind'), body: data.get('body'), due: data.get('due') ? iso(data, 'due') : null }
}

function DraftFields({ draft, plans = false }: { draft?: Draft; plans?: boolean }) {
  const followup = draft?.due ? new Date(draft.due * 1000) : undefined
  const local = followup ? new Date(followup.getTime() - followup.getTimezoneOffset() * 60_000).toISOString().slice(0, 16) : ''
  return <>
    <label>Draft type<select name="kind" defaultValue={draft?.kind || (plans ? 'care_plan' : 'summary')}>
      {!plans && <option value="summary">Summary</option>}
      <option value="care_plan">Care plan</option><option value="followup">Follow-up</option></select></label>
    <label>Text<textarea name="body" required maxLength={2500} defaultValue={draft?.body || ''} /></label>
    <label>Follow-up date and time<input name="due" type="datetime-local" defaultValue={local} /></label>
  </>
}

function Drafts({ links, doctor, plans, initial }: { links: Link[]; doctor: boolean; plans: boolean; initial?: string }) {
  const [selected, setSelected] = useState('')
  const care = selected || links.find(link => link.id === initial)?.id || links[0]?.id || ''
  const view = useLoad<Draft[]>(care ? `/care/${care}/drafts` : undefined)
  const state = useAction(view.refresh)
  const shown = doctor && plans ? view.value?.filter(draft => draft.kind !== 'summary') : view.value
  return <section className="card stack"><h2>{doctor ? plans ? 'Patient plans' : 'Clinical draft review' : 'Reviewed care plans and follow-ups'}</h2>
    <CasePicker links={links} doctor={doctor} selected={care} choose={setSelected} />
    <LoadError message={view.error} /><ActionStatus state={state} />
    {doctor && care && <>
      {!plans && <button className="button secondary" disabled={state.busy} onClick={() => void state.act(
        async () => {
          const result = await api<{ origin: string }>(`/care/${care}/summarize`, { method: 'POST' })
          if (result.origin === 'local_chart') return
        }, 'A private chart summary draft is ready for review.')}>Draft a chart summary</button>}
      {!plans && <details><summary>Attach references to a private draft</summary><form className="form" onSubmit={event=>{
        event.preventDefault();const form=event.currentTarget
        const topic=new FormData(form).get('topic')
        void state.act(()=>api(`/care/${care}/evidence-draft`,jsonRequest('POST',{topic})), 'Reference draft saved.').then(ok=>{if(ok)form.reset()})
      }}><label>General topic<textarea name="topic" required minLength={3} maxLength={120} /></label>
        <button className="button secondary" disabled={state.busy}>Find references and save draft</button></form></details>}
      <details><summary>{plans ? 'Write a care plan or follow-up' : 'Write a new clinical draft'}</summary>
        <form className="form" onSubmit={event => {
          event.preventDefault()
          const form = event.currentTarget
          void state.act(() => api(`/care/${care}/drafts`, jsonRequest('POST', draftData(new FormData(form)))),
            'Private draft saved.').then(ok => { if (ok) form.reset() })
        }}><DraftFields plans={plans} /><button className="button" disabled={state.busy}>Save private draft</button></form></details>
    </>}
    {care && !view.value && !view.error && <p role="status">Loading reviewed items…</p>}
    {shown?.length === 0 && <p>{doctor ? 'No drafts for this consultation.' : 'No reviewed items are available.'}</p>}
    {shown?.map(draft => <article key={draft.id + draft.revision} className="care-row">
      <h3>{draft.kind.replaceAll('_', ' ')}</h3>
      <small>{draft.state} · Version {draft.revision} · {draft.origin.replaceAll('_', ' ')}</small>
      <p className="clinical-body">{draft.body}</p>
      {draft.sources?.map(source=><details key={source.url+source.locator}><summary>{source.title}</summary>
        <p>{source.excerpt}</p><a href={safeLink(source.url)} target="_blank" rel="noreferrer">Original source</a></details>)}
      {doctor && <DraftHistory id={draft.id} />}
      {draft.review_note && <p>{draft.review_note}</p>}
      {draft.due && <p>Follow-up · {dateLabel(draft.due)}</p>}
      {doctor && ['draft', 'clarification'].includes(draft.state) && <details><summary>Revise draft</summary>
        <form className="form" onSubmit={event => {
          event.preventDefault()
          const data = draftData(new FormData(event.currentTarget))
          void state.act(() => api(`/care/clinical/${draft.id}`, jsonRequest('PUT', { ...data, revision: draft.revision })))
        }}><DraftFields draft={draft} plans={plans} /><button className="button secondary" disabled={state.busy}>Save new version</button></form>
      </details>}
      {doctor && draft.state === 'draft' && <form className="form" onSubmit={event => {
        event.preventDefault()
        const data = Object.fromEntries(new FormData(event.currentTarget))
        const prompt = data.state === 'approved' ? 'Approve and release this exact version to the patient?' : 'Record this review decision?'
        if (window.confirm(prompt)) void state.act(() => api(`/care/clinical/${draft.id}/review`,
          jsonRequest('PUT', { ...data, revision: draft.revision, ...confirmation })), 'Review decision recorded.')
      }}>
        <label>Decision<select name="state"><option value="clarification">Request clarification</option>
          <option value="rejected">Reject</option><option value="approved">Approve and release this version</option></select></label>
        <label>Review note<textarea name="note" maxLength={500} /></label>
        <button className="button" disabled={state.busy}>Confirm decision</button>
      </form>}
      {!doctor && (draft.acknowledgement ? <small>Acknowledged {dateLabel(draft.acknowledgement)}</small> :
        <button className="button secondary" disabled={state.busy} onClick={() => {
          if (window.confirm('Acknowledge that you have read this item?')) void state.act(
            () => api(`/care/clinical/${draft.id}/acknowledge`, jsonRequest('PUT', confirmation)), 'Acknowledgement recorded.')
        }}>Acknowledge reviewed item</button>)}
    </article>)}
  </section>
}

function DraftHistory({id}:{id:string}) {
  const [open,setOpen]=useState(false)
  const rows=useLoad<{id:number;revision:number;body:string;state:string;note:string;created:number}[]>(open?`/care/clinical/${id}/history`:undefined)
  return <details onToggle={event=>setOpen(event.currentTarget.open)}><summary>Draft revision history</summary><LoadError message={rows.error} />
    {rows.value?.map(row=><article key={row.id} className="care-row"><small>Revision {row.revision} · {row.state} · {dateLabel(row.created)}</small>
      <p className="clinical-body">{row.body}</p>{row.note && <p>{row.note}</p>}</article>)}
  </details>
}

function PersonalReminders({ overview }: { overview: Overview }) {
  const [selected, setSelected] = useState('')
  const profiles = overview.profiles || []
  const profile = selected || profiles[0]?.id || ''
  const active = profiles.find(row => row.id === profile)
  const base = '/workspace/profiles/' + profile + '/reminders'
  const reminders = useLoad<Reminder[]>(profile ? base : undefined)
  const state = useAction(reminders.refresh)
  const standalone = reminders.value?.filter(item => !item.tracks_outcome)
  return <section className="card stack"><h2>Care reminders</h2>
    <LoadError message={reminders.error} /><ActionStatus state={state} />
    {profiles.length > 1 && <label>Reminder profile<select value={profile} onChange={event => setSelected(event.target.value)}>
      {profiles.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>}
    {standalone?.map(item => <article className="section-heading" key={item.id}><div>{item.title}<small>{dateLabel(item.due)}</small></div>
      {item.completed ? <small>Completed</small> : (active?.owned || active?.permission === 'manage') &&
        <button className="button secondary compact" disabled={state.busy} onClick={() => void state.act(
          () => api(base + '/' + item.id, { method: 'PUT' }), 'Reminder completed.')}>Mark done</button>}</article>)}
    {reminders.value && (active?.owned || active?.permission === 'manage') && <form className="form" onSubmit={event => {
      event.preventDefault()
      const form = event.currentTarget
      const data = new FormData(form)
      void state.act(() => api(base, jsonRequest('POST', { title: data.get('title'), due: iso(data, 'due') })),
        'Reminder added.').then(ok => { if (ok) form.reset() })
    }}><label>Reminder<input name="title" required maxLength={100} /></label>
      <label>Due<input name="due" type="datetime-local" required /></label>
      <button className="button" disabled={state.busy}>Add reminder</button></form>}
    {active?.owned && <CareTasks key={profile} base={'/workspace/profiles/'+profile} />}
  </section>
}

export function ConnectedCare({ route, account, overview, refresh, selection, targetDoctor, targetProfile }: {
  route: string; account: Account; overview: Overview; refresh: () => void; selection?: string; targetDoctor?:string; targetProfile?:string
}) {
  const doctor = account.role === 'doctor'
  const found = useLoad<Link[]>(route === 'availability' ? undefined : '/care')
  if (route !== 'availability' && !found.value && !found.error) return <p role="status">Loading consultations…</p>
  const all = found.value || []
  const active = all.filter(item => item.state === 'accepted')
  let page
  if (route === 'availability') page = <Availability />
  else if (route === 'appointments') page = <Appointments key={route} overview={overview} links={active} doctor={doctor} reload={refresh} />
  else if (route === 'patients') page = <Assigned links={active} initial={selection} />
  else if (route === 'patient-timelines' || route === 'shared-reports') page = <Assigned links={active} initial={selection}
    view={route === 'patient-timelines' ? 'timeline' : 'reports'} />
  else if (route === 'consultations' || route === 'my-doctors') page = <div className="workspace-grid">
    {!doctor && <RequestForm overview={overview} refresh={found.refresh} targetDoctor={targetDoctor} targetProfile={targetProfile} />}<CaseList links={all} doctor={doctor} refresh={found.refresh} /></div>
  else page = <div className="workspace-grid"><Drafts links={doctor ? active : all.filter(item => ['accepted', 'revoked','closed'].includes(item.state))}
    doctor={doctor} plans={route === 'care-plans' && doctor} initial={selection} />{!doctor && <PersonalReminders overview={overview} />}</div>
  return <><LoadError message={found.error} />{page}</>
}
