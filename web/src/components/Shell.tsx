import { Check, ChevronRight, Circle, Lock, ShieldAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '../lib/cn'
import { navigate } from '../route'
import { useApp, type Step } from '../state'
import { Button } from './ui/button'
import { Disclosure } from './ui/disclosure'
import { TextField } from './ui/field'

const FALLBACK_STEPS = ['Call', 'Founder facts', 'Requirements', 'Eligibility', 'Drafts', 'Export']
const GATES: Partial<Record<number, string>> = { 4: 'Checkpoint 1: you decide', 5: 'Checkpoint 2: you decide' }

function Stepper({ steps, current }: { steps: string[]; current: Step }) {
  return (
    <ol aria-label="Steps" className="m-0 mb-4 list-none p-0">
      {steps.map((name, i) => {
        const n = i + 1
        const status = n < current ? 'done' : n === current ? 'current' : 'todo'
        const Icon = status === 'done' ? Check : status === 'current' ? ChevronRight : Circle
        return (
          <li
            key={name}
            aria-current={status === 'current' ? 'step' : undefined}
            className={cn(
              'my-1 flex min-h-11 items-start gap-2 rounded-[10px] border px-3 py-2',
              status === 'current' ? 'border-accent bg-bg font-semibold' : 'border-transparent',
              status === 'todo' ? 'text-text-2' : 'text-text',
            )}
          >
            <Icon aria-hidden="true" size={18} className="mt-0.5 shrink-0 text-accent-soft" />
            <span>
              {n}. {name}
              {GATES[n] && (
                <span className="flex items-center gap-1 text-sm font-normal text-accent-soft">
                  <Lock aria-hidden="true" size={12} /> {GATES[n]}
                </span>
              )}
              <span className="sr-only"> ({status === 'done' ? 'done' : status === 'current' ? 'current step' : 'not yet'})</span>
            </span>
          </li>
        )
      })}
    </ol>
  )
}

function Menu() {
  const app = useApp()
  const providers = app.config?.providers ?? ['groq', 'openrouter', 'gemini']
  return (
    <div className="flex flex-col gap-3">
      <Button onClick={() => app.setView(app.view === 'trace' ? 'app' : 'trace')}>
        {app.view === 'trace' ? 'Back to the application' : 'Cost and trace'}
      </Button>
      <Disclosure title="Use your own free API key (optional)">
        <p className="mt-0 text-sm text-text-2">
          Kept in this page's memory only. It is never saved, never put in a link and never logged, and it is only sent to the provider you choose.
        </p>
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 font-medium">
            Provider
            <select className="field" value={app.ownProvider} onChange={(e) => app.setOwn(e.target.value, app.ownKey)}>
              {providers.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
          <TextField
            label="Key"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={app.ownKey}
            onChange={(e) => app.setOwn(app.ownProvider, e.target.value)}
          />
        </div>
      </Disclosure>
      <Button onClick={() => void app.startOver()}>Start over</Button>
      <Button variant="ghost" asChild>
        <a
          href="/"
          onClick={(e) => {
            if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return
            e.preventDefault()
            navigate('/')
          }}
        >
          About FundFit (home page)
        </a>
      </Button>
    </div>
  )
}

export function Shell({ title, children }: { title: string; children: ReactNode }) {
  const app = useApp()
  const steps = app.config?.steps ?? FALLBACK_STEPS
  const cost = app.state?.cost
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[19rem_1fr]">
      <a
        href="#main"
        className="sr-only-focusable z-10 m-2 rounded-[10px] bg-accent px-4 py-2 font-semibold text-on-accent"
      >
        Skip to the main content
      </a>
      <aside className="hidden border-r border-border bg-card p-4 lg:block" aria-label="Navigation">
        {/* Stays on screen while a long step scrolls: the person keeps seeing where they are. */}
        <div className="sticky top-4 max-h-[calc(100vh-2rem)] overflow-y-auto">
          <div className="mb-3 text-2xl font-bold">
            Fund<span className="text-accent-soft">Fit</span>
          </div>
          <nav aria-label="Progress">
            <Stepper steps={steps} current={app.step} />
          </nav>
          <Menu />
        </div>
      </aside>
      <div className="min-w-0 p-3 sm:p-5">
        <header className="mb-4 rounded-card border border-border bg-card px-4 py-2">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <h1 id="page-title" tabIndex={-1} className="m-0 text-xl font-semibold outline-offset-4">
              {title}
            </h1>
            <div className="flex items-center gap-3 text-text-2">
              <span className="lg:hidden">
                Step {app.step} of {steps.length}
              </span>
              <span>
                Calls <b className="text-text">{cost?.calls ?? 0}</b> · Tokens{' '}
                <b className="text-text">{(cost?.total_tokens ?? 0).toLocaleString('en')}</b>
              </span>
            </div>
          </div>
          <div className="lg:hidden" aria-hidden="true">
            <div className="mt-2 h-1.5 rounded-full bg-border">
              <div className="h-1.5 rounded-full bg-accent" style={{ width: `${(app.step / steps.length) * 100}%` }} />
            </div>
          </div>
        </header>
        <aside
          aria-label="Warning about data"
          className="mb-4 flex items-start gap-2 rounded-card border border-unknown bg-bg px-4 py-2 text-sm"
        >
          <ShieldAlert aria-hidden="true" size={18} className="mt-0.5 shrink-0 text-unknown" />
          <span>
            <b className="text-unknown">Warning.</b>{' '}
            {app.config?.banner ??
              'Demo data only. Free AI providers may use inputs to improve their models. Do not enter personal data.'}
          </span>
        </aside>
        <div className="mb-4 lg:hidden">
          <Disclosure title="Menu: cost, your own key, start over">
            <Menu />
          </Disclosure>
        </div>
        <main id="main" className="min-w-0">
          {children}
        </main>
      </div>
    </div>
  )
}
