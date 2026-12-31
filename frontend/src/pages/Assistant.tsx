import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { DirectoryCards } from '../components/Directory'
import { WorkspaceIcon } from '../components/Icon'
import { api, cancelUpload, chatStream, errorText, safeLink, uploadWithProgress, type Account, type Conversation, type Message, type Status } from '../services/api'
import { useLanguage } from '../services/Language'
import { useLoad } from './WorkspaceSupport'
import { AssistantCards, type Interact } from './AssistantCards'
import { ChatProse } from './ChatProse'
import { spokenLanguage, useDictation, usePlayback } from '../services/voice'

function AssistantMessage({ message, busy, interact, edit, regenerate, copy, play }: {
  message: Message; busy: boolean; interact: Interact; edit?: () => void; regenerate?: () => void; copy?: () => void; play?: () => void
}) {
  const { t } = useLanguage()
  return <article className={`bubble ${message.role} ${message.kind === 'emergency' ? 'urgent' : ''}`}>
    <div className="bubble-author">{t(message.role === 'user' ? 'You' : 'EzCare assistant')}</div>
    {message.fallback === 'primary_unavailable' && <small>{t('Online assistance was unavailable. This reply was generated on this device.')}</small>}
    {message.role === 'assistant' ? <ChatProse text={message.text} /> : <p>{message.text}</p>}
    {message.source_claims?.length ? <section className="local-result"><h3>{t('From the health references')}</h3>
      {message.source_claims.map((claim,index) => {
        const source=message.citations?.[claim.citation]
        return source ? <blockquote key={index}>{claim.text} <a href={safeLink(source.url)} target="_blank" rel="noreferrer">{source.title}</a></blockquote> : null
      })}</section> : null}
    {message.card_version === 1 && message.cards?.length ? <AssistantCards items={message.cards} busy={busy} interact={interact} /> : null}
    {message.citations?.length ? <section className="cited"><h3>{t(message.kind === 'literature' ? 'Live publications' : 'Sources')}</h3>{message.citations.map(citation => <details key={citation.url + citation.locator}>
      <summary>{citation.title}</summary><p>{citation.excerpt}</p>
      <small>{citation.locator}{citation.published_on ? ` · ${citation.published_on}` : ''}{citation.revised_on ? ` · revised ${citation.revised_on}` :
        citation.published_on ? ` · published ${citation.published_on}` : ''} · {citation.attribution}</small>
      <div className="text-links"><a href={safeLink(citation.url)} target="_blank" rel="noreferrer">Original source</a>
        {citation.license_url && <a href={safeLink(citation.license_url)} target="_blank" rel="noreferrer">Licence</a>}</div>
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
    {(edit || regenerate || copy || play) && <div className="text-links">
      {edit && <button type="button" className="text-link" disabled={busy} onClick={edit}>{t('Edit and resend')}</button>}
      {regenerate && <button type="button" className="text-link" disabled={busy} onClick={regenerate}>{t('Regenerate')}</button>}
      {copy && <button type="button" className="text-link" onClick={copy}>{t('Copy response')}</button>}
      {play && <button type="button" className="text-link" onClick={play}>{t('Play response')}</button>}
    </div>}
  </article>
}

type Submission = {
  text: string
  files: File[]
  batch: string
  conversation?: string
  regenerate?: boolean
  dictated?: boolean
}

const ACTIVITIES: Record<string, string> = {
  references: 'Searching health references…', literature: 'Searching public medical literature…',
  discovery: 'Looking up healthcare providers…', local_model: 'Generating a reply on this device…',
  online_model: 'Requesting online assistance…', tools: 'Checking the requested workspace information…',
  planning: 'Identifying the requested actions…', finalizing: 'Preparing the checked reply…',
}
const editable = (message: Message) =>
  message.role === 'user' && !message.text.includes('\n') &&
  !['Local workspace request', 'Review these documents'].includes(message.text)
type TurnResult = {
  conversation?: string
  assistant?: Message
  failed_attachments?: { index: number; message: string }[]
}
const MIB = 1024 * 1024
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
  const [query, setQuery] = useState('')
  const [renaming, setRenaming] = useState(false)
  const [renameText, setRenameText] = useState('')
  const [feedback, setFeedback] = useState('')
  const [text, setText] = useState(initialPrompt)
  const [files, setFiles] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [progress, setProgress] = useState('')
  const [error, setError] = useState('')
  const [retry, setRetry] = useState<Submission>()
  const [dictated, setDictated] = useState(false)
  const dictation = useDictation(account.authenticated)
  const playback = usePlayback()
  const { value: notices, refresh: refreshNotices } = useLoad<{id:string;body:string;read:number}[]>(
    account.authenticated ? '/workspace/notifications' : undefined,
  )
  const fileInput = useRef<HTMLInputElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const sending = useRef<AbortController | null>(null)
  const uploadBatch = useRef<string | null>(null)
  const bottom = useRef<HTMLDivElement>(null)
  const mayAttach = account.role !== 'admin'

  async function history(signal?: AbortSignal) {
    setConversations(await api<Conversation[]>('/conversations', { signal }))
  }
  function stopSending() {
    if (uploadBatch.current) cancelUpload(uploadBatch.current)
    sending.current?.abort()
  }
  useEffect(() => {
    const cancel = new AbortController()
    async function init() {
      if (!account.authenticated) await api('/guest', { method: 'POST', signal: cancel.signal })
      await history(cancel.signal)
    }
    void init().catch(failure => { if (!cancel.signal.aborted) setError(errorText(failure)) })
    return () => { cancel.abort(); stopSending() }
  }, [account.authenticated])
  useLayoutEffect(() => {
    if (!composer.current) return
    composer.current.style.height = 'auto'
    composer.current.style.height = Math.min(composer.current.scrollHeight + 2, 148) + 'px'
  }, [text])
  useEffect(() => {
    if (!account.authenticated) return
    function check() { if (!document.hidden) refreshNotices() }
    const timer = window.setInterval(check, 25_000)
    document.addEventListener('visibilitychange', check)
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', check) }
  }, [account.authenticated, refreshNotices])
  useEffect(() => {
    if (messages.length || progress) bottom.current?.scrollIntoView({
      block: 'nearest',
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
    })
  }, [messages, progress])

  function clearDraft(next = '') {
    setText(next); setFiles([]); setRetry(undefined); setDictated(false); dictation.cancel(); playback.stop()
  }
  async function open(conversation: string) {
    setBusy(true); setError('')
    try {
      setMessages(await api<Message[]>('/conversations/' + conversation))
      setId(conversation); setRenaming(false); clearDraft()
    } catch (failure) { setError(errorText(failure)) }
    finally { setBusy(false) }
  }
  function reset() {
    setId(undefined); setMessages([]); setError(''); setRenaming(false); clearDraft()
  }
  async function rename(event: FormEvent) {
    event.preventDefault()
    if (!id || !renameText.trim()) return
    setBusy(true); setError('')
    try {
      const result = await api<{ title: string }>('/conversations/' + id, {
        method: 'PATCH', body: JSON.stringify({ title: renameText }),
      })
      setConversations(current => current.map(chat => chat.id === id ? { ...chat, title: result.title } : chat))
      setRenaming(false)
    } catch (failure) { setError(errorText(failure)) }
    finally { setBusy(false) }
  }
  async function copyReply(message: Message) {
    try {
      await navigator.clipboard.writeText(message.text)
      setFeedback('Response copied.')
    } catch { setFeedback('Could not copy the response.') }
  }
  async function remove() {
    if (!id || !window.confirm(t('Delete this conversation?'))) return
    try { await api('/conversations/' + id, { method: 'DELETE' }); reset(); await history() }
    catch (failure) { setError(errorText(failure)) }
  }
  function draft(value: string) {
    setText(value); setRetry(undefined); setError('')
  }
  function queue(incoming: FileList | null) {
    if (!incoming) return
    const next = [...files, ...incoming]
    const limits = status?.report_limits ?? { files: 3, file_bytes: 25 * MIB, batch_bytes: 50 * MIB }
    if (next.length > limits.files || next.some(file => file.size > limits.file_bytes)
        || next.reduce((sum, file) => sum + file.size, 0) > limits.batch_bytes) {
      setError(`Attach up to ${limits.files} files, ${limits.file_bytes / MIB} MiB each and ${limits.batch_bytes / MIB} MiB total.`)
      return
    }
    if (next.some(file => !file.size ||
      (!FILE_TYPES.has(file.type) && !/\.(pdf|png|jpe?g)$/i.test(file.name)))) {
      setError('Choose a PDF, PNG or JPEG file that contains data.')
      return
    }
    setFiles(next); setRetry(undefined); setError('')
  }
  function suggest(question: string) {
    draft(question)
    composer.current?.focus()
  }
  async function send(job: Submission) {
    if (busy || sending.current) return
    const controller = new AbortController()
    sending.current = controller
    uploadBatch.current = job.files.length ? job.batch : null
    setBusy(true); setError(''); setFeedback(''); setRetry(undefined)
    setProgress(job.files.length ? 'Sending attachments…' : 'Preparing a reply…')
    let polling: number | undefined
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
          setProgress(job.files.length === 1 ? 'Extracting text on this device…' : 'Extracting text from your documents…')
          polling = window.setInterval(() => {
            void api<{ file?: number; files?: number; phase?: string; page?: number; pages?: number }>(
              '/conversations/attachment-progress/' + job.batch, { signal: controller.signal },
            ).then(event => {
              if (sending.current === controller && event.file && event.page) {
                const phase = event.phase === 'ocr' ? 'Recovered scanned page' : 'Checked page'
                setProgress(`File ${event.file} of ${event.files ?? 1}. ${phase} ${event.page} of ${event.pages ?? event.page}.`)
              }
            }).catch(() => {})
          }, 800)
        })
      } else {
        result = await chatStream<TurnResult>(
          { conversation: job.conversation, text: job.text, language, regenerate: job.regenerate, local_only: job.dictated },
          controller.signal, stage => { if (ACTIVITIES[stage]) setProgress(ACTIVITIES[stage]) },
        )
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
          { role: 'user', text: question, kind: job.dictated ? 'dictated' : undefined }, reply,
        ])
        setText(remaining.length ? job.text : '')
        setFiles(remaining)
        if (!remaining.length) setDictated(false)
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
      if (polling !== undefined) window.clearInterval(polling)
      sending.current = null; uploadBatch.current = null; setBusy(false); setProgress('')
    }
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    if (dictation.active || (!text.trim() && !files.length)) return
    void send(retry ?? {
      conversation: id, text: text.trim(), files, dictated, batch: crypto.randomUUID().replaceAll('-', ''),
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
      refreshNotices()
      return true
    } catch (failure) { setError(errorText(failure)); return false }
    finally { setBusy(false) }
  }

  const title = account.role === 'doctor' ? 'Clinical assistant' : account.role === 'admin' ? 'Administration assistant' : 'Health assistant'
  const filtered = conversations.filter(chat => chat.title.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()))
  const lastPrompt = messages.filter(message => message.role === 'user').at(-1)
  const unread = notices?.filter(notice => !notice.read).slice(0, 3) ?? []
  return <section className="assistant-page">
    <header className="page-heading"><div><h1>{t(title)}</h1>
      {account.role === 'guest' && <p>{t('Ask without an account. Guest conversations are temporary.')}</p>}</div>
      <a href="#chat-privacy">{t('Chat privacy')}</a>
    </header>
    <div className="chat-layout">
      <aside className="card chat-history">
        <button className="button secondary" disabled={busy} onClick={reset}><WorkspaceIcon name="message" /> {t('New conversation')}</button>
        <h2>{t('History')}</h2>
        {conversations.length > 0 && <input type="search" aria-label={t('Search conversations')}
          placeholder={t('Search conversations')} value={query} onChange={event => setQuery(event.target.value)} />}
        {filtered.length ? filtered.map(chat => <button key={chat.id} disabled={busy}
          className={id === chat.id ? 'list-button selected' : 'list-button'}
          onClick={() => void open(chat.id)}>{chat.title}</button>) :
          <p className="muted">{conversations.length ? t('No matching conversations.') : t('No conversations yet.')}</p>}
        {id && (renaming ? <form className="stack" onSubmit={rename}>
          <label>{t('Conversation title')}<input maxLength={96} value={renameText}
            onChange={event => setRenameText(event.target.value)} required /></label>
          <button className="button secondary" disabled={busy}>{t('Save title')}</button>
          <button className="text-link" type="button" onClick={() => setRenaming(false)}>{t('Cancel')}</button>
        </form> : <button className="button secondary" disabled={busy} onClick={() => {
          setRenameText(conversations.find(chat => chat.id === id)?.title ?? ''); setRenaming(true)
        }}>{t('Rename conversation')}</button>)}
        {id && <button className="button danger" disabled={busy} onClick={() => void remove()}>{t('Delete conversation')}</button>}
      </aside>
      <section className="card chat">
        {status?.provider_notice && <p className="notice">Online chat is unavailable. You can still ask about health references, look up medicines and review reports.</p>}
        {unread.length > 0 && <details className="chat-notices">
          <summary>{t('Unread notifications')}</summary>
          <ul>{unread.map(notice => <li key={notice.id}>{notice.body}</li>)}</ul>
          <button className="text-link" type="button" onClick={() => suggest('Show my notifications')}>{t('Review in chat')}</button>
        </details>}
        <div className="thread" role="log" aria-label={t('Conversation')} aria-relevant="additions">
          {messages.length === 0 && <div className="chat-empty"><div className="square-icon"><WorkspaceIcon name="sparkles" /></div>
            <h2>{t('What would you like to know?')}</h2>
            <div className="suggestions">
              {account.role === 'doctor' && <button className="chip" onClick={() => suggest('Summarize my patient chart')}>{t('Summarize a shared chart')}</button>}
              {account.role === 'admin' && <button className="chip" onClick={() => suggest('Show system status')}>{t('System status')}</button>}
              <button className="chip" onClick={() => suggest('What is hypertension?')}>{t('Ask about a condition')}</button>
              <button className="chip" onClick={() => suggest('Look up the medicine ')}>{t('Look up a medicine')}</button>
              {mayAttach && <button className="chip" disabled={busy} onClick={() => fileInput.current?.click()}>{t('Review a document')}</button>}
              {account.role === 'patient' && <button className="chip" onClick={() => suggest('Show my family profiles')}>{t('Family profiles')}</button>}
            </div>
          </div>}
          {messages.map((message, index) => <AssistantMessage key={index} message={message} busy={busy} interact={interact}
            edit={editable(message) ? () => { setFiles([]); setDictated(message.kind === 'dictated'); suggest(message.text) } : undefined}
            copy={message.role === 'assistant' ? () => void copyReply(message) : undefined}
            play={message.role === 'assistant' ? () => {
              void playback.play(message.text, spokenLanguage(message.text, language))
            } : undefined}
            regenerate={index === messages.length - 1 && id && lastPrompt && editable(lastPrompt) && lastPrompt.kind !== 'dictated' &&
              ['model', 'evidence'].includes(message.kind ?? '') ? () => void send({
                conversation: id, text: lastPrompt.text, files: [], regenerate: true, batch: crypto.randomUUID().replaceAll('-', ''),
              }) : undefined} />)}
          {feedback && <p role="status">{t(feedback)}</p>}
          {playback.notice && <p role="status">{t(playback.notice)}</p>}
          {playback.reading && <div className="text-links">
            <button type="button" className="text-link" onClick={playback.togglePause}>{t(playback.paused ? 'Resume playback' : 'Pause playback')}</button>
            <button type="button" className="text-link" onClick={playback.stop}>{t('Stop playback')}</button>
          </div>}
          <div ref={bottom} />
        </div>
        {progress && <p role="status" className="chat-progress"><span aria-hidden="true" />{t(progress)}</p>}
        {error && <p role="alert" className="error composer-error">{t(error)}</p>}
        {dictation.notice && <p role="status">{t(dictation.notice)}</p>}
        {dictation.phase !== 'idle' && <p role="status">{t({
          starting: 'Preparing the local microphone…',
          listening: 'Listening on this device…',
          transcribing: 'Transcribing on this device…',
        }[dictation.phase])}</p>}
        <form className="composer" onSubmit={submit}>
          {files.length > 0 && <ul className="composer-files" aria-label={t('Attachments')}>
            {files.map((file,index) => <FilePreview key={file.name + index} file={file} remove={busy ? undefined : () => {
              setFiles(current => current.filter((_, item) => item !== index)); setRetry(undefined); setError('')
            }} />)}
          </ul>}
          <div className="composer-row">
            {mayAttach && <>
              <input hidden ref={fileInput} multiple type="file" accept=".pdf,.png,.jpg,.jpeg"
                onChange={event => { queue(event.target.files); event.target.value = '' }} />
              <button type="button" className="button secondary composer-icon" disabled={busy}
                aria-label={t('Attach files')} title={t('Attach files')} onClick={() => fileInput.current?.click()}><WorkspaceIcon name="attach" /></button>
            </>}
            <textarea ref={composer} maxLength={1800} aria-label={t('Message')} placeholder={t('Ask a question or describe what you need')}
              rows={1} value={text} readOnly={busy || dictation.active} onChange={event => draft(event.target.value)}
              onKeyDown={event => {
                if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault()
                  if (!busy) event.currentTarget.form?.requestSubmit()
                }
              }} />
            {dictation.supported && (dictation.active ? <>
              {dictation.phase === 'listening' && <button type="button" className="button secondary"
                onClick={dictation.stop}>{t('Finish dictation')}</button>}
              <button type="button" className="button secondary" onClick={() => {
                dictation.cancel()
                composer.current?.focus()
              }}>{t('Cancel dictation')}</button>
            </> : <button type="button" className="button secondary" disabled={busy} onClick={() =>
                void dictation.record(language, recognized => {
                  setDictated(true); draft([text.trim(), recognized].filter(Boolean).join(' ').slice(0, 1800))
                  composer.current?.focus()
                })
              }>{t('Dictate')}</button>)}
            {busy && progress ? <button className="button secondary composer-icon" type="button" aria-label={t('Stop generation')}
              title={t('Stop generation')} onClick={stopSending}><WorkspaceIcon name="stop" /></button> :
              <button className={retry ? 'button retry-button' : 'button composer-icon'} type="submit"
                aria-label={retry ? t('Retry') : t('Send')} title={retry ? t('Retry') : t('Send')}
                disabled={busy || dictation.active || (!text.trim() && !files.length)}>
                {retry ? t('Retry') : <WorkspaceIcon name="send" />}
              </button>}
          </div>
        </form>
        <details className="voice-preferences">
          <summary>{t('Voice preferences')}</summary>
          <label>{t('Playback speed')}<select value={playback.rate} disabled={playback.reading}
            onChange={event => playback.setRate(Number(event.target.value))}>
            <option value={0.8}>0.8×</option><option value={1}>1×</option><option value={1.2}>1.2×</option>
          </select></label>
        </details>
      </section>
    </div>
  </section>
}
