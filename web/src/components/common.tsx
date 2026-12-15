import { CalendarPlus, Coins, LoaderCircle } from 'lucide-react'
import { useEffect, useRef, type ReactNode } from 'react'
import type { Cost, Req, State } from '../api/client'
import { cn } from '../lib/cn'
import { parseMarkdown } from '../lib/markdown'
import { useApp, type Progress } from '../state'
import { StatusBadge, Tag } from './Badges'
import { Button } from './ui/button'

export function Card({ className, children, ...rest }: { className?: string; children: ReactNode } & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn('rounded-card border border-border bg-card p-4', className)} {...rest}>
      {children}
    </div>
  )
}

export function Overview({ state }: { state: State }) {
  if (!state.metrics.length) return null
  return (
    <>
      <ul className="m-0 mb-4 grid list-none grid-cols-2 gap-3 p-0 md:grid-cols-4" aria-label="Counts for this call">
        {state.metrics.map((m) => (
          <li key={m.label} className="rounded-card border border-border bg-card px-4 py-3">
            <div className="text-sm text-text-2">{m.label}</div>
            <div className="text-3xl font-bold leading-tight">{m.value}</div>
            <div className="text-sm text-text-2">{m.hint}</div>
          </li>
        ))}
      </ul>
      <section aria-labelledby="summary-title" className="mb-4 rounded-card border border-accent bg-card px-4 py-3">
        <h2 id="summary-title" className="m-0 text-base font-semibold text-accent-soft">
          Summary (counts only)
        </h2>
        <p className="my-1">{state.summary}</p>
        <p className="m-0 text-sm text-text-2">Written by code from the numbers above. It gives no advice: the decision is yours.</p>
      </section>
    </>
  )
}

/** Shown on every screen while the result on screen was computed ahead of time (not a live run). */
export function SampleBanner({ sample }: { sample: NonNullable<State['sample']> }) {
  return (
    <aside
      aria-label="Precomputed example notice"
      className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-card border border-preference bg-card px-4 py-2 text-sm sm:sticky sm:top-0 sm:z-10 sm:shadow-[0_0_0_6px_var(--color-bg)]"
    >
      <StatusBadge kind="preference" word="Precomputed example" />
      <span>
        Computed on {sample.generated} with {sample.models.join(', ')}. Not a live run: no model is called now. You still make
        both decisions yourself.
      </span>
    </aside>
  )
}

/** Words next to a requirement: the kind, informative or preference (icon and word), the agreement. */
export function Labels({ labels }: { labels: Req['labels'] }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      {labels.map((l) =>
        l.startsWith('Informative') ? (
          <StatusBadge key={l} kind="informative" word={l} />
        ) : l.startsWith('Preference') ? (
          <StatusBadge key={l} kind="preference" word={l} />
        ) : (
          <Tag key={l}>{l}</Tag>
        ),
      )}
    </span>
  )
}

export function Quote({ children }: { children: ReactNode }) {
  return <blockquote className="my-2 ml-0 border-l-[3px] border-accent py-0.5 pl-3">{children}</blockquote>
}

export function ProgressPanel({ progress }: { progress: Progress }) {
  const u = progress.usage
  const ref = useRef<HTMLElement>(null)
  // The panel sits at the top of the page, but "Analyse the call" is at the bottom of a long form:
  // without this the page seems to do nothing while the analysis runs.
  useEffect(() => {
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    ref.current?.scrollIntoView({ block: 'center', behavior: reduced ? 'auto' : 'smooth' })
  }, [])
  return (
    <section ref={ref} role="status" aria-live="polite" className="rounded-card border border-accent bg-card p-4">
      <h2 className="m-0 flex items-center gap-2 text-lg font-semibold">
        <LoaderCircle aria-hidden="true" className="motion-safe:animate-spin" size={20} />
        {progress.title}…
      </h2>
      <ol className="my-2 list-none space-y-1 p-0">
        {progress.lines.map((l, i) => (
          <li key={i}>{l}</li>
        ))}
      </ol>
      <p className="m-0 text-sm text-text-2">
        {u ? `${u.calls} model calls · ${u.total_tokens.toLocaleString('en')} tokens · ${u.elapsed_s} s` : 'Starting…'}
      </p>
      <p className="mb-0 mt-2 text-sm text-text-2">
        A live analysis takes about 1 to 5 minutes on free models, mostly waiting for their rate limits. Your call and facts stay on this page if something goes wrong.
      </p>
    </section>
  )
}

export function CostPanel({ cost, sample }: { cost: Cost; sample?: State['sample'] }) {
  const tokens = cost.total_tokens.toLocaleString('en')
  return (
    <section aria-labelledby="cost-title" className="rounded-card border border-border bg-card p-4">
      <h2 id="cost-title" className="m-0 flex items-center gap-2 text-lg font-semibold">
        <Coins aria-hidden="true" size={20} /> Cost of this run
      </h2>
      {sample && (
        <p className="mb-0 mt-2 text-text-2">
          Precomputed example: no model was called in this session. It was computed on {sample.generated} with {sample.models.join(', ')}.
        </p>
      )}
      <dl className="my-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-text-2">Model calls</dt>
        <dd className="m-0 font-semibold">{cost.calls}</dd>
        <dt className="text-text-2">Tokens</dt>
        <dd className="m-0 font-semibold">
          {tokens} <span className="font-normal text-text-2">({cost.prompt_tokens.toLocaleString('en')} sent, {cost.completion_tokens.toLocaleString('en')} written)</span>
        </dd>
        <dt className="text-text-2">Replies from the cache</dt>
        <dd className="m-0 font-semibold">{cost.cache_hits}</dd>
        <dt className="text-text-2">Failed calls</dt>
        <dd className="m-0 font-semibold">{cost.errors}</dd>
        <dt className="text-text-2">Time</dt>
        <dd className="m-0 font-semibold">{cost.elapsed_s == null ? 'none' : `${cost.elapsed_s} s`}</dd>
        {cost.budget && (
          <>
            <dt className="text-text-2">Call budget</dt>
            <dd className="m-0 font-semibold">
              {cost.budget.remaining} of {cost.budget.max_calls} left
            </dd>
          </>
        )}
      </dl>
      <h3 className="m-0 text-base font-semibold">Models used</h3>
      {cost.models.length ? (
        <ul className="my-1 pl-5">
          {cost.models.map((m) => (
            <li key={`${m.provider}/${m.model}`}>
              {m.provider} · <span className="font-mono text-sm">{m.model}</span>: {m.calls} calls{m.cache_hits ? `, ${m.cache_hits} from the cache` : ''}
            </li>
          ))}
        </ul>
      ) : (
        <p className="my-1 text-text-2">None in this session.</p>
      )}
      <p className="mb-0 mt-3 text-sm text-text-2">
        Every plan used is free (no card, no credit): a run costs 0 EUR while the free limits hold.
      </p>
    </section>
  )
}

/** Key dates as a short timeline: date, days left (counted by code), the quote it comes from. */
export function Timeline({ state }: { state: State }) {
  const app = useApp()
  const dates = state.key_dates
  if (!dates.length && !state.informative.length) return null
  const readIds = new Set(dates.map((d) => d.requirement_id))
  const unread = state.informative.filter((r) => !readIds.has(r.id))
  return (
    <section aria-labelledby="dates-title">
      <h2 id="dates-title" className="mb-1 text-xl font-semibold">
        Key dates (informative)
      </h2>
      <p className="mt-0 text-text-2">
        Shown for your information. They are not compared with your facts. Days left are counted by code from today: check the hour and the time zone in the quote.
      </p>
      <ol className="relative m-0 list-none border-l-2 border-border pl-5">
        {dates.map((d) => (
          <li key={`${d.requirement_id}-${d.start}`} className={cn('relative mb-3', !d.upcoming && 'opacity-80')}>
            <span aria-hidden="true" className="absolute -left-[1.62rem] top-2 h-3 w-3 rounded-full border-2 border-accent bg-bg" />
            <div className="flex flex-wrap items-center gap-2">
              <strong>{d.words}</strong>
              <span className="rounded-full border border-border px-2 text-sm">{d.days_label}</span>
              {d.deadline ? <StatusBadge kind="informative" /> : <Tag>in {d.requirement_id}</Tag>}
            </div>
            <div className="text-text-2">{d.quote}</div>
          </li>
        ))}
        {unread.map((r) => (
          <li key={r.id} className="relative mb-3">
            <span aria-hidden="true" className="absolute -left-[1.62rem] top-2 h-3 w-3 rounded-full border-2 border-border bg-bg" />
            <StatusBadge kind="informative" /> <span className="text-text-2">{r.quote}</span>
            <div className="text-sm text-text-2">FundFit could not read a date in this sentence: check it yourself.</div>
          </li>
        ))}
      </ol>
      {state.ics_available && (
        <Button asChild>
          <a href={app.fileUrl('dates.ics')} download>
            <CalendarPlus aria-hidden="true" size={18} /> Add the coming dates to my calendar (.ics)
          </a>
        </Button>
      )}
    </section>
  )
}

/** The export, rendered from its Markdown as plain text nodes (no raw HTML anywhere). */
export function MarkdownView({ text }: { text: string }) {
  let tables = 0
  return (
    <article className="rounded-card border border-border bg-card p-4" aria-label="Preview of the export">
      {parseMarkdown(text).map((b, i) => {
        switch (b.type) {
          case 'heading':
            return b.level === 1 ? (
              <h3 key={i} className="mb-2 mt-0 text-2xl font-bold">{b.text}</h3>
            ) : b.level === 2 ? (
              <h4 key={i} className="mb-1 mt-5 text-xl font-semibold">{b.text}</h4>
            ) : (
              <h5 key={i} className="mb-1 mt-4 text-base font-semibold">{b.text}</h5>
            )
          case 'paragraph':
            return (
              <p key={i} className={cn('my-2', b.italic && 'italic text-text-2')}>
                {b.text}
              </p>
            )
          case 'list':
            return (
              <ul key={i} className="my-2 pl-5">
                {b.items.map((t, j) => (
                  <li key={j}>{t}</li>
                ))}
              </ul>
            )
          case 'table': {
            tables += 1
            return (
              <div key={i} className="my-3 overflow-x-auto" role="region" tabIndex={0} aria-label={`Table ${tables} in the export`}>
                <table className="w-full border-collapse text-left text-sm">
                  <thead>
                    <tr>
                      {b.head.map((h, j) => (
                        <th key={j} scope="col" className="border-b border-border px-2 py-1">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {b.rows.map((row, j) => (
                      <tr key={j}>
                        {row.map((c, k) => (
                          <td key={k} className="border-b border-border px-2 py-1 align-top">{c}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          }
        }
      })}
    </article>
  )
}
