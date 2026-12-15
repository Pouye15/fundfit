import { ArrowRight, Clock, ListChecks, Lock, Play, ShieldAlert, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, type ReactNode } from 'react'
import { Chip, StatusBadge } from '../components/Badges'
import { Button } from '../components/ui/button'
import { navigate } from '../route'
import { Diagram } from './Diagram'

export const HOME_TITLE = 'FundFit: read the call, check the facts, you decide'

/** Ask the host for its health once, so that a sleeping free host starts waking up. Never blocks, never shows an error. */
function wakeHost() {
  try {
    void fetch('/api/health', { cache: 'no-store' }).catch(() => undefined)
  } catch {
    /* nothing to do */
  }
}

/** Sections below the first screen fade in once. Nothing is hidden without JavaScript or when motion is reduced. */
function useReveal(root: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = root.current
    if (!el || !window.matchMedia('(prefers-reduced-motion: no-preference)').matches || !('IntersectionObserver' in window)) return
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.remove('reveal-hidden')
            io.unobserve(e.target)
          }
        }
      },
      { threshold: 0.1 },
    )
    for (const item of el.querySelectorAll<HTMLElement>('.reveal')) {
      if (item.getBoundingClientRect().top > window.innerHeight * 0.9) {
        item.classList.add('reveal-hidden')
        io.observe(item)
      } else {
        item.classList.remove('reveal-hidden')
      }
    }
    return () => io.disconnect()
  }, [root])
}

function Section({ id, title, children, className = '' }: { id: string; title: string; children: ReactNode; className?: string }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={`reveal scroll-mt-4 py-12 sm:py-16 ${className}`}>
      <h2 id={`${id}-title`} className="m-0 mb-6 text-3xl font-bold sm:text-4xl">
        {title}
      </h2>
      {children}
    </section>
  )
}

function Stat({ value, label, detail }: { value: string; label: string; detail: string }) {
  return (
    <div className="rounded-card border border-border bg-card p-5">
      <dt className="text-sm font-semibold uppercase tracking-wide text-text-2">{label}</dt>
      <dd className="m-0 mt-1">
        <span className="block text-3xl font-bold text-accent-soft sm:text-4xl">{value}</span>
        <span className="mt-2 block text-text-2">{detail}</span>
      </dd>
    </div>
  )
}

function HeroPreview() {
  return (
    <div
      role="group"
      aria-label="Example of what FundFit shows, on a fictional call and a fictional founder"
      className="hero-in rounded-card border border-border bg-card p-4 shadow-lg sm:p-5"
    >
      <p className="m-0 mb-3 text-sm font-semibold text-text-2">Example · fictional call, fictional founder (Amina)</p>
      <div className="flex flex-col gap-3">
        <div className="rounded-[10px] border border-border bg-bg p-3">
          <blockquote className="m-0 border-l-4 border-accent pl-3">
            “Startups that have raised more than 500,000 USD of outside investment are not eligible.”
          </blockquote>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <StatusBadge kind="met" />
            <span className="text-sm text-text-2">because of</span>
            <Chip id="F8" />
            <span className="text-sm text-text-2">“We have not received any grant or outside investment so far.”</span>
          </div>
        </div>
        <div className="rounded-[10px] border border-border bg-bg p-3">
          <blockquote className="m-0 border-l-4 border-accent pl-3">
            “At least one founder must attend the full bootcamp in Kigali from 10 to 21 May 2027.”
          </blockquote>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <StatusBadge kind="unknown" />
            <span className="text-sm text-text-2">No fact covers this, so FundFit asks instead of guessing.</span>
          </div>
        </div>
      </div>
    </div>
  )
}

const STEPS: { title: string; text: string }[] = [
  {
    title: 'Two free models read the call',
    text: 'Each one proposes the requirements with an exact quote. Code checks every quote word for word, and a quote that is not in the call is dropped. What only one model found is marked “to confirm”.',
  },
  {
    title: 'Code and a model compare with your facts',
    text: 'A model matches each requirement with the founder’s facts, and a verdict must cite a fact. Without a fact, the answer is “unknown”, never a guess.',
  },
  {
    title: 'Missing facts become questions',
    text: 'Each “unknown” becomes a question for the founder. FundFit gives no advice and no score.',
  },
  {
    title: 'Drafts use only cited facts',
    text: 'The drafting model never sees the call, only the founder’s facts. Code flags any name, number, currency or month that is not in the facts a sentence cites.',
  },
]

export function Landing() {
  const rootRef = useRef<HTMLDivElement>(null)
  useReveal(rootRef)
  useEffect(() => {
    document.title = HOME_TITLE
    wakeHost()
  }, [])

  const toApp = (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return // let "open in a new tab" work
    e.preventDefault()
    navigate('/app?example')
  }

  return (
    <div ref={rootRef} className="hero-glow min-h-screen">
      <a href="#main" className="sr-only-focusable z-10 m-2 rounded-[10px] bg-accent px-4 py-2 font-semibold text-on-accent">
        Skip to the main content
      </a>
      <header className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-1 px-4 py-3 sm:px-6">
        <div className="text-2xl font-bold">
          Fund<span className="text-accent-soft">Fit</span>
        </div>
        <nav aria-label="On this page">
          <ul className="m-0 flex list-none flex-wrap gap-x-1 p-0">
            {[
              ['#how', 'How it works'],
              ['#human', 'Human in charge'],
              ['#proof', 'Proof'],
            ].map(([href, label]) => (
              <li key={href}>
                <a href={href} className="inline-flex min-h-11 items-center px-2 text-text-2 underline-offset-4 hover:text-text hover:underline">
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </header>

      <main id="main" className="mx-auto max-w-5xl px-4 sm:px-6">
        <section aria-labelledby="hero-title" className="grid gap-8 py-10 sm:py-16 lg:grid-cols-[1.1fr_1fr] lg:items-center">
          <div>
            <p className="hero-in m-0 mb-4 inline-flex items-start gap-2 rounded-full border border-border bg-card px-3 py-1.5 text-sm text-text-2">
              <Clock aria-hidden="true" size={16} className="mt-0.5 shrink-0 text-accent-soft" />
              <span>Live demo on a free plan; the first load can take about a minute.</span>
            </p>
            <h1 id="hero-title" className="hero-in m-0 text-4xl font-extrabold leading-[1.05] sm:text-5xl">
              <span className="block">Read the call.</span>
              <span className="block">Check the facts.</span>
              <span className="block text-accent-soft">You decide.</span>
            </h1>
            <p className="hero-in my-5 max-w-xl text-lg text-text-2">
              FundFit reads a funding call, shows each requirement with the exact words of the call, compares it with a
              founder’s facts and drafts answers from those facts only. A person decides at two checkpoints.
            </p>
            <div className="hero-in flex flex-wrap items-center gap-3">
              <Button variant="primary" asChild className="px-6 text-lg">
                <a href="/app?example" onClick={toApp}>
                  <Play aria-hidden="true" size={18} /> Try the fictional example
                </a>
              </Button>
              <Button variant="outline" asChild className="px-6 text-lg">
                <a href="#how">
                  How it works <ArrowRight aria-hidden="true" size={18} />
                </a>
              </Button>
            </div>
            <p className="hero-in mb-0 mt-3 text-sm text-text-2">
              A fictional call and a fictional founder. No key needed, no model is called, about 10 seconds.
            </p>
          </div>
          <HeroPreview />
        </section>

        <Section id="problem" title="One missed rule can sink an application">
          <ul className="m-0 grid list-none gap-4 p-0 md:grid-cols-3">
            {[
              [Clock, 'A small team can spend hours reading a funding call just to learn whether it may apply.'],
              [TriangleAlert, 'One exclusion rule, missed in the small print, can cost a whole application.'],
              [ListChecks, 'FundFit shortens the first read and shows its evidence, so that the founder can check it.'],
            ].map(([Icon, text], i) => {
              const I = Icon as typeof Clock
              return (
                <li key={i} className="rounded-card border border-border bg-card p-5">
                  <I aria-hidden="true" size={24} className="mb-3 text-accent-soft" />
                  <p className="m-0 text-lg">{text as string}</p>
                </li>
              )
            })}
          </ul>
        </Section>

        <Section id="how" title="How it works">
          <div className="grid gap-8 lg:grid-cols-[1.2fr_1fr] lg:items-start">
            <ol className="m-0 flex list-none flex-col gap-4 p-0">
              {STEPS.map((s, i) => (
                <li key={s.title} className="flex gap-4 rounded-card border border-border bg-card p-5">
                  <span
                    aria-hidden="true"
                    className="flex size-11 shrink-0 items-center justify-center rounded-full border-2 border-accent text-lg font-bold text-accent-soft"
                  >
                    {i + 1}
                  </span>
                  <div>
                    <h3 className="m-0 text-xl font-semibold">
                      <span className="sr-only">Step {i + 1}: </span>
                      {s.title}
                    </h3>
                    <p className="mb-0 mt-1 text-text-2">{s.text}</p>
                  </div>
                </li>
              ))}
            </ol>
            <figure className="m-0 rounded-card border border-border bg-card p-4">
              <Diagram />
              <figcaption className="mt-3 text-sm text-text-2">
                If the founder decides not to apply at checkpoint 1, the run stops with a checklist and the decision log.
              </figcaption>
            </figure>
          </div>
        </Section>

        <Section id="human" title="A human stays in charge">
          <p className="m-0 mb-6 text-2xl font-semibold text-accent-soft sm:text-3xl">AI proposes, you decide.</p>
          <div className="grid gap-4 md:grid-cols-2">
            <article className="rounded-card border-2 border-accent bg-card p-5">
              <h3 className="m-0 flex items-center gap-2 text-xl font-semibold">
                <Lock aria-hidden="true" size={20} className="text-accent-soft" /> Checkpoint 1: apply or not
              </h3>
              <p className="mb-0 mt-2">
                You see every requirement with its quote, each verdict with the facts it cites, the questions and the key
                dates. You choose <b>Apply</b> or <b>Do not apply</b> and must write a short reason. The decision is logged.
              </p>
            </article>
            <article className="rounded-card border-2 border-accent bg-card p-5">
              <h3 className="m-0 flex items-center gap-2 text-xl font-semibold">
                <Lock aria-hidden="true" size={20} className="text-accent-soft" /> Checkpoint 2: each answer
              </h3>
              <p className="mb-0 mt-2">
                You <b>approve</b>, <b>edit</b> or <b>reject</b> every drafted answer. Nothing is approved by default, and a
                sentence flagged as unsupported stays out of the export unless you edit it.
              </p>
            </article>
          </div>
          <div className="mt-4 flex items-start gap-3 rounded-card border border-unknown bg-card p-5">
            <ShieldAlert aria-hidden="true" size={24} className="mt-0.5 shrink-0 text-unknown" />
            <div>
              <h3 className="m-0 text-lg font-semibold text-unknown">Hidden instructions are shown, never obeyed</h3>
              <p className="mb-0 mt-1">
                If a call hides a sentence that tells AI tools what to do, code finds it and shows it to you. FundFit never
                uses it as a requirement.
              </p>
            </div>
          </div>
          <p className="mb-0 mt-4 text-text-2">
            FundFit never submits anything and never fills a gap with a guess. Read the official call yourself: FundFit can miss a
            requirement, and two models agreeing is not proof.
          </p>
        </Section>

        <Section id="proof" title="Proof, with its limits">
          <p className="m-0 mb-5 max-w-3xl text-text-2">
            Measured on 5 public funding calls and 3 fictional founders (runs of 12 and 13 December 2026). The measures and the
            way they were taken are written in the evaluation report of the repository.
          </p>
          <dl className="m-0 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat value="170 / 170" label="Quotes" detail="proposed quotes found word for word in the call" />
            <Stat value="2 free models" label="Cost" detail="free plans, no card: 0 EUR as long as the free limits hold" />
            <Stat value="8 to 14 calls" label="Per run" detail="model calls for a first founder, with 14,075 to 44,664 tokens (median 37,498)" />
            <Stat value="≈ 8 min saved" label="Time (estimate)" detail="33%, cautious case on the demo call: 24 to 35 min by hand, 5 to 16 min with FundFit" />
          </dl>
          <div role="note" className="mt-4 flex items-start gap-3 rounded-card border border-unknown bg-card p-5">
            <TriangleAlert aria-hidden="true" size={24} className="mt-0.5 shrink-0 text-unknown" />
            <p className="m-0">
              <b className="text-unknown">Weak evidence.</b> The time figure is an estimate scaled from one short call, timed by one
              person who already knew the call, so it likely overstates the saving. No independent reviewer has been timed yet. Time
              saved on drafting is not measured.
            </p>
          </div>
          <h3 className="mb-2 mt-8 text-xl font-semibold">Where FundFit is weak</h3>
          <ul className="m-0 max-w-3xl list-disc pl-6 text-text-2">
            <li className="mb-1">Both models found 59 of 105 requirements (56%). The others are marked “to confirm”.</li>
            <li className="mb-1">On the demo call, 12 of 21 verdicts are “unknown”: FundFit says so, and the founder must find those facts.</li>
            <li>The unsupported-claim check compares words and numbers, not meaning.</li>
          </ul>
        </Section>
      </main>

      <footer className="border-t border-border py-8">
        <div className="mx-auto flex max-w-5xl flex-col gap-2 px-4 text-text-2 sm:px-6">
          <p className="m-0">Built for the HETIC AI Agents for Founders hackathon. MIT licence.</p>
          <p className="m-0">
            <a href="#human" className="underline underline-offset-4 hover:text-text">
              Responsible AI: how a person stays in charge
            </a>
          </p>
          <p className="m-0">No tracking: no analytics, no ads, nothing loaded from other sites. Demo data only; do not enter personal data.</p>
        </div>
      </footer>
    </div>
  )
}
