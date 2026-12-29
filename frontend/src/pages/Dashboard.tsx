import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { WorkspaceIcon, type IconName } from '../components/Icon'
import type { Account, RecordItem } from '../services/api'
import { LoadError, dateLabel, useLoad, type Visit } from './WorkspaceSupport'

type DashboardData = {
  consent?: boolean
  unread: number
  upcoming: Visit[]
  pending_consultations?: number
  pending_drafts?: number
  records?: Record<string, RecordItem[]>
  reports?: { id: string; label: string }[]
  measurements?: { kind: string; value: string; unit: string; observed: number }[]
  tasks?: { id: string; title: string; due: number }[]
  recent_followup?: { title: string; reported: number }
  patients?: { name: string; care: string; pending_drafts: number; demo: boolean }[]
  notifications: { id: string; body: string; created: number; read: number }[]
}

function Panel({ title, icon, route, link, children }: {
  title: string; icon: IconName; route?: string; link?: string; children: ReactNode
}) {
  return <section className="card portal-panel">
    <header><h2><WorkspaceIcon name={icon} />{title}</h2>
      {route && <a href={'#' + route}>{link}<WorkspaceIcon name="chevron" /></a>}</header>
    <div className="portal-panel-body">{children}</div>
  </section>
}

function AssistantShortcut({ doctor }: { doctor: boolean }) {
  const [question, setQuestion] = useState('')
  function open(event: FormEvent) {
    event.preventDefault()
    const prompt = question.trim()
    if (prompt) location.hash = 'assistant?' + new URLSearchParams({ ask: prompt })
  }
  return <Panel title={doctor ? 'Clinical assistant' : 'Health assistant'} icon="sparkles" route="assistant" link="Open chat">
    <form className="portal-question" onSubmit={open}>
      <input aria-label="Ask EzCare" value={question} onChange={event => setQuestion(event.target.value)}
        maxLength={1800} placeholder={doctor ? 'Ask about your clinical workspace' : 'Ask a health question'} />
      <button className="button secondary composer-icon" type="submit" aria-label="Continue in chat"
        disabled={!question.trim()}><WorkspaceIcon name="send" /></button>
    </form>
    <div className="portal-prompts">
      {(doctor ? [['Review drafts', 'Show my clinical drafts'], ['Open a shared chart', 'Summarize my patient chart']] :
        [['Discuss symptoms', 'Help me record my symptoms'], ['Medicine lookup', 'Look up the medicine '], ['Find care', 'Find a hospital near me']]
      ).map(([label, ask]) => <a className="chip" key={label} href={'#assistant?' + new URLSearchParams({ ask })}>{label}</a>)}
    </div>
  </Panel>
}

const readingLabels: Record<string, string> = {
  systolic_pressure: 'Systolic pressure', diastolic_pressure: 'Diastolic pressure',
  pulse: 'Pulse', heart_rate: 'Heart rate', oxygen: 'Blood oxygen', oxygen_saturation: 'Blood oxygen',
  spo2: 'Blood oxygen', glucose: 'Blood glucose', weight: 'Weight', temperature: 'Temperature',
}

export function Dashboard({ account }: { account: Account }) {
  const { value, error, refresh } = useLoad<DashboardData>('/dashboard')
  const doctor = account.role === 'doctor'
  useEffect(() => {
    function visible() { if (!document.hidden) refresh() }
    window.addEventListener('focus', visible)
    document.addEventListener('visibilitychange', visible)
    return () => {
      window.removeEventListener('focus', visible)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [refresh])

  const notifications = value && <Panel title="Recent notifications" icon="bell" route="notifications" link="View all">
    {value.notifications.length ? value.notifications.map(item => <a key={item.id} className="portal-row" href="#notifications">
      <span>{item.body}</span><small>{dateLabel(item.created)}{!item.read && ' · Unread'}</small>
    </a>) : <p className="muted">No notifications yet.</p>}
  </Panel>
  const schedule = value && <Panel title={doctor ? 'Upcoming schedule' : 'Upcoming appointments'} icon="calendar" route="appointments" link="View calendar">
    {value.upcoming.length ? value.upcoming.map(visit => <a className="portal-row" href="#appointments" key={visit.id}>
      <strong>{doctor ? visit.patient : visit.doctor}</strong>
      <small>{dateLabel(visit.starts)} · {visit.mode.replaceAll('_', ' ')}</small>
    </a>) : <p className="muted">No upcoming appointments.</p>}
  </Panel>

  return <section className="portal-overview">
    <header className="card portal-title">
      <div><h1>{doctor ? 'Clinical overview' : 'Welcome, ' + account.name}</h1>
        <p>{doctor ? account.name : 'Your appointments, health records and care in one place.'}
          {account.demo && <span className="portal-fictional"> · {doctor ? 'Fictional profile · credentials unverified' : 'Fictional account'}</span>}
        </p>
      </div>
      {value && doctor && <div className="portal-metrics">
        <a href="#patients"><WorkspaceIcon name="users" /><span>Assigned patients</span><strong>{value.patients?.length ?? 0}</strong></a>
        <a href="#consultations"><WorkspaceIcon name="message" /><span>Consultation requests</span><strong>{value.pending_consultations ?? 0}</strong></a>
        <a href="#clinical-drafts"><WorkspaceIcon name="clipboard" /><span>Drafts awaiting review</span><strong>{value.pending_drafts ?? 0}</strong></a>
        <a href="#notifications"><WorkspaceIcon name="bell" /><span>Unread notifications</span><strong>{value.unread}</strong></a>
      </div>}
      {value && !doctor && <a href={value.consent ? '#care-plans' : '#settings'} className="portal-care-banner">
        <WorkspaceIcon name={value.consent ? 'clock' : 'shield'} />
        <strong>{value.consent ? 'Care plan' : 'Record access paused'}</strong>
        <span>{value.consent ? value.tasks?.[0]?.title ?? 'No tasks or reminders pending' : 'Open privacy settings'}</span>
        <WorkspaceIcon name="chevron" />
      </a>}
    </header>
    <LoadError message={error} />
    {!value && !error && <p role="status">Loading overview…</p>}
    {value && <div className="portal-columns">
      <div className="portal-stack">
        {doctor ? <>
          <Panel title="Clinical review queue" icon="clipboard" route="clinical-drafts" link="Open drafts">
            {value.patients?.some(patient => patient.pending_drafts > 0) ? value.patients.filter(patient => patient.pending_drafts > 0).map(patient =>
              <a className="portal-row" href={'#clinical-drafts?case=' + encodeURIComponent(patient.care)} key={patient.care}>
                <strong>{patient.name}</strong><small>{patient.pending_drafts} awaiting review</small>
              </a>) : <p className="muted">No drafts are waiting for review.</p>}
          </Panel>
          <Panel title="Assigned patients" icon="users" route="patients" link="Open patient list">
            {value.patients?.length ? value.patients.slice(0, 6).map(patient => <a className="portal-row"
              href={'#patients?case=' + encodeURIComponent(patient.care)} key={patient.care}>
              <strong>{patient.name}</strong><small>{patient.demo ? 'Fictional chart' : 'Open shared chart'}</small>
            </a>) : <p className="muted">No active shared charts.</p>}
          </Panel>
          <Panel title="Care plans and follow-ups" icon="clock" route="care-plans" link="Open care plans">
            <p className="muted">Review patient responses and manage follow-ups for your assigned cases.</p>
          </Panel>
        </> : <>
          {schedule}
          <Panel title="Recorded medications" icon="pill" route="medications" link="View medications">
            {value.records?.medication?.length ? value.records.medication.slice(0, 4).map((item, index) =>
              <div className="portal-row" key={item.title + index}><strong>{item.title}</strong>{item.note && <small>{item.note}</small>}</div>
            ) : <p className="muted">{value.consent ? 'No medications recorded.' : 'Record access is paused.'}</p>}
          </Panel>
          <Panel title="Recent follow-up" icon="clock" route="care-plans" link="View plan">
            {value.recent_followup ? <div className="portal-row"><strong>{value.recent_followup.title}</strong>
              <small>{dateLabel(value.recent_followup.reported)}</small></div> : <p className="muted">No completed follow-ups to show.</p>}
          </Panel>
          <AssistantShortcut doctor={false} />
        </>}
      </div>
      <div className="portal-stack">
        {doctor ? <>{schedule}<AssistantShortcut doctor />{notifications}</> : <>
          <Panel title="Health overview" icon="activity" route="tracking" link="Health analytics">
            {value.measurements?.length ? <dl className="portal-readings">
              {value.measurements.slice(0, 6).map(reading => <div key={reading.kind}>
                <dt>{readingLabels[reading.kind] ?? reading.kind.replaceAll('_', ' ')}</dt>
                <dd>{reading.value} {reading.unit}<small>{dateLabel(reading.observed)}</small></dd>
              </div>)}
            </dl> : <p className="muted">{value.consent ? 'No measurements recorded.' : 'Record access is paused.'}</p>}
          </Panel>
          <Panel title="Recent medical records" icon="folder" route="reports" link="View records">
            {value.reports?.length ? value.reports.map(report => <a className="portal-row"
              href={'#reports?report=' + encodeURIComponent(report.id)} key={report.id}>{report.label}</a>
            ) : <p className="muted">No reviewed reports to show.</p>}
          </Panel>
          <Panel title="Tasks and reminders" icon="clock" route="care-plans" link="View care plans">
            {value.tasks?.length ? value.tasks.map(task => <a className="portal-row" href="#care-plans" key={task.id}>
              <strong>{task.title}</strong><small>{dateLabel(task.due)}</small>
            </a>) : <p className="muted">No tasks or reminders pending.</p>}
          </Panel>
          {notifications}
        </>}
      </div>
    </div>}
  </section>
}
