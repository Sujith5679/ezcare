import { useEffect, useState } from 'react'
import { api, errorText } from '../services/api'
import { ActionStatus, LoadError, dateLabel, iso, jsonRequest, useAction, useLoad, type Chart } from './WorkspaceSupport'

export function MeasurementFields({initial}: {initial?:{kind:string;value:string;unit:string;observed:number;note:string}} = {}) {
  const date = initial ? new Date(initial.observed*1000) : undefined
  const observed = date ? new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16) : undefined
  return <>
    <label>Measurement<select name="kind" defaultValue={initial?.kind}><option value="weight">Weight</option><option value="systolic_pressure">Systolic blood pressure</option>
      <option value="diastolic_pressure">Diastolic blood pressure</option><option value="pulse">Pulse</option><option value="temperature">Temperature</option>
      <option value="glucose">Glucose</option><option value="sleep">Sleep</option><option value="symptom">Symptom rating</option>
      <option value="adherence">Medication adherence</option><option value="other">Other measurement</option></select></label>
    <label>Value<input name="value" inputMode="decimal" required pattern="[0-9]+(\.[0-9]+)?" defaultValue={initial?.value}/></label>
    <label>Unit as measured<input name="unit" required maxLength={100} defaultValue={initial?.unit}/></label>
    <label>Date and time<input name="observed" type="datetime-local" required defaultValue={observed}/></label>
    <label>Notes<textarea name="note" maxLength={400} defaultValue={initial?.note}/></label>
  </>
}

export function measurementData(data: FormData) {
  return { kind: data.get('kind'), value: data.get('value'), unit: data.get('unit'), observed: iso(data, 'observed'), note: data.get('note') }
}

export function GuestTracking() {
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const path = '/workspace/guest-tracking'
  useEffect(() => {
    const controller = new AbortController()
    void api('/guest', { method: 'POST', signal: controller.signal }).then(() => setReady(true), failure => {
      if (!controller.signal.aborted) setError(errorText(failure))
    })
    return () => controller.abort()
  }, [])
  const found = useLoad<NonNullable<Chart['tracking']>>(ready ? path : undefined)
  const state = useAction(found.refresh)
  return <section className="stack"><header className="page-heading"><div><h1>Health tracking</h1>
    <p>Guest measurements stay on this device for this session. They do not transfer to a new account.</p></div></header>
    <LoadError message={error || found.error} />
    <div className="workspace-grid">
      <form className="card form" onSubmit={event => {
        event.preventDefault()
        const form = event.currentTarget
        const data = new FormData(form)
        void state.act(() => api(path, jsonRequest('POST', measurementData(data))), 'Measurement saved for this session.')
          .then(saved => { if (saved) form.reset() })
      }}><h2>Log a measurement</h2><MeasurementFields /><button className="button" disabled={!ready || state.busy}>Save measurement</button>
        <ActionStatus state={state} /></form>
      <section className="card stack"><h2>Recent measurements</h2>
        {!found.value && !found.error && <p role="status">Loading measurements…</p>}
        {found.value?.length === 0 && <p className="muted">No measurements yet.</p>}
        {found.value?.map(item => <article className="care-row section-heading" key={item.id}>
          <div><strong>{item.kind.replaceAll('_', ' ')} · {item.value} {item.unit}</strong><small>{dateLabel(item.observed)}</small>
            {item.note && <p>{item.note}</p>}</div>
          <button className="button secondary compact" disabled={state.busy} onClick={() => {
            if (window.confirm('Remove this measurement?')) void state.act(() => api(`${path}/${item.id}`, { method: 'DELETE' }))
          }}>Remove</button>
        </article>)}</section>
    </div></section>
}
