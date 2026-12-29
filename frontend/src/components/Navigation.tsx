import { useEffect, useState, type ReactNode } from 'react'
import { WorkspaceIcon, type IconName } from './Icon'
import type { Account } from '../services/api'
import { LanguagePicker, useLanguage } from '../services/Language'

type Link = [string, string, IconName]
const overview: Link[] = [['dashboard', 'Overview', 'home'], ['assistant', 'Health assistant', 'sparkles']]
export const groups: Record<'patient' | 'doctor' | 'admin', { title: string; links: Link[] }[]> = {
  admin: [{ title: 'Administration', links: [['assistant','Health assistant','message'],['dashboard','Overview','home'],['admin-users','Accounts','users'],
    ['admin-credentials','Professional verification','shield'],['admin-activity','Activity and oversight','clipboard'],
    ['admin-system','System status','activity'],['settings','Settings','settings']] }],
  patient: [
    { title: 'Your care', links: [...overview, ['appointments', 'Appointments', 'calendar'],
      ['my-doctors', 'My doctors', 'users'], ['discovery', 'Find care', 'pin']] },
    { title: 'Your health', links: [['reports', 'Medical records', 'folder'], ['health-profile', 'Health profile', 'clipboard'],
      ['tracking', 'Health tracking', 'activity'], ['timeline', 'Health timeline', 'clipboard'], ['medications', 'Medications', 'pill'], ['symptoms', 'Symptom intake', 'message'],
      ['care-plans', 'Care plans & reminders', 'clock'], ['family', 'Family members', 'users']] },
    { title: 'Account', links: [['notifications', 'Notifications', 'bell'], ['settings', 'Settings & privacy', 'settings']] },
  ],
  doctor: [
    { title: 'Clinical workspace', links: [['dashboard', 'Clinical overview', 'home'], ['assistant', 'Clinical assistant', 'sparkles'],
      ['patients', 'Assigned patients', 'users'], ['patient-timelines', 'Patient timelines', 'activity'],
      ['shared-reports', 'Medical records', 'folder'],
      ['consultations', 'Consultation requests', 'message'], ['appointments', 'Appointment calendar', 'calendar'],
      ['clinical-drafts', 'Clinical draft review', 'clipboard'], ['care-plans', 'Care plans & follow-ups', 'clock']] },
    { title: 'Practice', links: [['availability', 'Availability', 'calendar'], ['discovery', 'Find care', 'pin']] },
    { title: 'Account', links: [['notifications', 'Notifications', 'bell'], ['professional', 'Professional profile', 'shield'],
      ['settings', 'Settings & privacy', 'settings']] },
  ],
}

export function Brand({ workspace = false }: { workspace?: boolean }) {
  return <a className="brand" href={workspace ? '#dashboard' : '#assistant'}>
    <span><WorkspaceIcon name="activity" /></span>EzCare
  </a>
}

export function ResearchNotice() {
  const {t} = useLanguage()
  return <footer className="app-footer">
    <div>{t('Research PoC · Not for clinical use')}</div><a href="tel:112">{t('Emergency in India · 112')}</a>
  </footer>
}

export function WorkspaceShell({ account, section, signOut, children }: {
  account: Account; section: string; signOut: () => void; children: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const {t} = useLanguage()
  useEffect(() => { setOpen(false) }, [section])
  const areas = groups[account.role === 'guest' ? 'patient' : account.role]
  const portal = account.role === 'admin' ? 'Administration' : account.role === 'doctor' ? 'Clinical portal' : 'Patient portal'
  const current = areas.flatMap(area => area.links).find(([route]) => route === section)?.[1] ?? portal
  const initials = account.name.split(/\s+/).slice(0, 2).map(word => word[0]).join('').toUpperCase()
  return <div className="workspace-shell" onKeyDown={event => {
    if (event.key === 'Escape' && open) { setOpen(false); document.getElementById('workspace-toggle')?.focus() }
  }}>
    <aside className={`workspace-sidebar ${open ? 'is-open' : ''}`} id="workspace-sidebar">
      <div className="sidebar-brand"><Brand workspace /><small>{t(portal)}</small></div>
      <nav aria-label={t('Workspace')}>
        {areas.map(area => <div className="navigation-area" key={area.title}><p>{t(area.title)}</p>
          {area.links.map(([route, label, icon]) => <a key={route} href={`#${route}`}
            aria-current={section === route ? 'page' : undefined} onClick={() => setOpen(false)}>
            <WorkspaceIcon name={icon} />{t(label)}
          </a>)}</div>)}
      </nav>
    </aside>
    <div className="workspace-body">
      <header className="workspace-top">
        <div className="workspace-location"><span>{t(portal)}</span><WorkspaceIcon name="chevron" /><strong>{t(current)}</strong></div>
        <div className="mobile-workspace"><button id="workspace-toggle" type="button" className="button secondary compact"
          aria-expanded={open} aria-controls="workspace-sidebar" onClick={() => setOpen(value => !value)}>
          <WorkspaceIcon name="menu" /> {t('Menu')}
        </button><Brand workspace /></div>
        <LanguagePicker />
        {account.role !== 'admin' && <a className="icon-link" href="#notifications" aria-label={t('Notifications')}><WorkspaceIcon name="bell" /></a>}
        <details className="account-menu"><summary aria-label={t('Account menu')}><span className="avatar" aria-hidden="true">{initials}</span>
          <span>{account.name}</span></summary><div>
            <a href="#settings" onClick={event => event.currentTarget.closest('details')?.removeAttribute('open')}>{t('Settings')}</a>
            <button className="list-button" onClick={signOut}>{t('Sign out')}</button>
          </div></details>
      </header>
      {children}
      <ResearchNotice />
    </div>
  </div>
}
