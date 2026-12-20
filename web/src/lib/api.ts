export interface Evidence { field: string; page: number; quote: string }
export interface Arm { name: string; role: string; intervention: string }
export interface Overview {
  title: string
  protocol_number: string | null
  sponsor: string | null
  phase: string
  indication: string
  design: { randomized: boolean | null; blinding: string; control: string | null; summary: string }
  arms: Arm[]
  planned_enrollment: number | null
  primary_endpoints: string[]
  secondary_endpoints: string[]
  treatment_duration: string | null
  evidence: Evidence[]
}
export interface Rule { parameter: string; operator: string; value: number; value_max: number | null; unit: string | null }
export interface Criterion { number: string; text: string; category: string; rule: Rule | null; page: number }
export interface Eligibility { inclusion: Criterion[]; exclusion: Criterion[]; min_age_years: number | null; max_age_years: number | null; sex: string }
export interface Visit { id: string; label: string; period: string; day: number | null; week: number | null; window_minus_days: number | null; window_plus_days: number | null; page: number }
export interface Procedure { name: string; category: string; visit_ids: string[]; footnote: string | null }
export interface Soa { visits: Visit[]; procedures: Procedure[]; notes: string[]; pages: number[] }
export interface Issue { level: 'error' | 'warning' | 'info'; area: string; message: string }
export type ReviewState = 'accepted' | 'edited' | 'flagged'
export interface Review { items: Record<string, { state: ReviewState; value?: string }>; saved_at?: string }

export interface Study {
  id: string
  file: string
  pages: number
  overview: Overview
  eligibility: Eligibility
  soa: Soa
  issues: Issue[]
  meta: { seconds: number; cost_usd: number; model: string }
  registry_url?: string
  uploaded?: boolean
  review?: Review
}

export interface StudyRow {
  id: string
  title: string | null
  sponsor: string | null
  phase: string | null
  indication: string | null
  pages: number
  visits: number
  procedures: number
  criteria: number
  issues: number
  registry: string | null
}

export interface RegistryField { key: string; label: string; extracted: unknown; registry: unknown; status: 'match' | 'differs' | 'info'; note: string | null }
export interface RegistryCheck {
  available: boolean
  url?: string
  summary?: { fields_agree: number; fields_compared: number; criteria_matched: number; criteria: number; registry_bullets_missed: number }
  fields?: RegistryField[]
  criteria?: Record<string, { matched: boolean; registry: string | null }>
  missed?: { kind: 'inclusion' | 'exclusion'; text: string }[]
}

export interface EvalSummary {
  available: boolean
  studies?: number
  metrics?: Record<string, number>
  avg_cost_usd?: number
  avg_seconds?: number
  rows?: { id: string; title: string; scores: Record<string, number | null>; detail: Record<string, unknown>; cost_usd: number; seconds: number }[]
}

/**
 * The online demo is a static snapshot: the same pages, reading JSON files exported
 * from the API (scripts/export_static.py). Reviews are kept in the browser.
 */
export const STATIC = import.meta.env.VITE_STATIC === '1'

/** FNV-1a over UTF-8, as hex; names the pre-rendered highlight images (same as the export script). */
export function quoteKey(quote: string): string {
  let h = 0x811c9dc5
  for (const b of new TextEncoder().encode(quote)) h = Math.imul(h ^ b, 0x01000193) >>> 0
  return h.toString(16).padStart(8, '0')
}

const reviewKey = (id: string) => `p2s-review-${id}`

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(STATIC ? `/data${path}.json` : `/api${path}`, init)
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail ?? `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

export const api = {
  studies: () => req<StudyRow[]>('/studies'),
  study: async (id: string) => {
    const study = await req<Study>(`/studies/${id}`)
    const saved = STATIC ? localStorage.getItem(reviewKey(id)) : null
    return saved ? { ...study, review: JSON.parse(saved) as Review } : study
  },
  registry: (id: string) => req<RegistryCheck>(`/studies/${id}/registry`).catch((): RegistryCheck => ({ available: false })),
  config: () => req<{ uploads_enabled: boolean; upload_max_mb: number; upload_max_pages: number }>('/config'),
  evals: () => req<EvalSummary>('/eval'),
  job: (id: string) => req<{ status: 'running' | 'done' | 'failed'; steps: string[]; error: string | null }>(`/jobs/${id}`),
  saveReview: async (id: string, review: Review) => {
    if (!STATIC) return put(id, review)
    localStorage.setItem(reviewKey(id), JSON.stringify(review))
    return { saved: true }
  },
  exportUrl: (id: string, kind: 'json' | 'csv' | 'usdm') => {
    const file = { json: 'export.json', csv: 'soa.csv', usdm: 'usdm.json' }[kind]
    return STATIC ? `/data/studies/${id}/${file}` : `/api/studies/${id}/${file}`
  },
  upload: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return req<{ id: string }>('/upload', { method: 'POST', body: fd })
  },
  pageUrl: (id: string, page: number, quote?: string) =>
    STATIC
      ? `/data/pages/${id}/${page}${quote ? `-${quoteKey(quote)}` : ''}.jpg`
      : `/api/studies/${id}/pages/${page}.png${quote ? `?q=${encodeURIComponent(quote)}` : ''}`,
}

function put(id: string, review: Review) {
  return req<{ saved: boolean }>(`/studies/${id}/review`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(review) })
}
