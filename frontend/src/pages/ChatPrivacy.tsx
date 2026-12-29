import { useEffect, useState } from 'react'
import { api, errorText, type Account } from '../services/api'

export function ChatPrivacy({ account }: { account: Account }) {
  const [enabled, setEnabled] = useState<boolean>()
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      if (!account.authenticated) await api('/guest', { method: 'POST', signal: controller.signal })
      const preference = await api<{ enabled: boolean }>('/conversations/online-assistance', { signal: controller.signal })
      setEnabled(preference.enabled)
    }
    void load().catch(failure => { if (!controller.signal.aborted) setError(errorText(failure)) })
    return () => controller.abort()
  }, [account.authenticated])

  async function update(value: boolean) {
    setSaving(true); setError('')
    try {
      const preference = await api<{ enabled: boolean }>('/conversations/online-assistance', {
        method: 'PUT', body: JSON.stringify({ enabled: value }),
      })
      setEnabled(preference.enabled)
    } catch (failure) { setError(errorText(failure)) }
    finally { setSaving(false) }
  }

  return <section className="stack">
    <header className="page-heading"><h1>Chat privacy</h1></header>
    <div className="card stack">
      <p>Automatic routing uses Groq for eligible general questions and can search public sources. Private readings, reports and saved records stay on this device.</p>
      <p role="status">{enabled === undefined ? 'Loading preference…' : enabled ? 'Automatic routing is on.' : 'Chat stays on this device.'}</p>
      <p>{account.authenticated ? 'Applies to this account.' : 'Applies to this guest session.'}</p>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button className="button secondary" disabled={enabled === undefined || saving} aria-pressed={enabled === true} onClick={() => void update(true)}>Use automatic routing</button>
        <button className="button secondary" disabled={enabled === undefined || saving} aria-pressed={enabled === false} onClick={() => void update(false)}>Keep chat local</button>
      </div>
      <a href="#assistant">Back to chat</a>
    </div>
  </section>
}
