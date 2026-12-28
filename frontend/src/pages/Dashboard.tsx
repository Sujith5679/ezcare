import { WorkspaceIcon, type IconName } from '../components/Icon'
import type { Account, RecordItem } from '../services/api'
import { LoadError, dateLabel, useLoad, type Visit } from './WorkspaceSupport'

type DashboardData = {
  consent?: boolean; unread: number; upcoming: Visit[]; pending_consultations?: number
  report_count?: number; records?: Record<string, RecordItem[]>; reports?: { id: string; label: string }[]
  latest_measurement?: { kind: string; value: string; unit: string; observed: number }
  patients?: { id: string; name: string; care: string }[]
}

function QuickLink({ route, title, detail, icon }: { route: string; title: string; detail: string; icon: IconName }) {
  return <a className="card dashboard-link" href={`#${route}`}>
    <span className="square-icon"><WorkspaceIcon name={icon} /></span>
    <span><strong>{title}</strong><small>{detail}</small></span><WorkspaceIcon name="chevron" />
  </a>
}

export function Dashboard({ account }: { account: Account }) {
  const { value, error } = useLoad<DashboardData>('/dashboard')
  const doctor = account.role === 'doctor'
  return <section className="stack">
    <header className="overview-header">
      <div><p className="eyebrow">{doctor ? 'Clinical overview' : 'Overview'}</p>
        <h1>{account.name}</h1><p>{doctor ? 'Review your appointments and patient requests.' : 'See your appointments, records and latest measurements.'}</p></div>
      <a href="#assistant" className="button"><WorkspaceIcon name="sparkles" /> Open assistant</a>
    </header>
    <LoadError message={error} />
    {!value && !error && <p role="status">Loading overview…</p>}
    {value && <>
      <div className="overview-shortcuts">
        {doctor ? <>
          <QuickLink route="patients" title="Assigned patients" detail={`${value.patients?.length || 0} assigned`} icon="users" />
          <QuickLink route="consultations" title="Consultation requests" detail={`${value.pending_consultations || 0} awaiting a decision`} icon="message" />
        </> : <>
          <QuickLink route="reports" title="Medical records" detail={value.consent
            ? `${value.report_count || 0} saved ${value.report_count === 1 ? 'report' : 'reports'}` : 'Record access is paused'} icon="folder" />
          <QuickLink route="tracking" title="Health tracking" detail={value.latest_measurement
            ? `${value.latest_measurement.value} ${value.latest_measurement.unit} · ${value.latest_measurement.kind.replaceAll('_', ' ')}`
            : 'No recent measurements'} icon="activity" />
        </>}
        <QuickLink route="notifications" title="Notifications" detail={value.unread ? `${value.unread} unread` : 'All caught up'} icon="bell" />
      </div>
      {!doctor && !value.consent && <section className="notice section-heading">
        <p>Enable record consent to manage your health profile and share information with your care team.</p>
        <a href="#settings">Open privacy settings</a></section>}
      <div className="workspace-grid">
        <section className="card stack"><div className="section-heading"><h2>Upcoming appointments</h2>
          <a href="#appointments">View calendar</a></div>
          {value.upcoming.length === 0 && <p className="muted">No upcoming appointments.</p>}
          {value.upcoming.map(visit => <article className="care-row" key={visit.id}>
            <strong>{doctor ? visit.patient : visit.doctor}</strong>
            <small>{dateLabel(visit.starts)} · {visit.mode.replaceAll('_', ' ')}</small>
          </article>)}
        </section>
        {doctor ? <section className="card stack"><div className="section-heading"><h2>Care team activity</h2>
          <a href="#clinical-drafts">Review drafts</a></div>
          {!value.patients?.length && <p className="muted">Patients appear here after an accepted consultation and an active sharing grant.</p>}
          {value.patients?.slice(0, 5).map(patient => <a href={`#patients?case=${encodeURIComponent(patient.care)}`}
            className="list-button" key={patient.care}><WorkspaceIcon name="users" />{patient.name}</a>)}
        </section> : <section className="card stack">
          <div className="section-heading"><h2>Recent reports</h2><a href="#reports">Open reports</a></div>
          {!value.reports?.length && <p className="muted">No reviewed reports to show.</p>}
          {value.reports?.map(report => <a className="list-button" href={`#reports?report=${encodeURIComponent(report.id)}`}
            key={report.id}><WorkspaceIcon name="file" />{report.label}</a>)}
          {value.records?.medication?.length ? <div><h3>Recorded medications</h3>
            <ul className="plain-list">{value.records.medication.slice(0, 3).map((item, index) =>
              <li key={`${item.title}:${index}`}>{item.title}</li>)}</ul><a href="#medications">View medications</a></div> : null}
        </section>}
      </div>
    </>}
  </section>
}
