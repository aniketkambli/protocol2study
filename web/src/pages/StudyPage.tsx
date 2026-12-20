import { useEffect, useState, type ReactNode } from 'react'
import { useParams } from 'react-router'
import { api, STATIC, type Criterion, type RegistryCheck, type RegistryField, type Review, type ReviewState, type Study } from '../lib/api'
import { useFetch } from '../lib/useFetch'
import { VisitCalendar } from './VisitCalendar'

type Tab = 'overview' | 'eligibility' | 'schedule' | 'calendar' | 'checks'
interface Target { page: number; quote?: string; label: string }

export default function StudyPage() {
  const { id = '' } = useParams()
  const { data: study, error } = useFetch(() => api.study(id), [id])
  const { data: registry } = useFetch(() => api.registry(id), [id])
  const [tab, setTab] = useState<Tab>('schedule')
  const [target, setTarget] = useState<Target | null>(null)
  const [review, setReview] = useState<Review>({ items: {} })
  const [saved, setSaved] = useState<string | null>(null)

  useEffect(() => {
    if (study?.review) setReview(study.review)
  }, [study])

  if (error) return <main className="mx-auto max-w-[1400px] px-5 py-12 text-err">Couldn't load this study: {error}</main>
  if (!study) return <main className="mx-auto max-w-[1400px] px-5 py-12 text-dim">Loading…</main>

  const keys = allKeys(study)
  const done = keys.filter((k) => review.items[k]).length
  const setItem = (key: string, state: ReviewState | null, value?: string) => {
    setSaved(null)
    setReview((r) => {
      const items = { ...r.items }
      if (state) items[key] = { state, value }
      else delete items[key]
      return { ...r, items }
    })
  }
  const props = { study, review, setItem, open: setTarget, registry: registry ?? { available: false } }
  const problems = study.issues.filter((i) => i.level !== 'info').length

  return (
    <main className="mx-auto max-w-[1400px] px-5 pb-8">
      <section className="py-7">
        <div className="text-[13px] text-dim">
          {study.overview.sponsor} · {study.overview.protocol_number ?? study.id} · {study.pages} pages
          {study.registry_url && <> · <a className="underline hover:text-ink" href={study.registry_url} target="_blank" rel="noopener noreferrer">Registry record</a></>}
        </div>
        <h1 className="mt-1 max-w-[95ch] text-[24px] font-bold leading-snug">{study.overview.title}</h1>
        {registry?.available && registry.summary && <RegistrySummary check={registry} />}
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <div className="h-2 w-40 overflow-hidden rounded-full bg-grid" role="progressbar" aria-valuenow={done} aria-valuemax={keys.length} aria-label="Review progress">
              <div className="h-full bg-ok" style={{ width: `${(done / Math.max(1, keys.length)) * 100}%` }} />
            </div>
            <span className="tabular text-[13.5px] text-ink-2">{done} of {keys.length} reviewed</span>
          </div>
          <button
            onClick={async () => {
              await api.saveReview(study.id, review)
              setSaved(STATIC ? 'Review saved in this browser' : 'Review saved')
            }}
            className="rounded-md bg-teal px-3 py-1.5 text-[13.5px] font-semibold text-white"
          >
            Save review
          </button>
          {saved && <span className="text-[13px] text-ok" role="status">{saved}</span>}
          <span className="ml-auto flex gap-2">
            <a href={api.exportUrl(study.id, 'json')} className="rounded-md border border-grid bg-card px-3 py-1.5 text-[13.5px] hover:border-teal">Export JSON</a>
            <a href={api.exportUrl(study.id, 'csv')} className="rounded-md border border-grid bg-card px-3 py-1.5 text-[13.5px] hover:border-teal">Schedule CSV</a>
            <a href={api.exportUrl(study.id, 'usdm')} download className="rounded-md border border-grid bg-card px-3 py-1.5 text-[13.5px] hover:border-teal" title="CDISC Unified Study Definitions Model (v3.0 structure)">Export USDM</a>
          </span>
        </div>
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_520px]">
        <div className="min-w-0">
          <div role="tablist" aria-label="Sections" className="mb-4 flex gap-1 rounded-lg border border-grid bg-card p-1">
            {(
              [
                ['schedule', `Schedule (${study.soa.visits.length} visits)`],
                ['calendar', 'Visit calendar'],
                ['eligibility', `Eligibility (${study.eligibility.inclusion.length + study.eligibility.exclusion.length})`],
                ['overview', 'Overview'],
                ['checks', `Checks (${problems})`],
              ] as [Tab, string][]
            ).map(([k, label]) => (
              <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)} className={`flex-1 rounded-md px-3 py-1.5 text-[13.5px] ${tab === k ? 'bg-ink font-semibold text-white' : 'text-ink-2 hover:bg-ground'}`}>
                {label}
              </button>
            ))}
          </div>
          {tab === 'overview' && <OverviewTab {...props} />}
          {tab === 'eligibility' && <EligibilityTab {...props} />}
          {tab === 'schedule' && <ScheduleTab {...props} />}
          {tab === 'calendar' && <VisitCalendar study={study} />}
          {tab === 'checks' && <ChecksTab study={study} />}
        </div>
        <aside className="xl:sticky xl:top-4 xl:h-[calc(100vh-2rem)]">
          <PageView study={study} target={target} />
        </aside>
      </div>
    </main>
  )
}

function allKeys(s: Study): string[] {
  return [
    ...['title', 'phase', 'indication', 'design', 'arms', 'planned_enrollment', 'primary_endpoints', 'secondary_endpoints'].map((k) => `overview.${k}`),
    ...s.eligibility.inclusion.map((c) => `inclusion.${c.number}`),
    ...s.eligibility.exclusion.map((c) => `exclusion.${c.number}`),
    ...s.soa.procedures.map((p) => `soa.${p.name}`),
  ]
}

interface TabProps {
  registry: RegistryCheck
  study: Study
  review: Review
  setItem: (key: string, state: ReviewState | null, value?: string) => void
  open: (t: Target) => void
}

function ReviewControls({ k, review, setItem, value }: { k: string; review: Review; setItem: TabProps['setItem']; value?: string }) {
  const item = review.items[k]
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(item?.value ?? value ?? '')
  if (editing)
    return (
      <form
        className="mt-2 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          setItem(k, 'edited', draft)
          setEditing(false)
        }}
      >
        <input autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} className="min-w-0 flex-1 rounded border border-grid px-2 py-1 text-[13.5px]" aria-label="Corrected value" />
        <button className="rounded bg-ink px-2.5 py-1 text-[12.5px] font-semibold text-white">Save</button>
        <button type="button" onClick={() => setEditing(false)} className="rounded border border-grid px-2.5 py-1 text-[12.5px]">Cancel</button>
      </form>
    )
  const btn = (active: boolean, cls: string) => `rounded px-2 py-0.5 text-[12px] font-medium ${active ? cls : 'border border-grid text-ink-2 hover:border-ink'}`
  return (
    <div className="flex shrink-0 items-center gap-1">
      <button onClick={() => setItem(k, item?.state === 'accepted' ? null : 'accepted')} className={btn(item?.state === 'accepted', 'bg-ok text-white')} aria-pressed={item?.state === 'accepted'}>Accept</button>
      {value !== undefined && <button onClick={() => setEditing(true)} className={btn(item?.state === 'edited', 'bg-teal text-white')}>{item?.state === 'edited' ? 'Edited' : 'Edit'}</button>}
      <button onClick={() => setItem(k, item?.state === 'flagged' ? null : 'flagged')} className={btn(item?.state === 'flagged', 'bg-review text-white')} aria-pressed={item?.state === 'flagged'}>Flag</button>
    </div>
  )
}

function PageLink({ page, onClick }: { page: number; onClick: () => void }) {
  return (
    <button onClick={onClick} className="tabular shrink-0 whitespace-nowrap rounded bg-evidence/60 px-1.5 py-0.5 text-[12px] font-medium hover:bg-evidence">
      p. {page}
    </button>
  )
}

function Row({ label, k, children, evidence, value, check, ...p }: TabProps & { label: string; k: string; children: ReactNode; evidence?: { page: number; quote: string }; value?: string; check?: RegistryField }) {
  const item = p.review.items[k]
  return (
    <div className={`border-b border-grid/70 px-4 py-3 last:border-0 ${item?.state === 'flagged' ? 'bg-review/5' : ''}`}>
      <div className="flex items-start gap-3">
        <div className="w-40 shrink-0 text-[13px] text-dim">{label}</div>
        <div className="min-w-0 flex-1">
          {item?.state === 'edited' ? (
            <div><div className="text-[13px] text-dim line-through">{value}</div><div>{item.value}</div></div>
          ) : (
            children
          )}
          {evidence && (
            <div className="mt-1.5 flex items-start gap-2 text-[12.5px] text-dim">
              <PageLink page={evidence.page} onClick={() => p.open({ page: evidence.page, quote: evidence.quote, label })} />
              <span className="line-clamp-1 italic">"{evidence.quote}"</span>
            </div>
          )}
          {check && <RegistryNote check={check} />}
        </div>
        <ReviewControls k={k} review={p.review} setItem={p.setItem} value={value} />
      </div>
    </div>
  )
}

function OverviewTab(p: TabProps) {
  const o = p.study.overview
  const ev = (field: string) => o.evidence.find((e) => e.field === field || e.field.startsWith(field + '.') || e.field.startsWith(field + '['))
  const reg = (key: string) => p.registry.fields?.find((f) => f.key === key)
  const list = (xs: string[]) => (xs.length ? <ul className="list-disc space-y-0.5 pl-4">{xs.map((x) => <li key={x}>{x}</li>)}</ul> : <span className="text-dim">None found</span>)
  return (
    <div className="rounded-lg border border-grid bg-card">
      <Row {...p} label="Title" k="overview.title" evidence={ev('title')} value={o.title}>{o.title}</Row>
      <Row {...p} label="Phase" k="overview.phase" check={reg('phase')} evidence={ev('phase')} value={o.phase}>{o.phase}</Row>
      <Row {...p} label="Indication" k="overview.indication" evidence={ev('indication')} value={o.indication}>{o.indication}</Row>
      <Row {...p} label="Design" k="overview.design" evidence={ev('design')} value={o.design.summary}>
        {o.design.summary}
        <div className="mt-1 text-[13px] text-dim">{o.design.randomized ? 'Randomized' : o.design.randomized === false ? 'Not randomized' : 'Randomization not stated'}, {o.design.blinding}{o.design.control ? `, ${o.design.control}` : ''}</div>
      </Row>
      <Row {...p} label="Arms" k="overview.arms" check={reg('arms')} evidence={ev('arms')}>
        <ul className="space-y-1">{o.arms.map((a) => <li key={a.name}><span className="font-medium">{a.name}</span> <span className="text-[12.5px] text-dim">({a.role})</span><div className="text-[13px] text-ink-2">{a.intervention}</div></li>)}</ul>
      </Row>
      <Row {...p} label="Planned enrollment" k="overview.planned_enrollment" check={reg('planned_enrollment')} evidence={ev('planned_enrollment')} value={String(o.planned_enrollment ?? '')}>
        <span className="tabular">{o.planned_enrollment ?? <span className="text-dim">Not stated</span>}</span>
      </Row>
      <Row {...p} label="Primary endpoints" k="overview.primary_endpoints" check={reg('primary_endpoints')} evidence={ev('primary_endpoints')}>{list(o.primary_endpoints)}</Row>
      <Row {...p} label="Secondary endpoints" k="overview.secondary_endpoints" evidence={ev('secondary_endpoints')}>{list(o.secondary_endpoints)}</Row>
    </div>
  )
}

const show = (v: unknown) => (v === null || v === undefined || v === '' ? 'not given' : String(v))

/** One line under a field: does ClinicalTrials.gov agree? */
function RegistryNote({ check }: { check: RegistryField }) {
  if (check.status === 'match')
    return <div className="mt-1.5 text-[12.5px] font-medium text-ok">✓ Matches ClinicalTrials.gov</div>
  if (check.status === 'info')
    return <div className="mt-1.5 text-[12.5px] text-dim">ClinicalTrials.gov: {show(check.registry)}{check.note ? `. ${check.note}` : ''}</div>
  return (
    <div className="mt-1.5 rounded bg-review/10 px-2 py-1 text-[12.5px] text-review">
      <b>Differs from ClinicalTrials.gov:</b> registry says {show(check.registry)}, extraction says {show(check.extracted)}. Check the protocol.
      {check.note && <div className="mt-0.5 text-ink-2">{check.note}</div>}
    </div>
  )
}

function RegistryMark({ check }: { check?: RegistryField }) {
  if (!check) return null
  return check.status === 'match' ? (
    <span className="ml-1 text-[12.5px] font-medium text-ok" title="Matches ClinicalTrials.gov">✓ registry</span>
  ) : (
    <span className="ml-1 rounded bg-review/10 px-1.5 py-0.5 text-[12.5px] text-review" title="Differs from ClinicalTrials.gov">registry: {show(check.registry)}</span>
  )
}

function RegistrySummary({ check }: { check: RegistryCheck }) {
  const s = check.summary!
  const differs = (check.fields ?? []).filter((f) => f.status === 'differs')
  return (
    <p className="mt-2 text-[13.5px]">
      <span className={differs.length ? 'text-review' : 'text-ok'}>
        {differs.length ? '⚠' : '✓'} {s.fields_agree} of {s.fields_compared} key fields match ClinicalTrials.gov
      </span>
      {differs.length > 0 && <span className="text-ink-2"> · check {differs.map((f) => f.label.toLowerCase()).join(', ')}</span>}
      <span className="text-dim"> · an independent record filled in by the sponsor</span>
    </p>
  )
}

function ruleText(c: Criterion) {
  const r = c.rule
  if (!r) return null
  const v = r.operator === 'between' ? `${r.value}–${r.value_max ?? '?'}` : `${r.operator} ${r.value}`
  return `${r.parameter} ${v}${r.unit ? ` ${r.unit}` : ''}`
}

function EligibilityTab(p: TabProps) {
  const e = p.study.eligibility
  const group = (title: string, prefix: string, items: Criterion[]) => (
    <section className="rounded-lg border border-grid bg-card">
      <h2 className="border-b border-grid px-4 py-2.5 font-semibold">{title} <span className="font-normal text-dim">({items.length})</span></h2>
      {items.map((c) => (
        <Row key={c.number} {...p} label={`${c.number}. ${c.category}`} k={`${prefix}.${c.number}`} value={c.text} evidence={{ page: c.page, quote: c.text.split(/\s+/).slice(0, 14).join(' ') }}>
          <p className="text-[14px]">{c.text}</p>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {ruleText(c) && <span className="rounded bg-teal-soft px-1.5 py-0.5 text-[12.5px] font-medium text-teal">Rule: {ruleText(c)}</span>}
            {p.registry.criteria?.[`${prefix}.${c.number}`]?.matched && (
              <span className="rounded bg-ok/10 px-1.5 py-0.5 text-[12.5px] font-medium text-ok" title={p.registry.criteria[`${prefix}.${c.number}`].registry ?? ''}>
                ✓ Also in the registry
              </span>
            )}
          </div>
        </Row>
      ))}
    </section>
  )
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-4 rounded-lg border border-grid bg-card px-4 py-3 text-[14px]">
        <span>Age <b className="tabular">{e.min_age_years == null && e.max_age_years == null ? 'not stated' : `${e.min_age_years ?? 'any'}${e.max_age_years ? `–${e.max_age_years}` : '+'} years`}</b> <RegistryMark check={p.registry.fields?.find((f) => f.key === 'age')} /></span>
        <span>Sex <b>{e.sex}</b> <RegistryMark check={p.registry.fields?.find((f) => f.key === 'sex')} /></span>
        <span>{[...e.inclusion, ...e.exclusion].filter((c) => c.rule).length} criteria converted to checkable rules</span>
        {p.registry.summary && (
          <span className="text-ink-2">
            {p.registry.summary.criteria_matched} of {p.registry.summary.criteria} criteria also appear in the registry, which lists a shortened version
          </span>
        )}
      </div>
      {group('Inclusion criteria', 'inclusion', e.inclusion)}
      {group('Exclusion criteria', 'exclusion', e.exclusion)}
      {!!p.registry.missed?.length && (
        <section className="rounded-lg border border-review/40 bg-card">
          <h2 className="border-b border-grid px-4 py-2.5 font-semibold">
            In the registry but not found in this extraction <span className="font-normal text-dim">({p.registry.missed.length})</span>
          </h2>
          <p className="px-4 pt-2.5 text-[13px] text-dim">Check whether the protocol has these criteria. The registry can also word them differently, or add ones from a later amendment.</p>
          <ul className="space-y-2 px-4 py-3 text-[13.5px]">
            {p.registry.missed.map((m) => (
              <li key={m.text} className="flex gap-3">
                <span className="w-20 shrink-0 text-[12.5px] text-dim capitalize">{m.kind}</span>
                <span>{m.text}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

function ScheduleTab(p: TabProps) {
  const { visits, procedures, pages = [] } = p.study.soa
  const [hover, setHover] = useState<string | null>(null)
  if (!visits.length) return <p className="rounded-lg border border-grid bg-card p-6 text-dim">No Schedule of Activities was found in this protocol.</p>
  const periods = visits.reduce<{ name: string; span: number }[]>((acc, v) => {
    const last = acc[acc.length - 1]
    if (last && last.name === v.period) last.span++
    else acc.push({ name: v.period, span: 1 })
    return acc
  }, [])
  return (
    <div>
      <p className="mb-2 flex flex-wrap items-center gap-2 text-[13px] text-dim">
        Read from the table on pages
        {pages.map((pg) => <PageLink key={pg} page={pg} onClick={() => p.open({ page: pg, label: 'Schedule of Activities' })} />)}
        Hover a cell to see the visit; accept each row once it matches the PDF.
      </p>
      <div className="max-h-[75vh] overflow-auto rounded-lg border border-grid bg-card">
        <table className="border-separate border-spacing-0 text-[12.5px]">
          <thead className="sticky top-0 z-10 bg-card">
            <tr>
              <th className="sticky left-0 z-20 border-b border-r border-grid bg-card px-3 py-1.5 text-left font-medium text-dim">Period</th>
              {periods.map((pr, i) => <th key={i} colSpan={pr.span} className="border-b border-r border-grid bg-teal-soft px-2 py-1.5 text-left font-semibold text-teal">{pr.name}</th>)}
              <th className="border-b border-grid" />
            </tr>
            <tr>
              <th className="sticky left-0 z-20 border-b border-r border-grid bg-card px-3 py-1.5 text-left font-medium text-dim">Visit</th>
              {visits.map((v) => <th key={v.id} className={`border-b border-r border-grid px-2 py-1.5 font-semibold whitespace-nowrap ${hover === v.id ? 'bg-evidence/50' : ''}`}>{v.label}</th>)}
              <th className="border-b border-grid" />
            </tr>
            <tr className="text-dim">
              <th className="sticky left-0 z-20 border-b border-r border-grid bg-card px-3 py-1 text-left font-medium">Day (window)</th>
              {visits.map((v) => (
                <th key={v.id} className="tabular border-b border-r border-grid px-2 py-1 font-normal whitespace-nowrap">
                  {v.day ?? '–'}
                  {(v.window_minus_days || v.window_plus_days) ? <span className="block text-[11px]">−{v.window_minus_days ?? 0}/+{v.window_plus_days ?? 0}</span> : null}
                </th>
              ))}
              <th className="border-b border-grid" />
            </tr>
          </thead>
          <tbody>
            {procedures.map((pr) => {
              const marks = new Set(pr.visit_ids)
              const state = p.review.items[`soa.${pr.name}`]?.state
              return (
                <tr key={pr.name} className={state === 'flagged' ? 'bg-review/8' : state === 'accepted' ? 'bg-ok/5' : ''}>
                  <th scope="row" className="sticky left-0 z-[5] max-w-[260px] border-b border-r border-grid bg-card px-3 py-1.5 text-left font-normal">
                    <div className="line-clamp-2">{pr.name}</div>
                    <div className="text-[11px] text-dim">{pr.category}{pr.footnote ? ` · ${pr.footnote}` : ''}</div>
                  </th>
                  {visits.map((v) => (
                    <td key={v.id} onMouseEnter={() => setHover(v.id)} onMouseLeave={() => setHover(null)} className={`border-b border-r border-grid/70 text-center ${hover === v.id ? 'bg-evidence/30' : ''}`} title={`${pr.name} at ${v.label}`}>
                      {marks.has(v.id) ? <span className="inline-block size-3 rounded-sm bg-teal" aria-label="scheduled" /> : null}
                    </td>
                  ))}
                  <td className="border-b border-grid px-2 py-1">
                    <ReviewControls k={`soa.${pr.name}`} review={p.review} setItem={p.setItem} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function ChecksTab({ study }: { study: Study }) {
  const order = { error: 0, warning: 1, info: 2 }
  const issues = [...study.issues].sort((a, b) => order[a.level] - order[b.level])
  const style = { error: 'bg-err text-white', warning: 'bg-review/15 text-review', info: 'bg-ground text-dim' }
  return (
    <div className="rounded-lg border border-grid bg-card">
      {issues.length === 0 && <p className="p-6 text-ok">All checks passed.</p>}
      {issues.map((i, n) => (
        <div key={n} className="flex gap-3 border-b border-grid/70 px-4 py-2.5 last:border-0">
          <span className={`h-fit w-16 shrink-0 rounded px-1.5 py-0.5 text-center text-[11.5px] font-semibold ${style[i.level]}`}>{i.level}</span>
          <span className="w-24 shrink-0 text-[13px] text-dim">{i.area}</span>
          <span className="text-[13.5px]">{i.message}</span>
        </div>
      ))}
      <p className="border-t border-grid px-4 py-2.5 text-[12.5px] text-dim">
        Extracted in {study.meta.seconds}s for ${study.meta.cost_usd.toFixed(3)} with {study.meta.model}.
      </p>
    </div>
  )
}

function PageView({ study, target }: { study: Study; target: Target | null }) {
  const [page, setPage] = useState(1)
  const [loaded, setLoaded] = useState(false)
  useEffect(() => {
    if (target) setPage(target.page)
  }, [target])
  useEffect(() => setLoaded(false), [page, target])
  const quote = target && target.page === page ? target.quote : undefined
  return (
    <div className="flex h-full min-h-[480px] flex-col overflow-hidden rounded-lg border border-grid bg-card">
      <div className="flex items-center gap-2 border-b border-grid px-3 py-2 text-[13px]">
        <div className="min-w-0 flex-1">
          <div className="font-semibold">Protocol page {page} of {study.pages}</div>
          <div className="truncate text-dim">{target?.label ?? 'Select a page reference to check a value'}</div>
        </div>
        <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="rounded border border-grid px-2 py-1 disabled:opacity-40">Prev</button>
        <button disabled={page >= study.pages} onClick={() => setPage(page + 1)} className="rounded border border-grid px-2 py-1 disabled:opacity-40">Next</button>
      </div>
      <div className="relative flex-1 overflow-auto bg-ground p-2">
        {!loaded && <div className="absolute inset-x-0 top-8 text-center text-[13px] text-dim">Rendering…</div>}
        <img key={`${page}-${quote}`} src={api.pageUrl(study.id, page, quote)} alt={`Protocol page ${page}`} onLoad={() => setLoaded(true)} className={`w-full bg-white shadow-sm ${loaded ? '' : 'opacity-0'}`} />
      </div>
    </div>
  )
}
