import { useEffect, useRef, useState, type FormEvent } from 'react'
import { WorkspaceIcon } from '../components/Icon'
import { api, cancelUpload, errorText, type FieldName, type Located, type Report, type ReportSummary } from '../services/api'
import { useLanguage } from '../services/Language'

const fields: [FieldName, string][] = [
  ['test_name', 'Test'], ['value', 'Value'], ['unit', 'Unit'], ['reference_range', 'Report range'], ['report_flag', 'Flag'],
]
const literal = (part?: Located | null) => part ? [part.text, ...(part.continuations ?? []).map(line => line.text)].join('\n') : ''

export function Reports({ temporary = false, profile, reportId }: { temporary?: boolean; profile?: string; reportId?: string }) {
  const {language,t} = useLanguage()
  const [list, setList] = useState<ReportSummary[]>([])
  const [selected, setSelected] = useState<Report>()
  const [edits, setEdits] = useState<Record<string, string>>({})
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [progress, setProgress] = useState('')
  const index = '/reports' + (profile ? `?profile=${encodeURIComponent(profile)}` : '')
  const uploadRequest = useRef<{ controller: AbortController; batch: string } | null>(null)
  function stopExtraction() {
    const active = uploadRequest.current
    if (!active) return
    cancelUpload(active.batch)
    active.controller.abort()
  }
  useEffect(() => stopExtraction, [])
  function updateField(key: string, value: string, original: string) {
    setEdits(current => {
      const updated = { ...current }
      if (value === original) delete updated[key]
      else updated[key] = value
      return updated
    })
    setConfirmed(false)
  }
  async function load() {
    if (temporary) await api('/guest', { method: 'POST' })
    setList(await api<ReportSummary[]>(index))
  }
  useEffect(() => {
    async function open() {
      await load()
      if (reportId) await select(reportId)
    }
    void open().catch(failure => setError(errorText(failure)))
  }, [index, temporary, reportId])
  function show(report: Report) { setSelected(report); setEdits(report.corrections); setConfirmed(false) }
  async function select(id: string) {
    setBusy(true); setError(''); setNotice('')
    try { show(await api<Report>('/reports/' + id)) } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const body = new FormData(form)
    const query = new URLSearchParams({language:String(body.get('language') || language)})
    if (profile) query.set('profile',profile)
    body.delete('language')
    setBusy(true); setError(''); setNotice('')
    const controller = new AbortController()
    const batch = crypto.randomUUID().replaceAll('-', '')
    uploadRequest.current = { controller, batch }
    query.set('batch', batch)
    setProgress('Waiting for local extraction…')
    const timer = window.setInterval(() => {
      void api<{ page?: number; pages?: number; phase?: string }>(
        '/conversations/attachment-progress/' + batch, { signal: controller.signal }
      ).then(event => {
        if (event.page && uploadRequest.current?.batch === batch) {
          setProgress(`${event.phase === 'ocr' ? 'Read scanned page' : 'Checked page'} ${event.page} of ${event.pages}.`)
        }
      }).catch(() => {})
    }, 800)
    try {
      if (temporary) await api('/guest', { method: 'POST' })
      show(await api<Report>('/reports?'+query, { method: 'POST', body, signal: controller.signal }))
      form.reset()
      await load()
    } catch (failure) { setError(controller.signal.aborted ? 'Extraction cancelled.' : errorText(failure)) }
    finally { window.clearInterval(timer); uploadRequest.current = null; setProgress(''); setBusy(false) }
  }
  async function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selected) return
    setBusy(true); setError(''); setNotice('')
    try {
      const { manual_transcription, ...corrections } = edits
      show(await api<Report>('/reports/' + selected.id, { method: 'PUT', body: JSON.stringify({ corrections, manual_transcription, confirmed }) }))
      setNotice(temporary ? 'Corrections saved for this guest session.' : 'Reviewed transcription saved.')
      await load()
    } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  async function remove(id: string) {
    if (!window.confirm('Delete this report and its saved transcription?')) return
    setBusy(true); setError(''); setNotice('')
    try {
      await api('/reports/' + id, { method: 'DELETE' })
      setSelected(undefined)
      await load()
    } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  return <section>
    <header className="page-heading"><div><h1>{t('Medical records')}</h1>
      <p>{temporary ? 'Review a temporary report.' : 'Upload, review and keep your reports together.'} PDF, PNG or JPEG. Default limit 25 MiB per file and 50 pages per PDF.</p></div></header>
    {error && <p className="error" role="alert">{error} <a href="#dashboard">Patient dashboard</a></p>}
    {notice && <p role="status" className="notice">{t(notice)}</p>}
    {progress && <p role="status">{progress}</p>}
    <div className="report-layout">
      <aside className="stack">
        <form className="card form" onSubmit={upload}>
          <div className="square-icon"><WorkspaceIcon name="attach" /></div>
          <h2>{t('Upload report')}</h2>
          <label>{t('Printed report file')}<input name="file" type="file" accept=".pdf,.png,.jpg,.jpeg" required /></label>
          <label>{t('Language')}<select name="language" key={language} defaultValue={language}>
            <option value="en" lang="en">English</option>
            <option value="hi">{t('Hindi and English')}</option>
            <option value="ta">{t('Tamil and English')}</option>
          </select></label>
          <p className="muted">{temporary ? 'Guest files expire after one hour or when the guest session ends.' :
            'Handwriting is unverified. Files awaiting review expire after 24 hours.'}</p>
          <button className="button" disabled={busy}>{busy ? t('Loading…') : t('Extract text')}</button>
          {busy && uploadRequest.current && <button type="button" className="button secondary"
            onClick={stopExtraction}>Cancel extraction</button>}
        </form>
        <div className="card"><h2>{t('Your reports')}</h2>
          {!list.length && <p className="muted">{t('No reports uploaded yet.')}</p>}
          {list.map(report => <button className="list-button" disabled={busy} key={report.id} onClick={() => void select(report.id)}>
            <WorkspaceIcon name="file" /><span>{report.label}<small>{t(temporary ? 'Temporary' : report.saved ? 'Reviewed' : 'Awaiting review')}</small></span>
          </button>)}
        </div>
      </aside>
      <section className="card">
        {!selected ? <><h2>{t('Transcription')}</h2><p className="muted">Select a report or extract a new one to review its values and source text.</p></> : <>
          <div className="section-heading"><h2>{selected.label}</h2><a href={`/api/reports/${selected.id}/original`}>{t('Download original')}</a></div>
          <p className="muted">Compare the values with your original copy. Engine scores estimate text recognition quality.</p>
          {selected.review_limit && <p role="status">{selected.review_limit}</p>}
          {selected.pages.some(page => page.status && page.status !== 'complete') &&
            <p role="status">Some pages need review. Check the page notes and the original file.</p>}
          {selected.dates && selected.dates.length > 0 && <details><summary>Reported dates and source locations</summary>
            <div className="stack">{selected.dates.map((date, index) => <label key={date.page + '.' + date.line}>
              Date from page {date.page}, line {date.line + 1}
              <input value={edits[`date.${index}`] ?? date.text} maxLength={180}
                onChange={event => updateField(`date.${index}`, event.target.value, date.text)} />
              <small>Original · {date.text}</small></label>)}</div>
          </details>}
          {selected.prescription_entries && selected.prescription_entries.length > 0 && <details>
            <summary>Literal printed prescription fields</summary><div className="stack">{selected.prescription_entries.map((entry, index) =>
              <fieldset key={index}><legend>Printed entry {index + 1}</legend>
                {(['medicine', 'strength'] as const).map(key => <label key={key}>{key === 'medicine' ? 'Medicine name' : 'Printed strength'}
                  <input value={edits[`rx.${index}.${key}`] ?? entry[key]?.text ?? ''} maxLength={180}
                    onChange={event => updateField(`rx.${index}.${key}`, event.target.value, entry[key]?.text || '')} />
                  <small>{entry[key] ? `Original · ${entry[key]?.text} · Page ${entry[key]?.page}, line ${(entry[key]?.line ?? 0) + 1}` : 'Unreadable or absent'}</small>
                </label>)}
                {entry.requires_confirmation && <small>Check the transcription against the original.</small>}
              </fieldset>)}</div>
          </details>}
          <form className="form" onSubmit={review}>
            {selected.findings.map((finding, index) => <fieldset key={index}>
              <legend>{literal(finding.test_name) || `Field set ${index + 1}`}</legend>
              {(finding.panel || finding.method) && <p className="muted">
                {finding.panel && `Panel · ${finding.panel.text} (page ${finding.panel.page}, line ${finding.panel.line + 1})`}
                {finding.method && ` Method · ${finding.method.text} (page ${finding.method.page}, line ${finding.method.line + 1})`}
              </p>}
              <div className="field-grid">{fields.map(([key, title]) => {
                const field = finding[key]
                const editKey = `${index}.${key}`
                const original = literal(field)
                const props = { value: edits[editKey] ?? original, maxLength: 180,
                  onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
                    updateField(editKey, event.target.value, original) }
                return <label key={key}>{t(title)}
                  {key === 'reference_range' || field?.continuations?.length ? <textarea {...props} /> : <input {...props} />}
                  <small>{field ? `Original · ${original} · page ${field.page}, line ${field.line + 1}${field.confidence == null ? '' : ` · ${Math.round(field.confidence * 100)}% score`}` : 'Not extracted'}</small></label>
              })}</div>
              {finding.comparison && finding.comparison !== 'not_compared' &&
                <small>Arithmetic against the printed range · {finding.comparison.replaceAll('_', ' ')}</small>}
              {finding.uncertainty.map(text => <small key={text}>{text}</small>)}
            </fieldset>)}
            {!selected.findings.length && <p>No recognized table fields. Review the full text below.</p>}
            <div className="stack">{selected.pages.map(page => <details key={page.number} open={selected.findings.length === 0}>
              <summary>Page {page.number} · {page.method.replaceAll('_', ' ')}{page.confidence === null ? '' : ` · ${Math.round(page.confidence * 100)}% score`}</summary>
              {page.review_notes?.map(note => <p className="notice" key={note}>{note}</p>)}
              <pre>{page.lines.map(line => line.text).join('\n')}</pre>
              {page.alternate_lines?.length ? <details><summary>{t('Alternative OCR transcription')}</summary><pre>{page.alternate_lines.join('\n')}</pre></details> : null}
            </details>)}</div>
            <label>{t('Manual transcription from the original')}
              <textarea maxLength={2400} required={selected.manual_review_needed} value={edits.manual_transcription || ''}
                onChange={event => { setEdits(current => ({...current,manual_transcription:event.target.value}));setConfirmed(false) }} />
              {selected.manual_review_needed && <small>{t('No readable OCR text was found. Enter only what you can read in the original.')}</small>}
            </label>
            <label className="check"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} /> {t('I reviewed this transcription against the original.')}</label>
            <div className="actions"><button className="button" disabled={!confirmed || busy}>{t(temporary ? 'Save temporary corrections' : 'Save reviewed report')}</button>
              <button className="button danger" type="button" disabled={busy} onClick={() => void remove(selected.id)}>{t('Delete report')}</button></div>
          </form>
        </>}
      </section>
    </div>
  </section>
}
