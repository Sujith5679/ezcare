import { useEffect, useState, type FormEvent } from 'react'
import { DirectoryCards } from '../components/Directory'
import { WorkspaceIcon } from '../components/Icon'
import { api, errorText, type Directory, type Options } from '../services/api'
import { useLanguage } from '../services/Language'

export function Discovery() {
  const {t} = useLanguage()
  const [options, setOptions] = useState<Options>()
  const [result, setResult] = useState<Directory>()
  const [coordinates, setCoordinates] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { void api<Options>('/discovery/options').then(setOptions).catch(failure => setError(errorText(failure))) }, [])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    setError(''); setBusy(true); setResult(undefined)
    try {
      setResult(await api<Directory>('/discovery', { method: 'POST', body: JSON.stringify({
        place: coordinates ? null : values.get('place'),
        latitude: coordinates ? Number(values.get('latitude')) : null,
        longitude: coordinates ? Number(values.get('longitude')) : null,
        radius_km: Number(values.get('radius')),
        kinds: values.get('kind') === 'all' ? ['hospital', 'clinic', 'doctor'] : [values.get('kind')],
        specialty: values.get('specialty') || null,
        directory_query: String(values.get('name') || '').trim() || null,
        live: !coordinates && values.has('live'),
      }) }))
    } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  return <section>
    <header className="page-heading"><div><p className="eyebrow">India directory</p><h1>{t('Find care')}</h1><p>Search for hospitals, clinics and mapped doctor practices.</p></div>
      <a className="button secondary" href="#discovery?view=registered">{t('Registered EzCare doctors')}</a></header>
    <form className="card form" onSubmit={submit}>
      <div className="form-grid">
        {coordinates ? <>
          <label>Latitude<input name="latitude" type="number" min="6" max="38" step="any" required /></label>
          <label>Longitude<input name="longitude" type="number" min="68" max="98" step="any" required /></label>
        </> : <label>Public city centre<select name="place">
          {options?.places.map(place => <option key={place.key} value={place.key}>{place.title}</option>)}
        </select></label>}
        <label>Listing type<select name="kind"><option value="all">All healthcare listings</option><option value="hospital">Hospitals</option><option value="clinic">Clinics</option><option value="doctor">Doctor practices</option></select></label>
        <label>Specialty<select name="specialty"><option value="">Any specialty</option>{options?.specialties.map(specialty => <option key={specialty} value={specialty}>{specialty.replaceAll('_', ' ')}</option>)}</select></label>
        <label>Radius (km)<input name="radius" type="number" required min="0.5" max="20" step=".5" defaultValue="5" /></label>
        <label>Name or address contains<input name="name" maxLength={80} placeholder="Optional" /></label>
      </div>
      <label className="check"><input type="checkbox" checked={coordinates} onChange={event => setCoordinates(event.target.checked)} /> Use coordinates with the local map directory</label>
      {!coordinates && <label className="check"><input type="checkbox" name="live" defaultChecked /> Try a live lookup using the public city centre</label>}
      <button className="button" disabled={busy || !options}><WorkspaceIcon name="search" />{busy ? 'Searching…' : 'Search directory'}</button>
    </form>
    {error && <p className="error" role="alert">{error}</p>}
    {result && <DirectoryCards result={result} />}
  </section>
}
