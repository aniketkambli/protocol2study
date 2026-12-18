import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, STATIC } from '../lib/api'
import { useFetch } from '../lib/useFetch'

const STEPS = [
  ['Find the parts that matter', 'The synopsis, the inclusion and exclusion lists, and the Schedule of Activities pages are located in the PDF.'],
  ['Read them with Claude', 'Text sections are extracted to a fixed schema. The schedule table is read from page images, because grids lose their shape as plain text.'],
  ['Check the result', 'Rule checks catch visits that do not exist, overlapping windows and missing endpoints, and every value keeps the page it came from.'],
  ['Review and export', 'A coordinator accepts or corrects each value next to the highlighted page, then exports JSON or a schedule CSV for the CTMS.'],
]

export default function Home() {
  const { data: studies, error } = useFetch(api.studies, [])
  const { data: config } = useFetch(api.config, [])
  const [uploadError, setUploadError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  async function upload(file: File | undefined) {
    if (!file) return
    setUploadError(null)
    setBusy(true)
    try {
      const { id } = await api.upload(file)
      navigate(`/job/${id}`)
    } catch (e) {
      setUploadError((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <main className="mx-auto max-w-[1400px] px-5">
      <section className="grid gap-10 py-12 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <h1 className="max-w-[20ch] text-[38px] font-bold leading-[1.1] tracking-tight md:text-[46px]">
            Set up a study from its protocol in minutes, not days.
          </h1>
          <p className="mt-4 max-w-[58ch] text-[16px] text-ink-2">
            Protocol2Study reads a clinical trial protocol PDF and drafts the CTMS study setup: visit schedule with windows, procedures per visit, eligibility criteria as checkable rules, arms and endpoints. Every value links to the page it came from, so review is a check, not a re-read.
          </p>
          {STATIC && (
            <p className="mt-6 max-w-[58ch] rounded-lg border border-grid bg-card px-5 py-4 text-[14px] text-ink-2">
              This online demo shows six protocols extracted by the live app with Claude Haiku 5.5 (about $0.01 each). Uploading your own PDF works when you{' '}
              <a href="https://github.com/aniketkambli/protocol2study" className="font-medium text-teal underline">run it from GitHub</a>.
            </p>
          )}
          {config?.uploads_enabled && (
            <div
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                upload(e.dataTransfer.files[0])
              }}
              className="mt-6 flex flex-wrap items-center gap-4 rounded-lg border-2 border-dashed border-grid bg-card px-5 py-4"
            >
              <input ref={input} type="file" accept="application/pdf" className="hidden" onChange={(e) => upload(e.target.files?.[0])} />
              <button onClick={() => input.current?.click()} disabled={busy} className="rounded-md bg-teal px-4 py-2 font-semibold text-white disabled:opacity-50">
                {busy ? 'Uploading…' : 'Extract a protocol PDF'}
              </button>
              <span className="text-[13.5px] text-dim">or drop it here. Up to {config.upload_max_mb} MB and {config.upload_max_pages} pages; takes 1–3 minutes.</span>
              {uploadError && <p className="w-full text-[13.5px] text-err">{uploadError}</p>}
            </div>
          )}
        </div>
        <ol className="grid content-start gap-4 sm:grid-cols-2">
          {STEPS.map(([title, body], i) => (
            <li key={title} className="rounded-lg border border-grid bg-card p-4">
              <div className="flex items-center gap-2">
                <span className="tabular flex size-6 items-center justify-center rounded-full bg-teal-soft text-[12.5px] font-bold text-teal">{i + 1}</span>
                <h2 className="font-semibold">{title}</h2>
              </div>
              <p className="mt-1.5 text-[13.5px] text-ink-2">{body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="samples">
        <h2 id="samples" className="mb-1 text-[20px] font-bold">Sample protocols</h2>
        <p className="mb-3 text-[14px] text-dim">Phase 2 and 3 protocols published on ClinicalTrials.gov, extracted ahead of time. Open one to review it.</p>
        {error && <p className="text-err">Couldn't load the protocols: {error}</p>}
        <div className="overflow-x-auto rounded-lg border border-grid bg-card">
          <table className="w-full text-[14px]">
            <thead>
              <tr className="border-b border-grid text-left text-[12.5px] text-dim">
                <th className="px-4 py-2.5 font-medium">Study</th>
                <th className="px-4 py-2.5 font-medium">Phase</th>
                <th className="px-4 py-2.5 text-right font-medium">Pages</th>
                <th className="px-4 py-2.5 text-right font-medium">Visits</th>
                <th className="px-4 py-2.5 text-right font-medium">Procedures</th>
                <th className="px-4 py-2.5 text-right font-medium">Criteria</th>
                <th className="px-4 py-2.5 text-right font-medium">To check</th>
              </tr>
            </thead>
            <tbody>
              {!studies && !error && (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-dim">Loading…</td></tr>
              )}
              {studies?.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-dim">No sample protocols have been extracted yet. Run <code>uv run python -m p2s.cli</code> to process the PDFs in data/protocols.</td></tr>
              )}
              {error && (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-err">Couldn't load the sample studies: {String(error)}</td></tr>
              )}
              {studies?.map((s) => (
                <tr key={s.id} className="border-b border-grid/70 last:border-0 hover:bg-teal-soft/40">
                  <td className="max-w-[560px] px-4 py-3">
                    <Link to={`/study/${s.id}`} className="font-semibold hover:text-teal">{s.title ?? s.id}</Link>
                    <div className="text-[13px] text-dim">{s.sponsor} · {s.id}{s.indication ? ` · ${s.indication}` : ''}</div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">{s.phase}</td>
                  <td className="tabular px-4 py-3 text-right">{s.pages}</td>
                  <td className="tabular px-4 py-3 text-right">{s.visits}</td>
                  <td className="tabular px-4 py-3 text-right">{s.procedures}</td>
                  <td className="tabular px-4 py-3 text-right">{s.criteria}</td>
                  <td className={`tabular px-4 py-3 text-right ${s.issues ? 'font-semibold text-review' : 'text-dim'}`}>{s.issues}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  )
}
