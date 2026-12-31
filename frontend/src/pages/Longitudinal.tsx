import { useState } from 'react'
import { api } from '../services/api'
import { useLanguage } from '../services/Language'
import { dateLabel, iso, jsonRequest, confirmation, LoadError, ActionStatus, useAction, useLoad } from './WorkspaceSupport'

export type TimelineEvent = { id:string; title:string; text:string; category:string; timestamp:number|null; origin:string; source:string
  state?: string; note_category?: string | null }
export type CareTask = {id:string; title:string; kind:string; due:number; outcome:string|null; reported:number|null}

export function TimelineEntries({ entries }: {entries:TimelineEvent[]}) {
  const [filter,setFilter] = useState('')
  const categories = [...new Set(entries.map(item=>item.category))]
  return <div className="stack">
    <label>Filter timeline<select value={filter} onChange={event=>setFilter(event.target.value)}>
      <option value="">All categories</option>{categories.map(category=><option key={category}>{category}</option>)}</select></label>
    {!entries.length && <p>No entries for this profile.</p>}
    {entries.filter(item=>!filter || item.category===filter).map(item=><article className="care-row" key={item.source+'-'+item.id}>
      <strong>{item.title.replaceAll('_',' ')}</strong>
      <small>{item.origin.replaceAll('_',' ')} · {item.state?.replaceAll('_',' ') || 'unspecified'} · {item.timestamp ? dateLabel(item.timestamp) : 'Original date unavailable'}</small>
      {item.text && <p>{item.text}</p>}
    </article>)}
  </div>
}

export function PatientTimeline({ base, owned }: {base:string; owned:boolean}) {
  const {t} = useLanguage()
  const source = useLoad<TimelineEvent[]>(base+'/timeline')
  const action = useAction(source.refresh)
  const [editing,setEditing] = useState('')
  const notes = source.value?.filter(item=>item.source==='memory_note') || []
  const selected = notes.find(item => item.id === editing)
  return <div className="workspace-grid">
    <section className="card stack"><h2>{t('Health timeline')}</h2><LoadError message={source.error} />
      {!source.value && !source.error && <p role="status">{t('Loading…')}</p>}
      {source.value && <TimelineEntries entries={source.value} />}
    </section>
    {owned && <section className="card stack"><h2>Personal notes and data</h2><ActionStatus state={action} />
      <form className="form" onSubmit={event=>{
        event.preventDefault()
        const form=event.currentTarget
        const data=Object.fromEntries(new FormData(form))
        void action.act(()=>api(base+'/timeline/notes'+(editing?'/'+editing:''),jsonRequest(editing?'PUT':'POST',data)), 'Note saved.')
          .then(ok=>{if(ok){setEditing('');form.reset()}})
      }}><label>{editing ? 'Correct personal note' : 'Add a personal note'}<textarea key={editing} name="body" required maxLength={1200}
        defaultValue={selected?.text || ''} /></label>
        <div className="form-grid" key={editing || 'new-note'}>
          <label>Category<select name="category" defaultValue={selected?.note_category || 'observation'}>
            <option value="observation">Observation</option><option value="condition">Condition</option>
            <option value="allergy">Allergy</option><option value="medication">Medication</option>
            <option value="symptom">Symptom</option>
          </select></label>
          <label>Status<select name="state" defaultValue={selected?.state || 'unspecified'}>
            <option value="unspecified">Unspecified</option><option value="current">Current</option>
            <option value="historical">Historical</option><option value="resolved">Resolved</option>
            <option value="unconfirmed">Unconfirmed</option>
          </select></label>
        </div>
        <div className="actions"><button className="button" disabled={action.busy}>Save note</button>
          {editing && <button type="button" className="button secondary" onClick={()=>setEditing('')}>Cancel edit</button>}</div>
      </form>
      {notes.map(item=><article className="care-row" key={item.id}>
        <small>{item.note_category || 'observation'} · {item.state || 'unspecified'} · patient-reported</small><p>{item.text}</p>
        <div className="actions"><button className="button secondary compact" onClick={()=>setEditing(item.id)}>Edit note</button>
          <button className="button danger compact" onClick={()=>{
            if(window.confirm('Delete this personal note?'))void action.act(()=>api(base+'/timeline/notes/'+item.id,{method:'DELETE'}),'Note deleted.')
          }}>Delete note</button></div></article>)}
      <a href={'/api'+base+'/export'}>Export this profile as JSON</a>
      <small>The export includes transcriptions. Original files can be downloaded from Medical records.</small>
      <details><summary>Erase profile health data</summary><form className="form" onSubmit={event=>{
        event.preventDefault();const form=event.currentTarget
        if(window.confirm('Erase the records and consultations for this profile and revoke its sharing?')) void action.act(
          ()=>api(base+'/data',jsonRequest('DELETE',{...confirmation,password:new FormData(form).get('password')})),
          'This profile’s health data was erased.').then(ok=>{if(ok)form.reset()})
      }}><label>Current password<input type="password" name="password" required autoComplete="current-password" /></label>
        <button className="button danger" disabled={action.busy}>Erase health data</button>
      </form></details>
    </section>}
  </div>
}

export function CareTasks({base}:{base:string}) {
  const source = useLoad<CareTask[]>(base+'/tasks')
  const schedules = useLoad<{id:string;title:string;next_due:number}[]>(base+'/recurring')
  const action = useAction(() => { source.refresh(); schedules.refresh() })
  return <div className="stack"><h3>Goals, schedules and check-ins</h3><LoadError message={source.error} /><ActionStatus state={action} />
    {source.value?.length===0 && <p>No scheduled care tasks.</p>}
    {source.value?.map(item=><article key={item.id} className="care-row"><strong>{item.title}</strong>
      <small>{item.kind.replaceAll('_',' ')} · {dateLabel(item.due)} · {item.outcome || 'Scheduled'}</small>
      <div className="actions">{(['done','missed','worse'] as const).filter(outcome=>outcome!==item.outcome).map(outcome=>
        <button className="button secondary compact" key={outcome} disabled={action.busy} onClick={()=>{
          if(window.confirm('Record this outcome for the care task?')) void action.act(()=>api(base+'/tasks/'+item.id+'/outcome',
            jsonRequest('PUT',{...confirmation,outcome})),outcome==='worse' ? 'Outcome recorded. Contact a clinician or call 112 in an emergency.' : 'Outcome recorded.')
        }}>{outcome==='done' ? 'Mark done' : outcome==='missed' ? 'Mark missed' : 'Report feeling worse'}</button>)}</div>
    </article>)}
    {source.value && <form className="form" onSubmit={event=>{
      event.preventDefault()
      const form=event.currentTarget,data=new FormData(form)
      void action.act(()=>api(base+'/tasks',jsonRequest('POST',{title:data.get('title'),kind:data.get('kind'),due:iso(data,'due'),repeat:data.get('repeat')})),
                      'Care task scheduled.').then(ok=>{if(ok)form.reset()})
    }}><label>Task type<select name="kind"><option value="goal">Care plan goal</option><option value="check_in">Check-in</option>
      <option value="medication">Reminder for an existing medicine schedule</option><option value="follow_up">Follow-up</option></select></label>
      <label>Task or goal<input name="title" required maxLength={100} /></label>
      <label>Due date<input name="due" required type="datetime-local" /></label>
      <label>Repeat<select name="repeat"><option value="once">Once</option><option value="daily">Daily</option>
        <option value="weekly">Weekly</option></select></label>
      <button className="button" disabled={action.busy}>Schedule care task</button>
    </form>}
    <LoadError message={schedules.error} />
    {schedules.value?.map(item=><article className="care-row" key={item.id}>
      <strong>{item.title}</strong><p>Next occurrence {dateLabel(item.next_due)}</p>
      <button className="button secondary compact" disabled={action.busy} onClick={() => {
        if (window.confirm('Stop future occurrences of this task?')) void action.act(() => api(
          base + '/recurring/' + item.id + '/cancel', jsonRequest('PUT', confirmation)), 'Recurring schedule stopped.')
      }}>Stop future occurrences</button>
    </article>)}
  </div>
}

export function Trends({ entries }: {entries:{kind:string;unit:string;value:string;observed:number}[]}) {
  const [choice,setChoice] = useState('')
  const groups = [...new Set(entries.map(entry=>entry.kind+'\0'+entry.unit))]
  const group = choice || groups[0]
  if (!group) return null
  const rows = entries.filter(entry=>entry.kind+'\0'+entry.unit===group).sort((a,b)=>a.observed-b.observed)
  const values = rows.map(row=>Number(row.value)), min=Math.min(...values), max=Math.max(...values)
  const span = max-min || 1
  const points = values.map((value,i)=>`${12+276*i/Math.max(values.length-1,1)},${84-64*(value-min)/span}`).join(' ')
  return <div className="stack"><h3>Recent trends</h3>
    <label>Measurement and unit<select value={group} onChange={event=>setChoice(event.target.value)}>
      {groups.map(key=><option key={key} value={key}>{key.replaceAll('_',' ').replace('\0',' · ')}</option>)}</select></label>
    {rows.length>1 && <svg viewBox="0 0 300 100" className="trend-chart" role="img"
      aria-label={`Trend across ${rows.length} readings, from ${rows[0].value} to ${rows.at(-1)?.value} ${rows[0].unit}`}>
      <polyline points={points} fill="none" stroke="currentColor" strokeWidth="3" />
    </svg>}
    {rows.length>0 && <p>{rows.length} readings · {min}–{max} {rows[0].unit} · Latest {rows.at(-1)?.value}</p>}
  </div>
}
