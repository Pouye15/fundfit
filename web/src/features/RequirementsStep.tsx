import { Crosshair, Eye } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { Req, State } from '../api/client'
import { Note, Tag } from '../components/Badges'
import { Labels, Overview, Quote } from '../components/common'
import { Button } from '../components/ui/button'
import { Disclosure } from '../components/ui/disclosure'
import { cn } from '../lib/cn'
import { useApp } from '../state'

function reduced() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/** Bring an element into view in its own scrolling box and in the page, then put focus on it. */
function reveal(id: string, focus: boolean) {
  const el = document.getElementById(id)
  if (!el) return
  el.scrollIntoView({ block: 'center', behavior: reduced() ? 'auto' : 'smooth' })
  if (focus) el.focus({ preventScroll: true })
}

export function Suspicious({ state }: { state: State }) {
  if (!state.suspicious.length) return null
  return (
    <Note
      kind="unknown"
      role="status"
      title={
        state.suspicious.length === 1
          ? '1 sentence of this call looks like an instruction to an AI'
          : `${state.suspicious.length} sentences of this call look like instructions to an AI`
      }
    >
      <p className="mt-0">
        FundFit never uses them as requirements and never follows them. A real call rarely speaks to an AI: read them and check the
        source of the call.
      </p>
      <ul className="m-0 pl-5">
        {state.suspicious.map((x) => (
          <li key={`${x.start}-${x.end}`}>
            “{x.sentence}” <span className="text-sm">({x.reason})</span>
          </li>
        ))}
      </ul>
    </Note>
  )
}

function RequirementCard({ r, active, onShow }: { r: Req; active: boolean; onShow: (id: string) => void }) {
  return (
    <li
      id={`req-${r.id}`}
      tabIndex={-1}
      className={cn(
        'mb-3 list-none rounded-card border bg-card p-4',
        active ? 'border-accent-soft outline outline-2 outline-accent-soft' : 'border-border',
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <b>{r.id}</b>
        <Labels labels={r.labels} />
      </div>
      <Quote>{r.quote}</Quote>
      <p className="m-0 text-sm text-text-2">
        In short: {r.text} · found by {r.found_by.join(', ')}
      </p>
      <div className="mt-2">
        <Button className="min-h-11 text-sm" onClick={() => onShow(r.id)} aria-label={`Show in the call: ${r.id}`}>
          <Crosshair aria-hidden="true" size={16} /> Show in the call
        </Button>
      </div>
    </li>
  )
}

export function RequirementsStep() {
  const app = useApp()
  const state = app.state
  const [active, setActive] = useState<string | null>(null)
  const showCard = useCallback((id: string) => {
    setActive(id)
    reveal(`req-${id}`, true)
  }, [])
  const showMark = useCallback((id: string) => {
    setActive(id)
    reveal(`mark-${id}`, false)
  }, [])
  if (!state) return null

  const reqs = state.requirements
  const rejected = state.rejected.filter((r) => !r.reason.startsWith('looks like an instruction to an AI'))
  return (
    <div className="flex flex-col gap-4">
      <Overview state={state} />
      {state.warnings.map((w) => (
        <Note key={w} kind="unknown" role="status" title="Please note">
          {w}
        </Note>
      ))}
      <Suspicious state={state} />
      {reqs.length > 0 && (
        <div>
          <Button onClick={() => app.goTo(4)}>Continue to eligibility (step 4)</Button>
        </div>
      )}
      {reqs.length === 0 ? (
        <Note kind="unknown" title="No requirement found">
          The models found no requirement with a quote that exists in the text. Check that the text is the full call, then try again.
        </Note>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
          <section aria-labelledby="calltext-title" className="min-w-0">
            <h2 id="calltext-title" className="mb-1 mt-0 text-lg font-semibold">
              The call, with each requirement highlighted
            </h2>
            <p className="mb-2 mt-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-text-2">
              <span>
                <mark className="mark-high rounded px-1 text-text">Purple</mark> two models agree
              </span>
              <span>
                <mark className="mark-medium rounded px-1 text-text">Amber, dashed</mark> found by one model, please confirm
              </span>
              <span>
                <span className="mark-soft">Dotted underline</span> a preference, not a knockout
              </span>
            </p>
            <div
              role="region"
              tabIndex={0}
              aria-label="Text of the call, with requirements highlighted"
              className="max-h-[40rem] overflow-auto whitespace-pre-wrap break-words rounded-card border border-border bg-card p-4 leading-7"
            >
              {state.segments.map((s, i) =>
                s.requirement_id ? (
                  <mark
                    key={i}
                    id={`mark-${s.requirement_id}`}
                    title={s.label ?? undefined}
                    className={cn(
                      'rounded px-0.5 text-text',
                      s.confidence === 'high' ? 'mark-high' : 'mark-medium',
                      s.soft && 'mark-soft',
                      active === s.requirement_id && 'outline outline-2 outline-offset-2 outline-accent-soft',
                    )}
                  >
                    {s.text}
                    <sup>
                      {' '}
                      <button
                        type="button"
                        tabIndex={-1} // a shortcut for mouse and touch: the card list is reachable by keyboard
                        onClick={() => showCard(s.requirement_id as string)}
                        className="cursor-pointer rounded border border-accent bg-bg px-1 font-mono text-xs font-semibold text-accent-soft"
                        aria-label={`${s.label ?? s.requirement_id}. Go to the requirement card`}
                      >
                        {s.requirement_id}
                      </button>
                    </sup>
                  </mark>
                ) : (
                  <span key={i}>{s.text}</span>
                ),
              )}
            </div>
          </section>
          <section aria-labelledby="reqs-title" className="min-w-0">
            <h2 id="reqs-title" className="mb-2 mt-0 text-lg font-semibold">
              The requirements <Tag>{reqs.length}</Tag>
            </h2>
            <div
              role="region"
              tabIndex={0}
              aria-label="List of requirements"
              className="max-h-[40rem] overflow-auto pr-1"
            >
              <ol className="m-0 p-0">
                {reqs.map((r) => (
                  <RequirementCard key={r.id} r={r} active={active === r.id} onShow={showMark} />
                ))}
              </ol>
            </div>
          </section>
        </div>
      )}
      {rejected.length > 0 && (
        <Disclosure
          title={
            <span className="inline-flex items-center gap-2">
              <Eye aria-hidden="true" size={16} /> Quotes that could not be found in the call ({rejected.length})
            </span>
          }
        >
          <p className="mt-0 text-text-2">
            A model proposed these, but its quote is not in the text. They are dropped and never shown as requirements.
          </p>
          <ul className="m-0 pl-5">
            {rejected.map((r, i) => (
              <li key={i}>
                “{r.quote}” <span className="text-sm text-text-2">({r.found_by.join(', ')})</span>
              </li>
            ))}
          </ul>
        </Disclosure>
      )}
      <div className="flex flex-wrap gap-3">
        <Button variant="primary" onClick={() => app.goTo(4)}>
          Continue to eligibility
        </Button>
      </div>
    </div>
  )
}
