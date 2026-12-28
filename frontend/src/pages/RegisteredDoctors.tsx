import { useState } from 'react'
import type { Account } from '../services/api'
import { useLanguage } from '../services/Language'
import { dateLabel, useLoad, LoadError, type Overview } from './WorkspaceSupport'

type Match = { id:string; name:string; specialty:string; qualification:string; affiliation:string; location:string; languages:string;
  bio:string; experience?:number; fee?:number; preferences:string; status:string; reasons:string[]; next_slot?:number }

export function RegisteredDoctors({account}:{account:Account}) {
  const {t} = useLanguage()
  const workspace = useLoad<Overview>(account.role==='patient' ? '/workspace' : undefined)
  const [search,setSearch] = useState('')
  const [profile,setProfile] = useState('')
  const results = useLoad<Match[]>('/discovery/registered?'+search)
  return <section className="stack">
    <header className="page-heading"><h1>{t('Registered EzCare doctors')}</h1>
      <a href="#discovery">{t('Public directory')}</a></header>
    <form className="card grid-fields" onSubmit={event=>{
      event.preventDefault()
      const form = new FormData(event.currentTarget)
      const params = new URLSearchParams()
      for (const [key,value] of form) if (typeof value==='string' && value) params.set(key,value)
      setSearch(params.toString())
      setProfile(String(form.get('profile') || ''))
    }}>
      <label>{t('Location')}<input name="location" maxLength={100} placeholder="City or locality" /></label>
      <label>{t('Specialty')}<input name="specialty" maxLength={100} /></label>
      <label>{t('Language')}<input name="language" maxLength={40} /></label>
      <label>{t('Maximum listed fee (INR)')}<input type="number" name="max_fee" min="0" max="100000" /></label>
      <label>{t('Consultation mode')}<select name="mode"><option value="">Any</option>
        <option value="in_person">In person</option><option value="phone">Phone</option><option value="video">Video</option></select></label>
      {workspace.value?.consent && <label>{t('Patient profile')}<select name="profile"><option value="">No profile preference</option>
        {workspace.value.profiles?.filter(row=>row.owned).map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>}
      <label className="check"><input type="checkbox" name="available" value="true" /> Upcoming in-app availability</label>
      <button className="button">{t('Search doctors')}</button>
    </form>
    <LoadError message={results.error} />
    {!results.value && !results.error && <p role="status">{t('Loading…')}</p>}
    {results.value?.length===0 && <section className="card"><p>No registered doctors match these filters.</p><a href="#discovery">{t('Public directory')}</a></section>}
    <div className="workspace-grid">{results.value?.map(doctor=><article className="card stack" key={doctor.id}>
      <div><h2>{doctor.name}</h2><p>{doctor.specialty} · {doctor.qualification}</p>
      <small>{doctor.status==='demo' ? 'Sample practitioner · credentials unverified' : 'Professional profile reviewed locally'}</small></div>
      <p>{[doctor.affiliation,doctor.location,doctor.languages].filter(Boolean).join(' · ')}</p>
      {doctor.bio && <p>{doctor.bio}</p>}
      {doctor.experience != null && <p>{doctor.experience} years of reported experience</p>}
      {doctor.fee != null && <p>Listed consultation fee ₹{doctor.fee}</p>}
      {doctor.preferences && <p>{doctor.preferences}</p>}
      <p>{doctor.next_slot ? 'Next in-app slot: '+dateLabel(doctor.next_slot) : 'No published in-app slot'}</p>
      <small>{doctor.reasons.join(' · ')}</small>
      {account.role==='patient' && <a className="button secondary" href={`#my-doctors?doctor=${encodeURIComponent(doctor.id)}&profile=${encodeURIComponent(profile)}`}>{t('Request a consultation')}</a>}
      {account.role==='guest' && <a className="button secondary" href="#login">{t('Sign in')}</a>}
    </article>)}</div>
  </section>
}
