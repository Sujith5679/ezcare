import { useState, type FormEvent } from 'react'
import { safeLink } from '../services/api'
import { useLanguage } from '../services/Language'

export type ChatField = {
  name: string
  label: string
  kind: 'text' | 'textarea' | 'select' | 'checkboxes' | 'number' | 'datetime'
  initial: string | string[]
  options: { value: string; label: string }[]
  required: boolean
}

export type ChatAction = {
  id: string
  label: string
  fields: ChatField[]
  confirmation: boolean
}

export type ChatCard = {
  title: string
  text: string
  type: 'card' | 'table' | 'trend' | 'form' | 'diagram'
  columns: string[]
  rows: (string | number | null)[][]
  actions: ChatAction[]
  href?: string
}

export type Values = Record<string, string | string[]>
export type Interact = (action: ChatAction, event: 'select' | 'confirm' | 'cancel', values?: Values) => Promise<boolean>

function cardLink(href: string) {
  const originalReport = /^\/api\/(?:care\/[a-f0-9]{32}\/)?reports\/[a-f0-9]{32}\/original$/
  if (/^#[a-z][a-z-]*(?:\?[\w%&=:-]+)?$/.test(href) || originalReport.test(href) ||
      /^\/api\/admin\/documents\/[a-f0-9]{32}$/.test(href)) return href
  return safeLink(href)
}

function Field({ field }: { field: ChatField }) {
  const { t } = useLanguage()
  const options = field.options
  if (field.kind === 'checkboxes') {
    const selected = Array.isArray(field.initial) ? field.initial : []
    return <fieldset><legend>{t(field.label)}</legend>{options.map(option => <label key={option.value} className="check">
      <input type="checkbox" name={field.name} value={option.value} defaultChecked={selected.includes(option.value)} />{t(option.label)}</label>)}</fieldset>
  }
  const initial = typeof field.initial === 'string' ? field.initial : ''
  return <label>{t(field.label)}
    {field.kind === 'select' ? <select name={field.name} required={field.required} defaultValue={initial}>
      <option value="">{t('Select an option')}</option>{options.map(option => <option key={option.value} value={option.value}>{t(option.label)}</option>)}
    </select> : field.kind === 'textarea' ? <textarea name={field.name} required={field.required} defaultValue={initial} maxLength={2500} /> :
      <input name={field.name} type={field.kind === 'datetime' ? 'datetime-local' : field.kind} required={field.required}
        maxLength={2500} defaultValue={initial} min={field.name === 'severity' ? 0 : undefined} max={field.name === 'severity' ? 10 : undefined} />}
  </label>
}

function ActionControl({ action, busy, interact }: { action: ChatAction; busy: boolean; interact: Interact }) {
  const { t } = useLanguage()
  const [closed, setClosed] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [working, setWorking] = useState(false)
  async function send(event: 'select' | 'confirm' | 'cancel', values?: Values) {
    setWorking(true)
    try {
      if (await interact(action, event, values)) setClosed(true)
    } finally { setWorking(false) }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const values: Values = {}
    for (const field of action.fields) {
      if (field.kind === 'checkboxes') values[field.name] = data.getAll(field.name).map(String)
      else {
        const value = String(data.get(field.name) ?? '')
        if (value || field.name.includes('.')) values[field.name] = field.kind === 'datetime' ? new Date(value).toISOString() : value
      }
    }
    void send('select', values)
  }
  if (closed) return null
  if (action.confirmation) return <div className="actions">
    <button type="button" className="button" disabled={busy || working} onClick={() => void send('confirm')}>{t('Confirm')}</button>
    <button type="button" className="button secondary" disabled={busy || working} onClick={() => void send('cancel')}>{t('Cancel')}</button>
  </div>
  if (!action.fields.length) return <button type="button" className="button secondary" disabled={busy || working} onClick={() => void send('select')}>{t(action.label)}</button>
  return <div className="stack">
    <button type="button" className="button secondary" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>{t(action.label)}</button>
    {expanded && <form className="form" onSubmit={submit}>
      {action.fields.map(field => <Field key={field.name} field={field} />)}
      <button className="button" disabled={busy || working}>{t('Continue')}</button>
    </form>}
  </div>
}

function ValuesTable({ item }: { item: ChatCard }) {
  const { t } = useLanguage()
  const values = item.rows.map(row => row[1]).filter((value): value is number => typeof value === 'number')
  const scale = Math.max(1, ...values)
  return <div className="chat-table-wrap" role="region" aria-label={item.title} tabIndex={item.rows.length ? 0 : undefined}>
    {item.type === 'trend' && values.length > 0 && <div className="chat-trend" aria-hidden="true">
      {values.map((value, index) => <i key={index} style={{height: Math.max(value / scale * 100, 2) + '%'}} />)}
    </div>}
    {item.rows.length > 0 ? <table className="chat-table" aria-label={item.title}>
      <thead><tr>{item.columns.map((label,index) => <th key={index} scope="col">{t(label)}</th>)}</tr></thead>
      <tbody>{item.rows.map((row,index) => <tr key={index}>{row.map((value,column) => <td key={column}>{value ?? '·'}</td>)}</tr>)}</tbody>
    </table> : <p>{t('No saved records are available.')}</p>}
  </div>
}

export function AssistantCards({ items, busy, interact }: { items: ChatCard[]; busy: boolean; interact: Interact }) {
  const { t } = useLanguage()
  return <div className="chat-cards">{items.map((item, index) => {
    const link = item.href && cardLink(item.href)
    return <section key={item.actions[0]?.id ?? item.title + index} className="local-result stack">
      <h3>{t(item.title)}</h3>
      {item.text && <p className="chat-card-text">{t(item.text)}</p>}
      {(item.type === 'table' || item.type === 'trend') && <ValuesTable item={item} />}
      {item.type === 'diagram' && <ol className="education-diagram">
        {item.rows.map((row, index) => <li key={index}>{row[0]}</li>)}
      </ol>}
      {item.actions.map(action => <ActionControl key={action.id} action={action} busy={busy} interact={interact} />)}
      {link && <a href={link} className="text-link">{link.startsWith('/api/') ? t('Download original') : t('Open details')}</a>}
    </section>
  })}</div>
}
