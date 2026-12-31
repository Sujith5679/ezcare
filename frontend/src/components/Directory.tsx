import { WorkspaceIcon } from './Icon'
import { safeLink, type Directory, type Listing } from '../services/api'

function Rows({ rows }: { rows: Listing[] }) {
  return <div className="listing-grid">{rows.map(row => <article className="card listing" key={row.id}>
    <div className="listing-kind"><WorkspaceIcon name="pin" /> {row.kind === 'doctor' ? 'Mapped practice' : row.kind}
      {row.distance_km != null && <span>{row.distance_km} km</span>}</div>
    <h3>{row.name}</h3>
    <p>{row.address || 'Address unavailable'}</p>
    {row.specialties.length > 0 && <p className="muted">{row.specialties.join(', ').replaceAll('_', ' ')}</p>}
    {row.phone && <p>{/^[+\d() .-]{7,24}$/.test(row.phone) ?
      <a href={'tel:' + row.phone.replace(/[^+\d]/g, '')}>{row.phone}</a> : row.phone}</p>}
    {row.opening_hours && <p>Listed hours · {row.opening_hours}</p>}
    {row.consultation_fee_inr != null && <p>Listed fee · ₹{row.consultation_fee_inr}</p>}
    <div className="text-links">
      {row.map_url && <a href={safeLink(row.map_url)} target="_blank" rel="noreferrer">Map</a>}
      {row.directions_url && <a href={safeLink(row.directions_url)} target="_blank" rel="noreferrer">Directions</a>}
      {row.website && <a href={safeLink(row.website)} target="_blank" rel="noreferrer">Listed website</a>}
      {row.sources.map(source => <a key={source.id} href={safeLink(source.url)} target="_blank" rel="noreferrer">Source</a>)}
    </div>
    {row.sources[0] && <small>{row.sources[0].attribution} · {new Date(row.sources[0].retrieved_at * 1000).toLocaleDateString()}</small>}
  </article>)}</div>
}

export function DirectoryCards({ result }: { result: Directory }) {
  const caption: Record<string, string> = {
    live_openstreetmap: 'OpenStreetMap live lookup',
    recent_openstreetmap: 'Recent OpenStreetMap results',
    cached_openstreetmap: 'Cached India OpenStreetMap directory',
    unavailable: 'Map directory unavailable',
  }
  return <section className="directory-results">
    <h3>{caption[result.mode] || 'Map directory'}</h3>
    {result.area && <p>{result.area} · {result.radius_km} km</p>}
    {result.notice && <p role="status">{result.notice}</p>}
    {result.listings.length ? <Rows rows={result.listings} /> : <p>No mapped listings matched these filters.</p>}
    {result.official.length > 0 && <>
      <h3>{result.official_mode === 'live_official' ? 'Live institutional directory' :
        result.official_mode === 'recent_official' ? 'Recent institutional directory results' : 'Cached institutional directory'}</h3>
      <p className="muted">These entries have no mapped distance. Verify availability and contact details with the source.</p>
      <Rows rows={result.official} />
    </>}
    {result.links.map(link => <p key={link.url}><a href={safeLink(link.url)} target="_blank" rel="noreferrer">{link.title}</a></p>)}
    <small>Distances are straight-line estimates. OpenStreetMap practice listings have unverified credentials. <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap attribution and ODbL</a></small>
  </section>
}
