import { Download } from 'lucide-react'
import { Note } from '../components/Badges'
import { CostPanel, MarkdownView, Overview } from '../components/common'
import { Button } from '../components/ui/button'
import { useApp } from '../state'

export function ExportStep() {
  const app = useApp()
  const state = app.state
  if (!state) return null
  const stopped = state.status === 'stopped'
  return (
    <div className="flex flex-col gap-5">
      {state.requirements.length > 0 && <Overview state={state} />}
      {stopped ? (
        <>
          <Note title="You decided not to apply" kind="informative">
            No answer was drafted. Your decision is logged below.
          </Note>
          {state.checklist_available && (
            <div>
              <Button variant="primary" asChild>
                <a href={app.fileUrl('checklist.md')} download="fundfit_checklist.md">
                  <Download aria-hidden="true" size={18} /> Download the checklist and decision log (Markdown)
                </a>
              </Button>
            </div>
          )}
        </>
      ) : state.export_markdown ? (
        <>
          <div>
            <Button variant="primary" asChild>
              <a href={app.fileUrl('export.md')} download="fundfit_answers.md">
                <Download aria-hidden="true" size={18} /> Download the answers (Markdown)
              </a>
            </Button>
          </div>
          <MarkdownView text={state.export_markdown} />
        </>
      ) : (
        <Note title="Nothing to export yet" kind="informative">
          Finish the checkpoints to get the export.
        </Note>
      )}

      <section aria-labelledby="log-title">
        <h2 id="log-title" className="mb-2 mt-0 text-xl font-semibold">
          Your decision log
        </h2>
        {state.decisions.length ? (
          <div role="region" tabIndex={0} aria-label="Table of your decisions" className="overflow-x-auto rounded-card border border-border">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr>
                  {['Time (UTC)', 'Checkpoint', 'About', 'Choice', 'Note'].map((h) => (
                    <th key={h} scope="col" className="border-b border-border px-3 py-2">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {state.decisions.map((d, i) => (
                  <tr key={i}>
                    <td className="whitespace-nowrap border-b border-border px-3 py-2 align-top">
                      {d.timestamp.slice(0, 19).replace('T', ' ')}
                    </td>
                    <td className="border-b border-border px-3 py-2 align-top">{d.checkpoint}</td>
                    <td className="border-b border-border px-3 py-2 align-top">{d.subject}</td>
                    <td className="border-b border-border px-3 py-2 align-top">{d.choice}</td>
                    <td className="border-b border-border px-3 py-2 align-top">{d.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Note title="No decision yet">Your decisions will be listed here.</Note>
        )}
      </section>

      <CostPanel cost={state.cost} sample={state.sample} />
      <div className="flex flex-wrap gap-3">
        <Button onClick={() => app.setView('trace')}>See the trace</Button>
        <Button onClick={() => void app.startOver()}>Start over with another call</Button>
      </div>
    </div>
  )
}
