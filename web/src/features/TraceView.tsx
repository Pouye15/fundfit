import { useEffect, useState } from 'react'
import { api, type Schemas } from '../api/client'
import { Note } from '../components/Badges'
import { CostPanel } from '../components/common'
import { useApp } from '../state'

export function TraceView() {
  const app = useApp()
  const [trace, setTrace] = useState<Schemas['TraceOut'] | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const id = app.sessionId()
    if (!id) return
    api.trace(id).then(setTrace, () => setFailed(true))
  }, [app])
  return (
    <div className="flex flex-col gap-4">
      {app.state?.sample && (
        <Note title="Precomputed example" kind="informative" level={2}>
          The results were computed ahead of time, so this session made no model call.
        </Note>
      )}
      {failed && (
        <Note title="The trace could not be loaded" kind="unknown" role="alert" level={2}>
          The server may have restarted. Start an analysis first, then come back here.
        </Note>
      )}
      {trace && <CostPanel cost={trace.cost} />}
      {trace && trace.rows.length === 0 && (
        <Note title="Nothing to show yet" level={2}>Steps and model calls appear here as they happen.</Note>
      )}
      {trace && trace.rows.length > 0 && (
        <div role="region" tabIndex={0} aria-label="Model calls" className="overflow-x-auto rounded-card border border-border">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr>
                {['Time', 'Step', 'Provider', 'Model', 'Sent', 'Written', 'Seconds', 'Cache', 'Error'].map((h) => (
                  <th key={h} scope="col" className="border-b border-border px-3 py-2">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {trace.rows.map((r, i) => (
                <tr key={i}>
                  <td className="whitespace-nowrap border-b border-border px-3 py-2">{r.ts?.slice(11, 19) ?? ''}</td>
                  <td className="border-b border-border px-3 py-2">{r.step ?? ''}</td>
                  <td className="border-b border-border px-3 py-2">{r.provider ?? ''}</td>
                  <td className="border-b border-border px-3 py-2 font-mono">{r.model ?? ''}</td>
                  <td className="border-b border-border px-3 py-2">{r.prompt_tokens ?? ''}</td>
                  <td className="border-b border-border px-3 py-2">{r.completion_tokens ?? ''}</td>
                  <td className="border-b border-border px-3 py-2">{r.latency_s ?? ''}</td>
                  <td className="border-b border-border px-3 py-2">{r.cache_hit ? 'yes' : ''}</td>
                  <td className="border-b border-border px-3 py-2">{r.error ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="m-0 text-sm text-text-2">
        The trace holds metadata only (step, provider, model, time, tokens). It never stores prompts, answers or your facts.
      </p>
    </div>
  )
}
