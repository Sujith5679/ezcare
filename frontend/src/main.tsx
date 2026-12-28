import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { WorkspaceIcon } from './components/Icon'
import { api, errorText, type Account, type Status } from './services/api'
import { Assistant } from './pages/Assistant'
import { Dashboard } from './pages/Dashboard'
import { Discovery } from './pages/Discovery'
import { Authentication, Landing } from './pages/Entry'
import { Reports } from './pages/Reports'
import './styles/app.css'

const guest: Account = { authenticated: false, role: 'guest', name: 'Guest', email: null, demo: false }

function App() {
  const [route, setRoute] = useState(location.hash.slice(1) || 'home')
  const [account, setAccount] = useState(guest)
  const [status, setStatus] = useState<Status>()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  async function refresh() { setAccount(await api<Account>('/session')) }
  useEffect(() => {
    function change() { setRoute(location.hash.slice(1) || 'home'); scrollTo(0, 0) }
    addEventListener('hashchange', change)
    void Promise.all([refresh(), api<Status>('/status').then(setStatus)])
      .catch(failure => setError(errorText(failure))).finally(() => setLoading(false))
    return () => removeEventListener('hashchange', change)
  }, [])
  async function logout() {
    try {
      await api('/logout', { method: 'POST' })
      setAccount(guest)
      location.hash = 'home'
    } catch (failure) { setError(errorText(failure)) }
  }
  const nav = [
    ['assistant', 'Assistant'], ['discovery', 'Find care'],
    ...(account.authenticated ? [['dashboard', 'Dashboard']] : []),
    ...(account.role === 'patient' ? [['reports', 'Reports']] : []),
  ]
  let page
  switch (route) {
    case 'login':
    case 'register': page = <Authentication key={route} register={route === 'register'} signedIn={refresh} />; break
    case 'assistant': page = <Assistant key={account.email ?? 'guest'} account={account} status={status} />; break
    case 'discovery': page = <Discovery />; break
    case 'dashboard': page = account.authenticated
      ? <Dashboard key={account.email} account={account} refresh={refresh} />
      : <Authentication key="dashboard-login" register={false} signedIn={refresh} />; break
    case 'reports': page = account.role === 'patient' ? <Reports key={account.email} />
      : <section className="card"><h1>Reports</h1><p>Sign in with a patient account to review personal reports.</p><a className="button" href="#login">Sign in</a></section>; break
    default: page = <Landing />
  }
  return <>
    <a className="skip" href="#content" onClick={event => { event.preventDefault(); document.getElementById('content')?.focus() }}>Skip to content</a>
    <header className="topbar"><div className="topbar-inner">
      <a href="#home" className="brand"><span><WorkspaceIcon name="activity" /></span>EzCare <strong>Simple</strong></a>
      <nav aria-label="Main navigation">{nav.map(([path, name]) => <a href={`#${path}`} aria-current={route === path ? 'page' : undefined} key={path}>{name}</a>)}</nav>
      {account.authenticated ? <button className="button secondary compact" onClick={() => void logout()}>Sign out</button> :
        <a href="#login" className="button secondary compact">Sign in</a>}
    </div></header>
    <main id="content" tabIndex={-1} className="container">
      {error && <p className="error" role="alert">{error}</p>}
      {loading && route !== 'home' ? <p role="status">Loading EzCare…</p> : page}
    </main>
    <footer className="app-footer"><div>EzCare Simple <span>·</span> Local research application</div><a href="tel:112">Emergency in India · 112</a></footer>
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
