import { useMemo, useState } from 'react'
import type { Study, Visit } from '../lib/api'

/** Study day of a visit: as given, else from its week (week 1 = day 8), else unknown. Same rule as usdm.py. */
export function studyDay(v: Visit): number | null {
  if (v.day != null) return v.day
  if (v.week != null) return Math.round(v.week * 7) + 1
  return null
}

const DAY_MS = 86_400_000
/** Protocols have no Day 0: Day 1 is the first dose, Day -1 the day before it. */
function dateFor(day1: Date, day: number): Date {
  return new Date(day1.getTime() + (day >= 1 ? day - 1 : day) * DAY_MS)
}
const fmt = (d: Date) => d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
const iso = (d: Date) => d.toISOString().slice(0, 10)
/** Default Day 1: the next Monday, so the example schedule starts on a working day. */
function nextMonday(): Date {
  const now = new Date()
  const d = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()))
  return new Date(d.getTime() + (((8 - d.getUTCDay()) % 7) || 7) * DAY_MS)
}
const weekend = (d: Date) => d.getUTCDay() === 0 || d.getUTCDay() === 6

interface Row {
  visit: Visit
  day: number
  date: Date
  from: Date | null
  to: Date | null
  procedures: string[]
}

function ics(study: Study, rows: Row[]): string {
  const stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z'
  const esc = (s: string) => s.replace(/[\\;,]/g, (c) => `\\${c}`).replace(/\n/g, '\\n')
  const events = rows.map((r) => {
    const d = iso(r.date).replace(/-/g, '')
    const next = iso(new Date(r.date.getTime() + DAY_MS)).replace(/-/g, '')
    const window = r.from && r.to ? `Window: ${iso(r.from)} to ${iso(r.to)}.\n` : ''
    return [
      'BEGIN:VEVENT',
      `UID:${study.id}-${r.visit.id}@protocol2study`,
      `DTSTAMP:${stamp}`,
      `DTSTART;VALUE=DATE:${d}`,
      `DTEND;VALUE=DATE:${next}`,
      `SUMMARY:${esc(`${r.visit.label} (Day ${r.day})`)}`,
      `DESCRIPTION:${esc(`${window}Procedures: ${r.procedures.join(', ')}`)}`,
      'END:VEVENT',
    ].join('\r\n')
  })
  return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Protocol2Study//Visit calendar//EN', ...events, 'END:VCALENDAR'].join('\r\n')
}

export function VisitCalendar({ study }: { study: Study }) {
  const [start, setStart] = useState(() => iso(nextMonday()))
  const [open, setOpen] = useState<string | null>(null)
  const { visits, procedures } = study.soa

  const { rows, untimed } = useMemo(() => {
    const day1 = new Date(`${start}T00:00:00Z`)
    const rows: Row[] = []
    const untimed: Visit[] = []
    for (const v of visits) {
      const day = studyDay(v)
      if (day == null || Number.isNaN(day1.getTime())) {
        untimed.push(v)
        continue
      }
      const date = dateFor(day1, day)
      const lo = v.window_minus_days ?? 0
      const hi = v.window_plus_days ?? 0
      rows.push({
        visit: v,
        day,
        date,
        from: lo || hi ? new Date(date.getTime() - lo * DAY_MS) : null,
        to: lo || hi ? new Date(date.getTime() + hi * DAY_MS) : null,
        procedures: procedures.filter((p) => p.visit_ids.includes(v.id)).map((p) => p.name),
      })
    }
    rows.sort((a, b) => a.day - b.day)
    return { rows, untimed }
  }, [start, visits, procedures])

  if (!visits.length) return <p className="rounded-lg border border-grid bg-card p-6 text-dim">No Schedule of Activities was found in this protocol.</p>

  const weekendCount = rows.filter((r) => weekend(r.date)).length
  const download = () => {
    const url = URL.createObjectURL(new Blob([ics(study, rows)], { type: 'text/calendar' }))
    const a = Object.assign(document.createElement('a'), { href: url, download: `${study.id}-visits.ics` })
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-4 rounded-lg border border-grid bg-card px-4 py-3">
        <label className="text-[13px] text-dim">
          Day 1 (first dose) for one participant
          <input type="date" value={start} onChange={(e) => setStart(e.target.value)} className="mt-1 block rounded border border-grid px-2 py-1 text-[14px] text-ink" />
        </label>
        <p className="text-[13.5px] text-ink-2">
          <b className="tabular">{rows.length}</b> dated visits
          {rows.length > 0 && <>, last on <b>{fmt(rows[rows.length - 1].date)}</b></>}
          {weekendCount > 0 && <>; <span className="text-review">{weekendCount} fall on a weekend</span></>}
        </p>
        <button onClick={download} disabled={!rows.length} className="ml-auto rounded-md border border-grid px-3 py-1.5 text-[13.5px] hover:border-teal disabled:opacity-50">
          Download calendar (.ics)
        </button>
      </div>

      <div className="overflow-hidden rounded-lg border border-grid bg-card">
        <table className="w-full text-[13.5px]">
          <thead className="bg-ground text-left text-[12.5px] text-dim">
            <tr>
              <th className="px-3 py-2 font-medium">Visit</th>
              <th className="px-3 py-2 font-medium">Study day</th>
              <th className="px-3 py-2 font-medium">Target date</th>
              <th className="px-3 py-2 font-medium">Allowed window</th>
              <th className="px-3 py-2 font-medium">Procedures</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.visit.id} className="border-t border-grid/70 align-top">
                <td className="px-3 py-2">
                  <div className="font-semibold">{r.visit.label}</div>
                  <div className="text-[12px] text-dim">{r.visit.period}</div>
                </td>
                <td className="tabular px-3 py-2">
                  {r.day}
                  {r.visit.day == null && <span className="block text-[11.5px] text-dim">from week {r.visit.week}</span>}
                </td>
                <td className="px-3 py-2 whitespace-nowrap">
                  {fmt(r.date)}
                  {weekend(r.date) && <span className="ml-2 rounded bg-review/15 px-1.5 py-0.5 text-[11.5px] font-semibold text-review">Weekend</span>}
                </td>
                <td className="px-3 py-2 text-[13px] whitespace-nowrap text-ink-2">
                  {r.from && r.to ? `${fmt(r.from)} – ${fmt(r.to)}` : <span className="text-dim">No window given</span>}
                </td>
                <td className="px-3 py-2">
                  <button onClick={() => setOpen(open === r.visit.id ? null : r.visit.id)} aria-expanded={open === r.visit.id} className="text-left text-teal underline-offset-2 hover:underline">
                    {r.procedures.length} procedure{r.procedures.length === 1 ? '' : 's'}
                  </button>
                  {open === r.visit.id && (
                    <ul className="mt-1 list-disc pl-4 text-[12.5px] text-ink-2">
                      {r.procedures.map((p) => <li key={p}>{p}</li>)}
                    </ul>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {untimed.length > 0 && (
        <p className="text-[13px] text-dim">
          Not dated, because the schedule gives no study day: {untimed.map((v) => v.label).join(', ')}. These are usually screening, unscheduled or early-termination visits.
        </p>
      )}
    </div>
  )
}
