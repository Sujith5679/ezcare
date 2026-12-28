import { useEffect, useRef, useState, type FormEvent } from 'react'
import { DirectoryCards } from '../components/Directory'
import { WorkspaceIcon } from '../components/Icon'
import { api, errorText, safeLink, type Account, type Conversation, type Message, type Status } from '../services/api'
import { useLanguage } from '../services/Language'
import { useLoad, type Overview } from './WorkspaceSupport'

function AssistantMessage({ message }: { message: Message }) {
  const { t } = useLanguage()
  return <article className={`bubble ${message.role} ${message.kind === 'emergency' ? 'urgent' : ''}`}>
    <div className="bubble-author">{message.role === 'user' ? 'You' : 'EzCare assistant'}</div>
    <p>{message.text}</p>
    {message.citations?.length ? <section className="cited"><h3>{t('Sources')}</h3>{message.citations.map(citation => <details key={citation.url + citation.locator}>
      <summary>{citation.title}</summary><p>{citation.excerpt}</p>
      <small>{citation.locator}{citation.revised_on ? ` · revised ${citation.revised_on}` :
        citation.published_on ? ` · published ${citation.published_on}` : ''} · {citation.attribution}</small>
      <div className="text-links"><a href={safeLink(citation.url)} target="_blank" rel="noreferrer">Original source</a><a href={safeLink(citation.license_url)} target="_blank" rel="noreferrer">Licence</a></div>
    </details>)}</section> : null}
    {message.directories?.map((result, i) => <DirectoryCards key={i} result={result} />)}
    {message.terminology?.map(result => <section className="local-result" key={result.kind + result.title}>
      <h3>{result.kind === 'laboratory' ? 'LOINC' : 'RxNorm'} · {result.title}</h3>
      {result.alias && <p>{t('Also known as')} {result.alias}</p>}
      {result.ambiguous && <p>{t('Several products may match. Check the exact name and ingredients on the label.')}</p>}
      {result.candidates.length ? <ul>{result.candidates.map(item => <li key={item.code + item.name}>
        {item.brand || item.name} · {item.code}
        {item.brand && item.printed_composition && <div>{t('Listed composition')} · {item.printed_composition}</div>}
      </li>)}</ul> : <p>{t('No exact matches.')}</p>}
      <small>{t('Edition')} {result.version} · {t('Confirm the identity before using this information.')}</small>
      <div className="text-links"><a href={safeLink(result.source)} target="_blank" rel="noreferrer">Source</a>
        {result.license && <a href={safeLink(result.license)} target="_blank" rel="noreferrer">Licence</a>}</div>
    </section>)}
    {message.local?.map(panel => <section className="local-result" key={panel.label}><h3>{panel.label}</h3>
      {panel.notice && <p>{panel.notice}</p>}
      {panel.action && <p><a href={`#${panel.action}`}>Open workspace page</a></p>}
      {!panel.notice && !panel.items?.length && <p>No saved records are available.</p>}
      {panel.items?.map((item, i) => <div key={item.id ?? i}>
        <strong>{item.title ?? item.name}</strong>
        {item.email && <p>{item.email}</p>}{item.note && <p>{item.note}</p>}
        {item.findings?.map((finding, index) => <p key={index}>
          {item.corrections?.[`${index}.test_name`] ?? finding.test_name?.text}{' '}
          {item.corrections?.[`${index}.value`] ?? finding.value?.text}{' '}
          {item.corrections?.[`${index}.unit`] ?? finding.unit?.text}
          {finding.value && <small>Page {finding.value.page}, line {finding.value.line + 1}</small>}
        </p>)}
        {item.pages?.map(page => <details key={page.number}><summary>Page {page.number} · {page.method.replaceAll('_', ' ')}</summary><pre>{page.text}</pre></details>)}
      </div>)}
    </section>)}
    {message.provider && <small className="model-label">{message.provider === 'groq' ? 'Online answer' : 'On-device answer'}</small>}
  </article>
}

export function Assistant({ account, status, startingMode = 'ask' }: {
  account: Account; status?: Status; startingMode?: 'ask' | 'medication'
}) {
  const {language,t} = useLanguage()
  const [messages, setMessages] = useState<Message[]>([])
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [id, setId] = useState<string>()
  const [text, setText] = useState('')
  const [mode, setMode] = useState<'ask' | 'evidence' | 'records' | 'medication' | 'laboratory' | 'match'>(startingMode)
  const [cloud, setCloud] = useState(false)
  const [profile, setProfile] = useState('')
  const { value: workspace } = useLoad<Overview>(account.role === 'patient' ? '/workspace' : undefined)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const sending = useRef<AbortController | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  async function history(signal?: AbortSignal) { setConversations(await api<Conversation[]>('/conversations', { signal })) }
  useEffect(() => {
    const cancel = new AbortController()
    async function init() {
      if (!account.authenticated) await api('/guest', { method: 'POST', signal: cancel.signal })
      await history(cancel.signal)
    }
    void init().catch(failure => { if (!cancel.signal.aborted) setError(errorText(failure)) })
    return () => { cancel.abort(); sending.current?.abort() }
  }, [account.authenticated])
  useEffect(() => { if (messages.length) bottom.current?.scrollIntoView({ block: 'nearest' }) }, [messages])
  async function open(conversation: string) {
    setBusy(true); setError('')
    try { setMessages(await api<Message[]>('/conversations/' + conversation)); setId(conversation); setCloud(false) }
    catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  function reset() { setId(undefined); setMessages([]); setError(''); setText(''); setCloud(false) }
  async function remove() {
    if (!id || !window.confirm('Delete this conversation?')) return
    try { await api('/conversations/' + id, { method: 'DELETE' }); reset(); await history() }
    catch (failure) { setError(errorText(failure)) }
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!text.trim() || busy) return
    const controller = new AbortController()
    sending.current = controller
    setBusy(true); setError('')
    const question = text.trim()
    try {
      if (!account.authenticated) await api('/guest', { method: 'POST', signal: controller.signal })
      const result = await api<{ conversation: string; assistant: Message }>('/conversations/message', {
        method: 'POST', signal: controller.signal,
        body: JSON.stringify({ conversation: id, text: question, mode, cloud, language,
          profile: mode === 'records' || mode === 'match' ? profile || undefined : undefined }),
      })
      setId(result.conversation)
      setMessages(current => [...current.map(message => ({ ...message, local: undefined })), { role: 'user', text: question }, result.assistant])
      setText('')
      await history(controller.signal)
    } catch (failure) {
      if (!controller.signal.aborted) setError(errorText(failure))
    } finally { sending.current = null; setBusy(false) }
  }
  return <section>
    <header className="page-heading"><div><h1>{t('Health assistant')}</h1>
      <p>{account.authenticated ? 'Ask about a health topic or review information in your workspace.' :
        'Ask a health question without creating an account. Guest conversations are temporary.'}</p></div></header>
    <div className="chat-layout">
      <aside className="card chat-history">
        <button className="button secondary" disabled={busy} onClick={reset}><WorkspaceIcon name="message" /> {t('New conversation')}</button>
        <h2>{t('History')}</h2>
        {conversations.length ? conversations.map(chat => <button key={chat.id} disabled={busy} className={`list-button ${id === chat.id ? 'selected' : ''}`} onClick={() => void open(chat.id)}>{chat.title}</button>) : <p className="muted">No conversations yet.</p>}
        {id && <button className="button danger" disabled={busy} onClick={() => void remove()}>Delete conversation</button>}
      </aside>
      <section className="card chat">
        {status?.provider_notice && <p className="notice">Online chat is unavailable. You can still search health references, look up medicines and review reports.</p>}
        <div className="thread" aria-label={t('Conversation')}>
          {messages.length === 0 && <div className="chat-empty"><div className="square-icon"><WorkspaceIcon name="sparkles" /></div><h2>{t('What would you like to know?')}</h2>
            <div className="suggestions">
              <button className="chip" onClick={() => { setMode('ask'); setText(t('Explain what public health means in plain language.')) }}>{t('Ask a general question')}</button>
              <button className="chip" onClick={() => { setMode('evidence'); setText('Hypertension') }}>{t('Find local evidence')}</button>
              <button className="chip" onClick={() => { setMode('medication'); setText('') }}>{t('Look up a medicine')}</button>
              <a className="chip" href="#reports">{t('Review a report')}</a>
            </div></div>}
          {messages.map((message, index) => <AssistantMessage key={index} message={message} />)}
          {busy && <p role="status" className="muted">Working…</p>}
          <div ref={bottom} />
        </div>
        {error && <p role="alert" className="error">{error}</p>}
        <form className="composer" onSubmit={submit}>
          <label>{t('What do you need?')}<select value={mode} onChange={event => {
            const next = event.target.value as typeof mode
            setMode(next)
            if (next === 'match' && !text.trim()) setText(t('Find registered doctors'))
          }}>
            <option value="ask">{t('Ask the assistant')}</option><option value="evidence">{t('Find health references')}</option>
            <option value="medication">{t('Look up a medicine')}</option><option value="laboratory">{t('Look up a laboratory test')}</option>
            <option value="records">{t(account.authenticated ? 'Review workspace records' : 'Review temporary reports or measurements')}</option>
            <option value="match">{t('Find registered doctors')}</option>
          </select></label>
          {(mode === 'records' || mode === 'match') && workspace?.profiles && <label>{t('Health profile')}<select disabled={busy} value={profile}
            onChange={event => { setProfile(event.target.value); setMessages(current => current.map(message => ({ ...message, local: undefined }))) }}>
            <option value="">My profile</option>{workspace.profiles.filter(item => item.relationship !== 'self').map(item =>
              <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></label>}
          {mode === 'ask' && status?.provider === 'groq' && <label className="check"><input type="checkbox" checked={cloud} onChange={event => setCloud(event.target.checked)} /> Share general chat text with Groq for this conversation</label>}
          <p className="muted">Reports and saved records stay on this device.</p>
          <div className="composer-row"><textarea required maxLength={1800} aria-label={t('Message')} placeholder={t('Type a message…')} rows={2} value={text} onChange={event => setText(event.target.value)} />
            {busy ? <button className="button secondary" type="button" onClick={() => sending.current?.abort()}>{t('Cancel')}</button> :
              <button className="button" type="submit" disabled={!text.trim()}><WorkspaceIcon name="send" /> {t('Send')}</button>}
          </div>
        </form>
      </section>
    </div>
  </section>
}
