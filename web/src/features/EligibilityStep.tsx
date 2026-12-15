import { useRef, useState } from 'react'
import type { Item, State } from '../api/client'
import { Chip, Note, StatusBadge } from '../components/Badges'
import { Labels, Overview, Quote, Timeline } from '../components/common'
import { FormError, Gate } from '../components/Gate'
import { Button } from '../components/ui/button'
import { Disclosure } from '../components/ui/disclosure'
import { TextField } from '../components/ui/field'
import { Choice } from '../components/ui/radio'
import { useApp } from '../state'

function ItemCard({ item, facts }: { item: Item; facts: Map<string, string> }) {
  const { requirement: r, verdict: v } = item
  return (
    <li className="mb-3 list-none rounded-card border border-border bg-card p-4">
      <div className="flex flex-wrap items-center gap-2">
        <b>{r.id}</b>
        <StatusBadge kind={v.status} />
        <Labels labels={r.labels} />
      </div>
      <Quote>{r.quote}</Quote>
      <p className="m-0 text-sm text-text-2">In short: {r.text}</p>
      {v.reason && <p className="mb-0 mt-2">Why: {v.reason}</p>}
      {v.forced && (
        <p className="mb-0 mt-1 text-sm text-text-2">Set to unknown by a rule: the model cited no valid fact.</p>
      )}
      {v.fact_ids.length > 0 && (
        <ul className="mb-0 mt-2 list-none space-y-1 p-0 text-sm">
          {v.fact_ids.map((id) => (
            <li key={id}>
              <Chip id={id} /> <span className="text-text-2">{facts.get(id) ?? ''}</span>
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

function MissingFacts({ state }: { state: State }) {
  const app = useApp()
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  if (!state.questions.length) return null
  const submit = () => {
    if (!Object.values(answers).some((a) => a.trim())) {
      setError('Write at least one answer first.')
      return
    }
    setError('')
    void app.addAnswers(answers)
  }
  return (
    <section aria-labelledby="missing-title">
      <h2 id="missing-title" className="mb-1 text-xl font-semibold">
        Facts to add ({state.questions.length})
      </h2>
      <Disclosure
        defaultOpen={state.questions.length <= 5}
        title={`Answer the questions FundFit could not decide (${state.questions.length})`}
      >
        <p className="mt-0 text-text-2">
          FundFit could not decide these: a fact is missing. Answer the ones you can. Your answers become new facts, then you analyse
          again (that needs a key, even after an example).
        </p>
        <ul className="m-0 list-none space-y-3 p-0">
          {state.questions.map((m) => (
            <li key={m.requirement_id} className="rounded-card border border-border bg-card p-4">
              <b>{m.requirement_id}</b>
              {m.knockout ? ' · knockout' : m.soft ? ' · preference' : ''}
              <Quote>{m.quote}</Quote>
              <TextField
                label={`${m.question} (optional)`}
                value={answers[m.requirement_id] ?? ''}
                onChange={(e) => setAnswers((a) => ({ ...a, [m.requirement_id]: e.target.value }))}
              />
            </li>
          ))}
        </ul>
        {error && <FormError>{error}</FormError>}
        <div className="mt-3">
          <Button onClick={submit} disabled={app.busy}>
            Add my answers to my facts
          </Button>
        </div>
      </Disclosure>
    </section>
  )
}

export function EligibilityStep() {
  const app = useApp()
  const state = app.state
  const [choice, setChoice] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const errorRef = useRef<HTMLDivElement>(null)
  if (!state) return null

  if (state.phase !== 'checkpoint1') {
    return (
      <div className="flex flex-col gap-4">
        <Overview state={state} />
        <Note title="This step is finished" kind="informative">
          Your decision at checkpoint 1 is recorded.
        </Note>
        <div>
          <Button variant="primary" onClick={() => app.goTo(state.drafts.length && state.status !== 'stopped' ? 5 : 6)}>
            Continue
          </Button>
        </div>
      </div>
    )
  }

  const facts = new Map(state.facts.map((f) => [f.id, f.text]))
  const knock = state.items.filter((i) => i.requirement.kind === 'knockout')
  const other = state.items.filter((i) => i.requirement.kind !== 'knockout')
  const confirm = () => {
    if (choice === null || note.trim().length < 3) {
      setError('Choose Apply or Do not apply, and write a short reason.')
      errorRef.current?.focus()
      return
    }
    setError('')
    void app.decide1(choice as 'apply' | 'do_not_apply', note)
  }

  return (
    <div className="flex flex-col gap-5">
      <Overview state={state} />
      <section aria-labelledby="knock-title">
        <h2 id="knock-title" className="mb-1 text-xl font-semibold">
          Knockout requirements ({knock.length})
        </h2>
        <p className="mt-0 text-text-2">A knockout excludes an applicant who does not meet it. Shown first.</p>
        {knock.length ? (
          <ul className="m-0 p-0">
            {knock.map((i) => (
              <ItemCard key={i.requirement.id} item={i} facts={facts} />
            ))}
          </ul>
        ) : (
          <Note title="No knockout found">No requirement is marked as a knockout.</Note>
        )}
      </section>
      <section aria-labelledby="other-title">
        <h2 id="other-title" className="mb-1 text-xl font-semibold">
          Other requirements ({other.length})
        </h2>
        {other.length ? (
          <ul className="m-0 p-0">
            {other.map((i) => (
              <ItemCard key={i.requirement.id} item={i} facts={facts} />
            ))}
          </ul>
        ) : (
          <Note title="Nothing else to compare">All compared requirements are above.</Note>
        )}
      </section>
      <Timeline state={state} />
      {state.match_warnings.map((w) => (
        <Note key={w} kind="unknown" role="status" title="Please note">
          {w}
        </Note>
      ))}
      <MissingFacts state={state} />
      <Gate number={1} title="Do you apply to this call?">
        <p className="mt-0">The agent never decides this. You do.</p>
        <Choice
          legend="Do you apply?"
          options={[
            { value: 'apply', label: 'Apply' },
            { value: 'do_not_apply', label: 'Do not apply' },
          ]}
          value={choice}
          onChange={setChoice}
          invalid={!!error && choice === null}
        />
        <div className="mt-3">
          <TextField
            label="A short reason (required)"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            aria-invalid={!!error && note.trim().length < 3}
          />
        </div>
        <div ref={errorRef} tabIndex={-1}>
          {error && <FormError>{error}</FormError>}
        </div>
        <div className="mt-3 flex flex-wrap gap-3">
          <Button variant="primary" disabled={app.busy} onClick={confirm}>
            Confirm my decision
          </Button>
          <Button disabled={app.busy} onClick={() => void app.editFacts()}>
            Change my facts and analyse again
          </Button>
        </div>
      </Gate>
    </div>
  )
}
