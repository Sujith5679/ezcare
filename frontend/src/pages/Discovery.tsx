import { useEffect, useState, type FormEvent } from 'react'
import { DirectoryCards } from '../components/Directory'
import { WorkspaceIcon } from '../components/Icon'
import { api, errorText, type Directory, type Options } from '../services/api'
import { useLanguage } from '../services/Language'

export function Discovery() {
  const {t} = useLanguage()
  const [options, setOptions] = useState<Options>()
  const [result, setResult] = useState<Directory>()
  const [location, setLocation] = useState<{ latitude: number; longitude: number }>()
  const [locating, setLocating] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { void api<Options>('/discovery/options').then(setOptions).catch(failure => setError(errorText(failure))) }, [])
  function useLocation() {
    if (!navigator.geolocation) { setError('Device location is unavailable. Enter a public locality.'); return }
    setLocating(true); setError('')
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      setLocation({ latitude: coords.latitude, longitude: coords.longitude }); setLocating(false)
    }, () => {
      setError('Location permission or signal is unavailable. Enter a public locality instead.'); setLocating(false)
    }, { timeout: 8000, maximumAge: 0 })
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const text = String(values.get('query') ?? '').trim()
    setError(''); setBusy(true); setResult(undefined)
    try {
      const advanced = {
        place: values.get('place'),
        radius_km: Number(values.get('radius')),
        kinds: values.get('kind') === 'all' ? ['hospital', 'clinic', 'doctor'] : [values.get('kind')],
        specialty: values.get('specialty') || null,
        directory_query: String(values.get('name') || '').trim() || null,
        live: values.has('live'),
      }
      const natural = Boolean(text || location)
      const body = natural ? { text: text || 'Find hospitals near me', ...location, radius_km: advanced.radius_km,
        specialty: advanced.specialty, kind: values.get('kind') === 'all' ? null : values.get('kind'),
        directory_query: advanced.directory_query, live: advanced.live }
        : advanced
      setResult(await api<Directory>(natural ? '/discovery/query' : '/discovery', { method: 'POST', body: JSON.stringify(body) }))
    } catch (failure) { setError(errorText(failure)) } finally { setBusy(false) }
  }
  return <section>
    <header className="page-heading"><div><p className="eyebrow">India directory</p><h1>{t('Find care')}</h1><p>Search for hospitals, clinics and mapped doctor practices.</p></div>
      <a className="button secondary" href="#discovery?view=registered">{t('Registered EzCare doctors')}</a></header>
    <form className="card form" onSubmit={submit}>
      <label>Search for care<input type="search" name="query" maxLength={160}
        placeholder="Hospitals near Whitefield, Bengaluru" /></label>
      <div className="actions">
        <button type="button" className="button secondary" disabled={locating || busy}
          onClick={location ? () => setLocation(undefined) : useLocation}>
          {locating ? 'Requesting location…' : location ? 'Clear device location' : 'Use device location'}
        </button>
        {location && <span role="status">Location ready for a local map search.</span>}
      </div>
      <details><summary>Search filters</summary><div className="form-grid">
        <label>Public city centre<select name="place">
          {options?.places.map(place => <option key={place.key} value={place.key}>{place.title}</option>)}
        </select></label>
        <label>Listing type<select name="kind"><option value="all">All healthcare listings</option><option value="hospital">Hospitals</option><option value="clinic">Clinics</option><option value="doctor">Doctor practices</option></select></label>
        <label>Specialty<select name="specialty"><option value="">Any specialty</option>{options?.specialties.map(specialty => <option key={specialty} value={specialty}>{specialty.replaceAll('_', ' ')}</option>)}</select></label>
        <label>Radius (km)<input name="radius" type="number" required min="0.5" max="20" step=".5" defaultValue="5" /></label>
        <label>Name or address contains<input name="name" maxLength={80} placeholder="Optional" /></label>
      </div>
      {!location && <label className="check"><input type="checkbox" name="live" defaultChecked /> Use live lookup for a public city centre when available</label>}
      </details>
      <button className="button" disabled={busy || !options}><WorkspaceIcon name="search" />{busy ? 'Searching…' : 'Search directory'}</button>
    </form>
    {error && <p className="error" role="alert">{error}</p>}
    {result && <DirectoryCards result={result} />}
  </section>
}
