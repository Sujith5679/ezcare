import type { ChatCard } from '../pages/AssistantCards'

export type Account = {
  authenticated: boolean
  role: 'guest' | 'patient' | 'doctor' | 'admin'
  name: string
  email: string | null
  demo: boolean
}
export type Status = { provider: 'groq' | 'ollama'; model: string; provider_notice: string | null; native_tools: boolean
  report_limits?: { file_bytes: number; batch_bytes: number; files: number; pages: number } }
export type Citation = { title: string; url: string; excerpt: string; locator: string; attribution: string
  license_url?: string; kind?: string; published_on?: string | null; revised_on?: string | null }
export type Place = { key: string; title: string }
export type Options = { places: Place[]; specialties: string[] }
export type Listing = {
  id: string; name: string; kind: string; address: string | null; distance_km: number | null
  phone: string | null; website: string | null; map_url: string | null; directions_url: string | null
  opening_hours?: string | null; consultation_fee_inr?: number | null
  specialties: string[]
  sources: { id: string; url: string; attribution: string; retrieved_at: number; source_updated_at?: string | null }[]
}
export type Directory = {
  mode: string; listings: Listing[]; official: Listing[]; official_mode: string | null
  links: { title: string; url: string }[]
  area?: string; radius_km?: number; notice?: string
}
export type Located = { text: string; page: number; line: number; start: number; end: number; confidence: number | null
  continuations?: Located[] }
export type FieldName = 'test_name' | 'value' | 'unit' | 'reference_range' | 'report_flag'
export type Finding = Record<FieldName, Located | null> & { uncertainty: string[]; method?: Located | null
  panel?: Located | null; comparison?: string }
export type RecordItem = { title: string; note: string }
export type LocalCard = {
  label: string; notice?: string; action?: string
  items?: { id?: string; title?: string; note?: string; name?: string; email?: string; demo?: boolean
    findings?: Finding[]; corrections?: Record<string, string>; pages?: { number: number; method: string; text: string }[] }[]
}
export type Message = {
  card_version?: number; cards?: ChatCard[]
  fallback?: 'primary_unavailable'
  clear_workspace?: boolean
  source_claims?: { text: string; citation: number }[]
  role: 'user' | 'assistant'; text: string; kind?: string; provider?: string; model?: string
  tool_calls?: string[]; citations?: Citation[]; directories?: Directory[]; local?: LocalCard[]
  terminology?: { title: string; version: string; kind: string; source: string; license?: string
    alias?: string | null; ambiguous?: boolean
    candidates: { code: string; name: string; type?: string; brand?: string | null; printed_composition?: string }[] }[]
}
export type Conversation = { id: string; title: string; updated: number }
export type ReportSummary = { id: string; label: string; saved: boolean; created: number }
export type Report = ReportSummary & {
  manual_review_needed?: boolean
  review_limit?: string | null
  findings: Finding[]; corrections: Record<string, string>; dates?: Located[]
  prescription_entries?: { medicine: Located | null; strength: Located | null; requires_confirmation: boolean; engine_score: number | null }[]
  pages: {
    number: number; method: string; confidence: number | null; confidence_source: string
    status?: 'complete' | 'partial' | 'unreadable' | 'not_processed'
    lines: { text: string }[]; review_notes?: string[]; alternate_lines?: string[]
  }[]
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (typeof options.body === 'string') headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch('/api' + path, { credentials: 'same-origin', ...options, headers })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new Error('Could not reach EzCare. Check that the local server is running.')
  }
  if (response.status === 204) return undefined as T
  const body = await response.json().catch(() => ({}))
  if (path === '/conversations/message' && response.status === 503) {
    throw new Error('I couldn’t connect to chat. Try again, or ask for a local health reference.')
  }
  if (!response.ok) throw responseError(body)
  return body as T
}

export async function chatStream<T>(data: object, signal: AbortSignal, progress: (stage: string) => void): Promise<T> {
  const response = await fetch('/api/conversations/message', {
    method: 'POST', credentials: 'same-origin', signal,
    headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson' }, body: JSON.stringify(data),
  })
  if (!response.ok) throw responseError(await response.json().catch(() => null))
  if (!response.headers.get('content-type')?.includes('application/x-ndjson')) return await response.json() as T
  if (!response.body) throw new Error('The response ended early. Try again.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let pending = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) throw new Error('The response ended early. Try again.')
      const lines = (pending + value).split('\n')
      pending = lines.pop() ?? ''
      if (pending.length > 512_000) throw new Error('The response exceeded its size limit.')
      for (const line of lines) {
        if (!line) continue
        if (line.length > 512_000) throw new Error('The response exceeded its size limit.')
        const event = JSON.parse(line) as { activity?: string; result?: T; error?: string; status?: number }
        if (event.error) throw new Error(event.error)
        if (event.result) return event.result
        if (typeof event.activity === 'string') progress(event.activity)
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

function responseError(body: { detail?: string | { msg?: string }[] } | null) {
  const detail = body?.detail
  const validation = Array.isArray(detail) ? detail.map(item => item.msg).filter(Boolean).join(' ') : ''
  return new Error(typeof detail === 'string' ? detail : validation || 'The request could not be completed.')
}

export function cancelUpload(batch: string) {
  void api('/conversations/attachment-progress/' + batch, { method: 'DELETE', keepalive: true }).catch(() => {})
}

export function uploadWithProgress<T>(path: string, body: FormData, signal: AbortSignal, uploaded: () => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    const abort = () => request.abort()
    if (signal.aborted) {
      reject(new DOMException('Request stopped.', 'AbortError'))
      return
    }
    request.open('POST', '/api' + path)
    request.responseType = 'json'
    request.upload.addEventListener('load', uploaded, { once: true })
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) resolve(request.response as T)
      else reject(responseError(request.response))
    }
    request.onerror = () => reject(new Error('Could not reach EzCare. Check that the local server is running.'))
    request.onabort = () => reject(new DOMException('Request stopped.', 'AbortError'))
    request.onloadend = () => signal.removeEventListener('abort', abort)
    signal.addEventListener('abort', abort, { once: true })
    request.send(body)
  })
}

export function errorText(error: unknown) {
  return error instanceof Error ? error.message : 'The request could not be completed.'
}

export function safeLink(value: string | null) {
  if (!value) return undefined
  try {
    const link = new URL(value)
    if (['https:', 'http:'].includes(link.protocol) && !link.username && !link.password) return link.href
  } catch { return undefined }
  return undefined
}
