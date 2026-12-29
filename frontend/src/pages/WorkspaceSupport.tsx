import { useCallback, useEffect, useState } from 'react'
import { api, errorText, type RecordItem } from '../services/api'

export type ProfileOption = { id: string; name: string; relationship: string; owned: boolean; permission?: string }
export type Doctor = { id: string; name: string; specialty: string; qualification: string; affiliation: string; preferences: string; status: string }
export type Professional = {
  name: string; qualification: string; specialty: string; registration: string; authority: string
  affiliation: string; preferences: string; status: string; revision: number; review_note: string
  location: string; languages: string; bio: string; experience: number | null; fee: number | null; listed: boolean
}
export type Visit = { id: string; care: string; slot: string; status: string; starts: number; ends: number; mode: string; patient: string; doctor: string }
export type Overview = { role: 'patient' | 'doctor'; profiles?: ProfileOption[]; professional?: Professional; consent?: boolean; visits: Visit[] }
export type HealthView = {
  profile: ProfileOption & { year_of_birth: number | null; allergies: string; preferred_doctor: string | null;
    surgical_history: string; family_history: string; emergency_contact: string }
  owned: boolean; permission: string | null; grants: { email: string; permission: string }[]
  chart: Chart
}
export type Chart = {
  history?: (RecordItem & { id: string })[]; medication?: (RecordItem & { id: string })[]
  reports?: { id: string; label: string; created: number }[]
  tracking?: { id: string; kind: string; value: string; unit: string; note: string; observed: number }[]
  intake?: { id: string; description: string; duration: string; severity: number; urgent: number; answers?:Record<string,string> }[]
  allergies?: string; year_of_birth?: number | null; surgical_history?:string; family_history?:string
}
export const patientPages = [
  ['health-profile', 'Health profile'], ['medications', 'Medications'], ['my-doctors', 'My doctors'],
  ['appointments', 'Appointments'], ['symptoms', 'Symptom intake'], ['tracking', 'Health tracking'],
  ['care-plans', 'Care plans and reminders'], ['family', 'Family members'], ['timeline','Health timeline'], ['notifications', 'Notifications'], ['settings', 'Settings & privacy'],
]
export const doctorPages = [
  ['patients', 'Assigned patients'], ['consultations', 'Consultations'], ['appointments', 'Appointments'],
  ['patient-timelines', 'Patient timelines'], ['shared-reports', 'Medical records'],
  ['availability', 'Availability'], ['clinical-drafts', 'Clinical drafts'], ['care-plans', 'Care plans and follow-ups'],
  ['notifications', 'Notifications'], ['professional', 'Professional profile'], ['settings', 'Settings & privacy'],
]
export const dateLabel = (seconds: number) => new Date(seconds * 1000).toLocaleString()
export const iso = (data: FormData, key: string) => new Date(String(data.get(key))).toISOString()
export const jsonRequest = (method: string, payload?: object): RequestInit =>
  ({ method, ...(payload ? { body: JSON.stringify(payload) } : {}) })
export const confirmation = { confirmed: true }

export function LoadError({ message }: { message: string }) {
  return message ? <p className="error" role="alert">{message}</p> : null
}

export function useLoad<T>(url?: string) {
  const [response, setResponse] = useState<{ url: string; value: T }>()
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const refresh = useCallback(() => setRevision(current => current + 1), [])
  useEffect(() => {
    setError('')
    if (!url) return
    const controller = new AbortController()
    void api<T>(url, { signal: controller.signal }).then(value => {
      if (!controller.signal.aborted) setResponse({ url, value })
    }).catch(failure => {
      if (!controller.signal.aborted) setError(errorText(failure))
    })
    return () => controller.abort()
  }, [url, revision])
  return { value: response?.url === url && response ? response.value : undefined,
    error, refresh }
}

export function useAction(refresh: () => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  async function act(work: () => Promise<unknown>, success = 'Saved.') {
    if (busy) return false
    setBusy(true); setError(''); setNotice('')
    try { await work(); refresh(); setNotice(success); return true }
    catch (failure) { setError(errorText(failure)); return false }
    finally { setBusy(false) }
  }
  return { act, busy, error, notice }
}

export function ActionStatus({ state }: { state: { error: string; notice: string } }) {
  return <><LoadError message={state.error} />{state.notice && <p className="notice" role="status">{state.notice}</p>}</>
}

export function ChartView({ chart }: { chart: Chart }) {
  return <div className="stack chart-content">
    {typeof chart.allergies === 'string' && <p><strong>Reported allergies</strong> {chart.allergies || 'No entries recorded.'}</p>}
    {chart.year_of_birth != null && <p><strong>Year of birth</strong> {chart.year_of_birth}</p>}
    {chart.surgical_history && <p><strong>Surgical history</strong> {chart.surgical_history}</p>}
    {chart.family_history && <p><strong>Family medical history</strong> {chart.family_history}</p>}
    {chart.history && <><h3>Medical history</h3>{chart.history.length ? <ul className="plain-list">{chart.history.map(item =>
      <li key={item.id}><strong>{item.title}</strong><p>{item.note}</p></li>)}</ul> : <p>No history entries.</p>}</>}
    {chart.medication && <><h3>Existing medications</h3>{chart.medication.length ? <ul className="plain-list">{chart.medication.map(item =>
      <li key={item.id}><strong>{item.title}</strong><p>{item.note}</p></li>)}</ul> : <p>No medications recorded.</p>}</>}
    {chart.tracking && <><h3>Measurements</h3>{chart.tracking.length ? <ul className="plain-list">{chart.tracking.map(item =>
      <li key={item.id}>{item.kind.replaceAll('_', ' ')} · {item.value} {item.unit} · {dateLabel(item.observed)}{item.note && <p>{item.note}</p>}</li>)}</ul> : <p>No measurements yet.</p>}</>}
    {chart.intake && <><h3>Symptom intake</h3>{chart.intake.length ? <ul className="plain-list">{chart.intake.map(item =>
      <li key={item.id}><p>{item.description}</p><small>{item.duration} · Severity {item.severity}/10{item.urgent ? ' · Emergency guidance displayed' : ''}</small>
        {Object.entries(item.answers || {}).map(([key,value])=><p key={key}><strong>{key.replaceAll('_',' ')}:</strong> {value}</p>)}</li>)}</ul> : <p>No symptom intake entries.</p>}</>}
  </div>
}

