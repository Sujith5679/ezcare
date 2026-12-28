import { api, type Account } from '../services/api'
import { useState } from 'react'
import { ActionStatus, jsonRequest, useAction } from './WorkspaceSupport'

export function AccountSettings({ account, refresh }: { account: Account; refresh: () => Promise<void> }) {
  const name = useAction(() => { void refresh().catch(() => {}) })
  const security = useAction(() => {})
  const recovery = useAction(() => {})
  const [code,setCode] = useState('')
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
    {!account.demo && account.role!=='admin' && <form className="card form" onSubmit={event=>{
      event.preventDefault();const form=event.currentTarget
      const password=new FormData(form).get('password')
      void recovery.act(async()=>{
        const result=await api<{code:string}>('/recovery/code',jsonRequest('POST',{email:account.email,password}))
        setCode(result.code);form.reset()
      },'One-time code generated.')
    }}><h2>Local recovery code</h2><p>Save the code somewhere private. It expires in 24 hours or after use.</p>
      <label>Current password<input type="password" name="password" autoComplete="current-password" required maxLength={128}/></label>
      <ActionStatus state={recovery} />{code && <p role="status"><code>{code}</code>{' '}<button type="button" onClick={()=>setCode('')}>Hide</button></p>}
      <button className="button secondary" disabled={recovery.busy}>Generate a recovery code</button></form>}
  </div>
}
