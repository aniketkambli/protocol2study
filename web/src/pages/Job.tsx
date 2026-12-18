import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { api } from '../lib/api'

export default function Job() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [job, setJob] = useState<{ status: string; steps: string[]; error: string | null } | null>(null)
  useEffect(() => {
    let live = true
    const tick = async () => {
      try {
        const j = await api.job(id)
        if (!live) return
        setJob(j)
        if (j.status === 'done') navigate(`/study/${id}`, { replace: true })
        else if (j.status === 'running') setTimeout(tick, 2000)
      } catch (e) {
        if (live) setJob({ status: 'failed', steps: [], error: (e as Error).message })
      }
    }
    tick()
    return () => {
      live = false
    }
  }, [id, navigate])
  return (
    <main className="mx-auto max-w-[720px] px-5 py-16">
      <h1 className="text-[26px] font-bold">Extracting your protocol</h1>
      <p className="mt-1 text-ink-2">Three extractions run side by side: overview, eligibility and the schedule table. This usually takes one to three minutes.</p>
      <ol className="mt-6 space-y-2" aria-live="polite">
        {job?.steps.map((s, i) => (
          <li key={i} className="flex items-center gap-2"><span className="size-2 rounded-full bg-ok" aria-hidden />{s}</li>
        ))}
        {job?.status === 'running' && <li className="flex items-center gap-2 text-dim"><span className="size-2 animate-pulse rounded-full bg-teal" aria-hidden />Working…</li>}
      </ol>
      {job?.status === 'failed' && (
        <div className="mt-6 rounded-lg border border-err/40 bg-card p-4 text-err">
          Extraction failed: {job.error}. <Link to="/" className="underline">Back to protocols</Link>
        </div>
      )}
    </main>
  )
}
