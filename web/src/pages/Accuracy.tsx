import { api } from '../lib/api'
import { useFetch } from '../lib/useFetch'

const LABELS: Record<string, string> = {
  phase: 'Phase',
  arms: 'Number of arms',
  min_age: 'Minimum age',
  max_age: 'Maximum age',
  sex: 'Sex',
  primary_endpoint: 'Primary endpoint',
  inclusion_recall: 'Inclusion criteria found',
  exclusion_recall: 'Exclusion criteria found',
}
const pct = (v: number | null | undefined) => (v == null ? '–' : `${Math.round(v * 100)}%`)

export default function Accuracy() {
  const { data } = useFetch(api.evals, [])
  return (
    <main className="mx-auto max-w-[1100px] px-5 py-10">
      <h1 className="text-[32px] font-bold tracking-tight">Accuracy against the trial registry</h1>
      <p className="mt-2 max-w-[72ch] text-ink-2">
        Sponsors also enter each trial's phase, arms, age limits, primary outcome and eligibility criteria on ClinicalTrials.gov, independently of this tool. Comparing the extraction with that registry record gives an answer key that nobody wrote for this test.
      </p>
      {!data?.available ? (
        <p className="mt-6 text-dim">Results appear here after the evaluation script runs.</p>
      ) : (
        <>
          <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
            {Object.entries(data.metrics ?? {}).map(([k, v]) => (
              <div key={k} className="rounded-lg border border-grid bg-card px-4 py-3">
                <div className="text-[13px] text-dim">{LABELS[k] ?? k}</div>
                <div className="tabular text-[26px] font-bold">{pct(v)}</div>
              </div>
            ))}
          </div>
          <p className="mt-3 text-[13.5px] text-dim">
            {data.studies} protocols, about ${data.avg_cost_usd?.toFixed(2)} and {Math.round(data.avg_seconds ?? 0)} seconds each. A registry criterion counts as found when most of its words appear in one extracted criterion; registry entries are often shortened, so this undercounts rather than overcounts.
          </p>
          <div className="mt-6 overflow-x-auto rounded-lg border border-grid bg-card">
            <table className="w-full text-[13.5px]">
              <thead>
                <tr className="border-b border-grid text-left text-[12.5px] text-dim">
                  <th className="px-3 py-2 font-medium">Protocol</th>
                  {Object.keys(LABELS).map((k) => <th key={k} className="px-3 py-2 text-right font-medium">{LABELS[k]}</th>)}
                </tr>
              </thead>
              <tbody>
                {data.rows?.map((r) => (
                  <tr key={r.id} className="border-b border-grid/70 last:border-0">
                    <td className="px-3 py-2"><a className="font-medium hover:text-teal" href={`/study/${r.id}`}>{r.id}</a></td>
                    {Object.keys(LABELS).map((k) => {
                      const v = r.scores[k]
                      return <td key={k} className={`tabular px-3 py-2 text-right ${v == null ? 'text-dim' : v >= 0.999 ? 'text-ok' : v < 0.5 ? 'text-err' : 'text-review'}`}>{pct(v)}</td>
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </main>
  )
}
