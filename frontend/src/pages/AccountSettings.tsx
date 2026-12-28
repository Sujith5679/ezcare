import { api, type Account } from '../services/api'
import { ActionStatus, jsonRequest, useAction } from './WorkspaceSupport'

export function AccountSettings({ account, refresh }: { account: Account; refresh: () => Promise<void> }) {
  const name = useAction(() => { void refresh().catch(() => {}) })
  const security = useAction(() => {})
  return <div className="workspace-grid">
    <form className="card form" onSubmit={event => {
      event.preventDefault()
      const data = new FormData(event.currentTarget)
      void name.act(() => api('/profile', jsonRequest('PATCH', { name: data.get('name') })), 'Profile saved.')
    }}><h2>Account details</h2>
      <label>Display name<input name="name" maxLength={70} required defaultValue={account.name} autoComplete="name" /></label>
      <label>Email<input readOnly value={account.email || ''} /></label>
      <button className="button" disabled={name.busy}>Save profile</button><ActionStatus state={name} /></form>
    {!account.demo && <form className="card form" onSubmit={event => {
      event.preventDefault()
      const form = event.currentTarget
      const data = Object.fromEntries(new FormData(form))
      void security.act(() => api('/password', jsonRequest('PUT', data)), 'Password changed. Other sessions were signed out.')
        .then(saved => { if (saved) form.reset() })
    }}><h2>Change password</h2>
      <label>Current password<input name="current" type="password" autoComplete="current-password" maxLength={128} required /></label>
      <label>New password<input name="replacement" type="password" autoComplete="new-password" minLength={12} maxLength={128} required />
        <small>Use at least 12 characters.</small></label>
      <button className="button secondary" disabled={security.busy}>Change password</button><ActionStatus state={security} /></form>}
  </div>
}
