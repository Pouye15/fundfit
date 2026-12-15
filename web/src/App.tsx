import { TriangleAlert } from 'lucide-react'
import { useEffect } from 'react'
import { ProgressPanel, SampleBanner } from './components/common'
import { Shell } from './components/Shell'
import { Button } from './components/ui/button'
import { CallStep } from './features/CallStep'
import { DraftsStep } from './features/DraftsStep'
import { EligibilityStep } from './features/EligibilityStep'
import { ExportStep } from './features/ExportStep'
import { FactsStep } from './features/FactsStep'
import { RequirementsStep } from './features/RequirementsStep'
import { TraceView } from './features/TraceView'
import { clearExampleFlag, wantsExample } from './route'
import { useApp, type Step } from './state'

const TITLES: Record<Step, string> = {
  1: '1. Give the funding call',
  2: '2. Founder facts',
  3: '3. Requirements found in the call',
  4: '4. Eligibility',
  5: '5. Draft answers',
  6: '6. Export',
}

function Notice() {
  const app = useApp()
  const n = app.notice
  if (!n) return null
  return (
    <section
      role="alert"
      className="mb-4 rounded-card border border-not-met bg-card p-4"
    >
      <h2 className="m-0 flex items-center gap-2 text-lg font-semibold text-not-met">
        <TriangleAlert aria-hidden="true" size={20} /> This did not work
      </h2>
      <p className="my-2">{n.message}</p>
      <p className="mb-3 mt-0 text-sm text-text-2">Nothing you typed was lost.</p>
      <div className="flex flex-wrap gap-3">
        <Button variant="primary" onClick={app.retry}>
          Try again
        </Button>
        {n.offerExamples && (
          <Button
            onClick={() => {
              app.dismissNotice()
              app.goTo(1)
            }}
          >
            Open the examples instead
          </Button>
        )}
        <Button onClick={app.dismissNotice}>Dismiss</Button>
      </div>
    </section>
  )
}

export function App() {
  const app = useApp()
  // `/app?example` (the home page button) starts the fictional example as soon as the list of
  // examples has arrived. The flag is removed first, so a reload does not start it again.
  const { samples, trySample } = app
  useEffect(() => {
    if (!wantsExample() || samples.length === 0) return
    clearExampleFlag()
    void trySample()
  }, [samples, trySample])
  // A step after the call needs a result held by the server. Without one, start at the call.
  const step: Step = app.step >= 3 && !app.state ? (app.call ? 2 : 1) : app.step
  const trace = app.view === 'trace'
  const title = trace ? 'Cost and trace' : TITLES[step]
  let body
  if (trace) body = <TraceView />
  else if (step === 1) body = <CallStep />
  else if (step === 2) body = <FactsStep />
  else if (step === 3) body = <RequirementsStep />
  else if (step === 4) body = <EligibilityStep />
  else if (step === 5) body = <DraftsStep />
  else body = <ExportStep />
  return (
    <Shell title={title}>
      <Notice />
      {app.state?.sample && <SampleBanner sample={app.state.sample} />}
      {app.progress && <ProgressPanel progress={app.progress} />}
      <div inert={app.busy || undefined} aria-busy={app.busy || undefined} className={app.busy ? 'opacity-60' : undefined}>
        {body}
      </div>
    </Shell>
  )
}
