import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, errorText, type Account, type Status } from './services/api'
import { Assistant } from './pages/Assistant'
import { Dashboard } from './pages/Dashboard'
import { Discovery } from './pages/Discovery'
import { Authentication, Landing, Recovery } from './pages/Entry'
import { Admin } from './pages/Admin'
import { RegisteredDoctors } from './pages/RegisteredDoctors'
import { LanguagePicker, LanguageProvider, useLanguage } from './services/Language'
import { AccountSettings } from './pages/AccountSettings'
import { ChatPrivacy } from './pages/ChatPrivacy'
import { Reports } from './pages/Reports'
import { Workspace, doctorPages, patientPages } from './pages/Workspace'
import { GuestTracking } from './pages/GuestTracking'
import { Brand, ResearchNotice, WorkspaceShell } from './components/Navigation'
import './styles/app.css'
import './styles/workspace.css'

const guest: Account = { authenticated: false, role: 'guest', name: 'Guest', email: null, demo: false }

function App() {
  const { t } = useLanguage()
  const [route, setRoute] = useState(location.hash.slice(1) || 'assistant')
  const [account, setAccount] = useState(guest)
  const [status, setStatus] = useState<Status>()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [section, query = ''] = route.split('?')
  const options = new URLSearchParams(query)
  async function refresh() { setAccount(await api<Account>('/session')) }
  useEffect(() => {
    function change() {
      setRoute(location.hash.slice(1) || 'assistant')
      scrollTo(0, 0)
      requestAnimationFrame(() => document.getElementById('content')?.focus({preventScroll: true}))
    }
    addEventListener('hashchange', change)
    void Promise.all([refresh(), api<Status>('/status').then(setStatus)])
      .catch(failure => setError(errorText(failure))).finally(() => setLoading(false))
    return () => removeEventListener('hashchange', change)
  }, [])
  async function logout() {
    try {
      await api('/logout', { method: 'POST' })
      setAccount(guest)
      location.hash = 'assistant'
    } catch (failure) { setError(errorText(failure)) }
  }
  const roles = account.role === 'doctor' ? doctorPages : patientPages
  let page
  switch (section) {
    case 'login':
    case 'register':
      page = account.authenticated ? <Dashboard account={account} /> :
        <Authentication key={section} register={section === 'register'} signedIn={refresh} />
      break
    case 'recover': page = <Recovery />; break
    case 'assistant': page = <Assistant key={route + (account.email ?? 'guest')} account={account} status={status}
      initialPrompt={options.get('ask') ?? (options.get('topic') === 'medication' ? 'Look up the medicine ' : '')} />; break
    case 'chat-privacy': page = <ChatPrivacy key={account.email ?? 'guest'} account={account} />; break
    case 'discovery': page = options.get('view') === 'registered' ? <RegisteredDoctors account={account} /> : <Discovery />; break
    case 'dashboard': page = account.authenticated
      ? <Dashboard key={account.email} account={account} />
      : <Authentication key="dashboard-login" register={false} signedIn={refresh} />; break
    case 'reports': page = account.role !== 'doctor'
      ? <Reports key={route + account.email} temporary={account.role === 'guest'} profile={options.get('profile') || undefined}
          reportId={options.get('report') || undefined} />
      : <section className="card"><h1>Medical records</h1><p>Open a consultation to view reports shared by a patient.</p><a className="button" href="#patients">Assigned patients</a></section>; break
    case 'tracking':
      page = account.role === 'guest' ? <GuestTracking /> : account.role === 'patient'
        ? <Workspace key={section + account.email} route={section} account={account} refreshAccount={refresh} />
        : <Dashboard account={account} />
      break
    case 'home': page = account.authenticated ? <Dashboard account={account} /> : <Landing />; break
    default:
      page = account.authenticated && roles.some(([path]) => path === section)
        ? <Workspace key={account.email + route} route={section} selection={options.get('case') || undefined}
            targetDoctor={options.get('doctor') || undefined} targetProfile={options.get('profile') || undefined}
            account={account} refreshAccount={refresh} />
        : <section className="card"><h1>Page unavailable</h1><p>Open a page available to your account.</p>
          <a className="button" href={account.authenticated ? '#dashboard' : '#assistant'}>Continue</a></section>
  }
  if (account.role === 'admin') {
    page = section === 'assistant' || section === 'chat-privacy' ? page : section === 'settings' ? <section className="stack"><h1>Administrator account</h1><AccountSettings account={account} refresh={refresh} /></section>
      : <Admin route={section.startsWith('admin-') ? section : 'dashboard'} key={section} />
  }
  const main = <main id="content" tabIndex={-1} className="container">
    {error && <p className="error" role="alert">{error}</p>}
    {loading ? <p role="status">Loading EzCare…</p> : page}
  </main>
  const primaryLinks = [['assistant', 'Assistant'], ['reports', 'Reports'], ['discovery', 'Find care'], ['tracking', 'Health tracking']]
  return <>
    <a className="skip" href="#content" onClick={event => {
      event.preventDefault(); document.getElementById('content')?.focus()
    }}>{t('Skip to content')}</a>
    {account.authenticated ? <WorkspaceShell account={account} section={section === 'home' ? 'dashboard' : section}
      signOut={() => void logout()}>{main}</WorkspaceShell> : <>
      <header className="topbar"><div className="topbar-inner">
        <Brand /><nav aria-label={t('Main navigation')}>{primaryLinks.map(([path, name]) => <a href={'#' + path}
          aria-current={section === path ? 'page' : undefined} key={path}>{t(name)}</a>)}</nav>
        <div className="actions"><LanguagePicker /><a href="#login" className="button secondary compact">{t('Sign in')}</a></div>
      </div></header>{main}<ResearchNotice />
    </>}
  </>
}

createRoot(document.getElementById('root')!).render(<LanguageProvider><App /></LanguageProvider>)
