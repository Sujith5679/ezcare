import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { DirectoryCards } from '../components/Directory'
import { WorkspaceIcon } from '../components/Icon'
import { api, errorText, safeLink, uploadWithProgress, type Account, type Conversation, type Message, type Status } from '../services/api'
import { useLanguage } from '../services/Language'
import { useLoad } from './WorkspaceSupport'
import { AssistantCards, type Interact } from './AssistantCards'

function AssistantMessage({ message, busy, interact }: { message: Message; busy: boolean; interact: Interact }) {
  const { t } = useLanguage()
  return <article className={`bubble ${message.role} ${message.kind === 'emergency' ? 'urgent' : ''}`}>
    <div className="bubble-author">{message.role === 'user' ? 'You' : 'EzCare assistant'}</div>
    <p>{message.text}</p>
    {message.source_claims?.length ? <section className="local-result"><h3>{t('From the health references')}</h3>
      {message.source_claims.map((claim,index) => {
        const source=message.citations?.[claim.citation]
        return source ? <blockquote key={index}>{claim.text} <a href={safeLink(source.url)} target="_blank" rel="noreferrer">{source.title}</a></blockquote> : null
      })}</section> : null}
    {message.card_version === 1 && message.cards?.length ? <AssistantCards items={message.cards} busy={busy} interact={interact} /> : null}
    {message.citations?.length ? <section className="cited"><h3>{t('Sources')}</h3>{message.citations.map(citation => <details key={citation.url + citation.locator}>
      <summary>{citation.title}</summary><p>{citation.excerpt}</p>
      <small>{citation.locator}{citation.revised_on ? ` · revised ${citation.revised_on}` :
        citation.published_on ? ` · published ${citation.published_on}` : ''} · {citation.attribution}</small>
      <div className="text-links"><a href={safeLink(citation.url)} target="_blank" rel="noreferrer">Original source</a><a href={safeLink(citation.license_url)} target="_blank" rel="noreferrer">Licence</a></div>
    </details>)}</section> : null}
    {message.directories?.map((result, i) => <DirectoryCards key={i} result={result} />)}
    {message.terminology?.map(result => <section className="local-result" key={result.kind + result.title}>
      <h3>{result.kind === 'laboratory' ? 'Laboratory test' : 'Medicine reference'} · {result.title}</h3>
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
  </article>
}

type Submission = {
  text: string
  files: File[]
  batch: string
  conversation?: string
  online: boolean
}
type TurnResult = {
  conversation?: string
  assistant?: Message
  failed_attachments?: { index: number; message: string }[]
}
const FILE_LIMIT = 4 * 1024 * 1024
const FILE_TYPES = new Set(['application/pdf', 'image/png', 'image/jpeg'])

function FilePreview({ file, remove }: { file: File; remove?: () => void }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    const preview = URL.createObjectURL(file)
    setUrl(preview)
    return () => URL.revokeObjectURL(preview)
  }, [file])
  return <li>
    <a href={url || undefined} target="_blank" rel="noreferrer" aria-label={'Preview ' + file.name}>
      {url && file.type.startsWith('image/') ? <img src={url} alt="" /> : <WorkspaceIcon name="file" />}
      <span>{file.name}<small>{Math.max(1, Math.ceil(file.size / 1024))} KB</small></span>
    </a>
    {remove && <button className="icon-link" type="button" onClick={remove} aria-label={'Remove ' + file.name}>
      <WorkspaceIcon name="close" />
    </button>}
  </li>
}

export function Assistant({ account, status, initialPrompt = '' }: {
  account: Account; status?: Status; initialPrompt?: string
}) {
  const {language,t} = useLanguage()
  const [messages, setMessages] = useState<Message[]>([])
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [id, setId] = useState<string>()
  const [text, setText] = useState(initialPrompt)
  const [files, setFiles] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState('')
  const [error, setError] = useState('')
  const [retry, setRetry] = useState<Submission>()
  const [permission, setPermission] = useState<Submission>()
  const [online, setOnline] = useState(false)
  const { value: notices } = useLoad<{id:string;body:string;read:number}[]>(account.authenticated ? '/workspace/notifications' : undefined)
  const fileInput = useRef<HTMLInputElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const sending = useRef<AbortController | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const mayAttach = account.role !== 'admin'
  const lastButton = useRef<HTMLButtonElement>(null)

  async function history(signal?: AbortSignal) {
    setConversations(await api<Conversation[]>('/conversations', { signal }))
  }
  useEffect(() => {
    const cancel = new AbortController()
    async function init() {
      if (!account.authenticated) await api('/guest', { method: 'POST', signal: cancel.signal })
      await history(cancel.signal)
    }
    void init().catch(failure => { if (!cancel.signal.aborted) setError(errorText(failure)) })
    return () => { cancel.abort(); sending.current?.abort() }
  }, [account.authenticated])
  useLayoutEffect(() => {
    if (!composer.current) return
    composer.current.style.height = 'auto'
    composer.current.style.height = Math.min(composer.current.scrollHeight + 2, 148) + 'px'
  }, [text])
  useEffect(() => {
    if (messages.length || progress || permission) bottom.current?.scrollIntoView({
      block: 'nearest',
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
    })
  }, [messages, progress, permission])
  useEffect(() => {
    if (permission) lastButton.current?.focus({ preventScroll: true })
  }, [permission])

  function clearDraft(next = '') {
    setText(next); setFiles([]); setRetry(undefined); setPermission(undefined)
  }
  async function open(conversation: string) {
    setBusy(true); setError('')
    try {
      setMessages(await api<Message[]>('/conversations/' + conversation))
      setId(conversation); setOnline(false); clearDraft()
    } catch (failure) { setError(errorText(failure)) }
    finally { setBusy(false) }
  }
  function reset() {
    setId(undefined); setMessages([]); setError(''); setOnline(false); clearDraft()
  }
  async function remove() {
    if (!id || !window.confirm('Delete this conversation?')) return
    try { await api('/conversations/' + id, { method: 'DELETE' }); reset(); await history() }
    catch (failure) { setError(errorText(failure)) }
  }
  function draft(value: string) {
    setText(value); setRetry(undefined); setPermission(undefined); setError('')
  }
  function queue(incoming: FileList | null) {
    if (!incoming) return
    const next = [...files, ...incoming]
    if (next.length > 3 || next.reduce((sum, file) => sum + file.size, 0) > FILE_LIMIT) {
      setError('Attach up to three files totaling 4 MB.')
      return
    }
    if (next.some(file => !FILE_TYPES.has(file.type) || !file.size)) {
      setError('Choose a PDF, PNG or JPEG file that contains data.')
      return
    }
    setFiles(next); setRetry(undefined); setPermission(undefined); setError('')
  }
  function suggest(question: string) {
    draft(question)
    composer.current?.focus()
  }
  async function send(job: Submission) {
    if (busy || sending.current) return
    const controller = new AbortController()
    sending.current = controller
    setBusy(true); setError(''); setRetry(undefined); setPermission(undefined)
    setProgress(job.files.length ? 'Sending attachments…' : 'Preparing a reply…')
    try {
      if (!account.authenticated) await api('/guest', { method: 'POST', signal: controller.signal })
      let result: TurnResult
      if (job.files.length) {
        const body = new FormData()
        body.set('batch', job.batch)
        body.set('text', job.text)
        body.set('language', language)
        if (job.conversation) body.set('conversation', job.conversation)
        job.files.forEach(file => body.append('files', file))
        result = await uploadWithProgress<TurnResult>('/conversations/attachments', body, controller.signal, () => {
          setProgress(job.files.length === 1 ? 'Reading your document…' : 'Reading your documents…')
        })
      } else {
        result = await api<TurnResult>('/conversations/message', {
          method: 'POST', signal: controller.signal,
          body: JSON.stringify({ conversation: job.conversation, text: job.text, cloud: job.online, language }),
        })
      }
      if (result.assistant?.kind === 'online_consent') {
        setPermission(job)
        return
      }
      const failed = result.failed_attachments ?? []
      const remaining = failed.flatMap(item => job.files[item.index] ? [job.files[item.index]] : [])
      if (result.assistant) {
        const filenames = job.files.length ? '\n' + job.files.map(file => file.name).join('\n') : ''
        const question = (job.text || 'Review these documents') + filenames
        const reply = result.assistant
        setId(result.conversation)
        setMessages(current => [
          ...current.map(message => ({ ...message, local: undefined, cards: undefined })),
          { role: 'user', text: question }, reply,
        ])
        setText(remaining.length ? job.text : '')
        setFiles(remaining)
        void history().catch(() => {})
      }
      if (failed.length) {
        setError(failed.map(item => (job.files[item.index]?.name ?? 'Attachment') + ' · ' + item.message).join('\n'))
        setRetry({
          ...job, files: remaining, conversation: result.conversation ?? job.conversation,
          batch: result.assistant ? crypto.randomUUID().replaceAll('-', '') : job.batch,
        })
      }
    } catch (failure) {
      setError(controller.signal.aborted ? 'Response stopped. Your message is ready to retry.' : errorText(failure))
      setRetry(job)
    } finally {
      sending.current = null; setBusy(false); setProgress('')
    }
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    if (permission || (!text.trim() && !files.length)) return
    void send(retry ?? {
      conversation: id, text: text.trim(), files, batch: crypto.randomUUID().replaceAll('-', ''), online,
    })
  }
  const interact: Interact = async (action, event, values) => {
    if (!id || busy) return false
    setBusy(true); setError('')
    try {
      const result = await api<Message>('/conversations/' + id + '/interact', {
        method: 'POST', body: JSON.stringify({ id: action.id, event, values, language }),
      })
      setMessages(current => [
        ...(result.clear_workspace ? current.map(message => ({ ...message, cards: undefined, local: undefined })) : current),
        result,
      ])
      return true
    } catch (failure) { setError(errorText(failure)); return false }
    finally { setBusy(false) }
  }

  const title = account.role === 'doctor' ? 'Clinical assistant' : account.role === 'admin' ? 'Administration assistant' : 'Health assistant'
  return <section className="assistant-page">
    <header className="page-heading"><div><h1>{t(title)}</h1>
      {account.role === 'guest' && <p>Ask without an account. Guest conversations are temporary.</p>}</div></header>
    <div className="chat-layout">
      <aside className="card chat-history">
        <button className="button secondary" disabled={busy} onClick={reset}><WorkspaceIcon name="message" /> {t('New conversation')}</button>
        <h2>{t('History')}</h2>
        {conversations.length ? conversations.map(chat => <button key={chat.id} disabled={busy}
          className={id === chat.id ? 'list-button selected' : 'list-button'}
          onClick={() => void open(chat.id)}>{chat.title}</button>) : <p className="muted">No conversations yet.</p>}
        {id && <button className="button danger" disabled={busy} onClick={() => void remove()}>Delete conversation</button>}
      </aside>
      <section className="card chat">
        {status?.provider_notice && <p className="notice">Online chat is unavailable. You can still ask about health references, look up medicines and review reports.</p>}
        <div className="thread" aria-label={t('Conversation')}>
          {messages.length === 0 && <div className="chat-empty"><div className="square-icon"><WorkspaceIcon name="sparkles" /></div>
            <h2>{t('What would you like to know?')}</h2>
            <div className="suggestions">
              {account.role === 'doctor' && <button className="chip" onClick={() => suggest('Summarize my patient chart')}>Summarize a shared chart</button>}
              {account.role === 'admin' && <button className="chip" onClick={() => suggest('Show system status')}>System status</button>}
              <button className="chip" onClick={() => suggest('What is hypertension?')}>Ask about a condition</button>
              <button className="chip" onClick={() => suggest('Look up the medicine ')}>{t('Look up a medicine')}</button>
              {mayAttach && <button className="chip" disabled={busy} onClick={() => fileInput.current?.click()}>Review a document</button>}
              {account.role === 'patient' && <button className="chip" onClick={() => suggest('Show my family profiles')}>Family profiles</button>}
            </div>
            {notices?.some(row => !row.read) && <button className="chip" onClick={() => suggest('Show my notifications')}>Unread notifications</button>}
          </div>}
          {messages.map((message, index) => <AssistantMessage key={index} message={message} busy={busy} interact={interact} />)}
          {permission && <section className="bubble assistant online-permission">
            <p>Allow online assistance for general questions in this conversation? Reports and saved health records stay on this device.</p>
            <div className="actions">
              <button ref={lastButton} className="button secondary compact" type="button" onClick={() => {
                setOnline(true); void send({ ...permission, online: true })
              }}>Allow online assistance</button>
              <button className="button secondary compact" type="button" onClick={() => {
                setPermission(undefined); composer.current?.focus()
              }}>Keep this question here</button>
            </div>
          </section>}
          {progress && <p role="status" className="chat-progress"><span />{progress}</p>}
          <div ref={bottom} />
        </div>
        {error && <p role="alert" className="error composer-error">{error}</p>}
        <form className="composer" onSubmit={submit}>
          {files.length > 0 && <ul className="composer-files" aria-label="Attachments">
            {files.map((file,index) => <FilePreview key={file.name + index} file={file} remove={busy ? undefined : () => {
              setFiles(current => current.filter((_, item) => item !== index)); setRetry(undefined); setError('')
            }} />)}
          </ul>}
          <div className="composer-row">
            {mayAttach && <>
              <input hidden ref={fileInput} multiple type="file" accept=".pdf,.png,.jpg,.jpeg"
                onChange={event => { queue(event.target.files); event.target.value = '' }} />
              <button type="button" className="button secondary composer-icon" disabled={busy}
                aria-label="Attach files" title="Attach files" onClick={() => fileInput.current?.click()}><WorkspaceIcon name="attach" /></button>
            </>}
            <textarea ref={composer} maxLength={1800} aria-label={t('Message')} placeholder="Ask a question or describe what you need"
              rows={1} value={text} readOnly={busy} onChange={event => draft(event.target.value)}
              onKeyDown={event => {
                if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault()
                  if (!busy) event.currentTarget.form?.requestSubmit()
                }
              }} />
            {busy && progress ? <button className="button secondary composer-icon" type="button" aria-label="Stop generation"
              title="Stop generation" onClick={() => sending.current?.abort()}><WorkspaceIcon name="stop" /></button> :
              <button className={retry ? 'button retry-button' : 'button composer-icon'} type="submit"
                aria-label={retry ? 'Retry' : t('Send')} title={retry ? 'Retry' : t('Send')}
                disabled={busy || Boolean(permission) || (!text.trim() && !files.length)}>
                {retry ? 'Retry' : <WorkspaceIcon name="send" />}
              </button>}
          </div>
        </form>
      </section>
    </div>
  </section>
}
