import { useRef, useState } from 'react'
import type { Draft, State } from '../api/client'
import { Chip, Note, StatusBadge } from '../components/Badges'
import { Overview } from '../components/common'
import { FormError, Gate } from '../components/Gate'
import { Button } from '../components/ui/button'
import { TextArea, TextField } from '../components/ui/field'
import { Choice } from '../components/ui/radio'
import { useApp } from '../state'

type Action = 'approve' | 'edit' | 'reject'
interface Edit {
  text: string
  fact_ids: string[]
}
interface Decision {
  action: Action | null
  note: string
  edits: Edit[]
}

const ACTIONS = [
  { value: 'approve', label: 'Approve' },
  { value: 'edit', label: 'Edit' },
  { value: 'reject', label: 'Reject' },
]

function initial(drafts: Draft[], facts: Map<string, string>): Decision[] {
  return drafts.map((d) => ({
    action: null,
    note: '',
    edits: d.sentences.map((s) => ({ text: s.text, fact_ids: s.fact_ids.filter((f) => facts.has(f)) })),
  }))
}

function Cited({ ids, facts }: { ids: string[]; facts: Map<string, string> }) {
  if (!ids.length) return <p className="m-0 mt-1 text-sm text-text-2">No fact cited.</p>
  return (
    <ul className="m-0 mt-1 list-none space-y-1 p-0 text-sm">
      {ids.map((id) => (
        <li key={id}>
          <Chip id={id} /> <span className="text-text-2">{facts.get(id) ?? ''}</span>
        </li>
      ))}
    </ul>
  )
}

function DraftCard({
  n,
  draft,
  facts,
  value,
  onChange,
  missing,
}: {
  n: number
  draft: Draft
  facts: Map<string, string>
  value: Decision
  onChange: (v: Decision) => void
  missing: boolean
}) {
  const factList = [...facts.entries()]
  return (
    <li className="mb-4 list-none rounded-card border border-border bg-card p-4" id={`draft-${n}`}>
      <h3 className="m-0 text-lg font-semibold">
        {n}. {draft.question}
      </h3>
      <div className="mt-3 space-y-3">
        {draft.sentences.map((s, j) =>
          s.unsupported ? (
            <div key={j} className="rounded-[10px] border border-dashed border-unsupported p-3">
              <StatusBadge kind="unsupported" /> {s.text}
              <ul className="my-1 pl-5 text-sm">
                {s.issues.map((x) => (
                  <li key={x}>{x}</li>
                ))}
              </ul>
              <Cited ids={s.fact_ids} facts={facts} />
            </div>
          ) : s.is_gap ? (
            <div key={j} className="rounded-[10px] border border-dashed border-unknown p-3">
              <StatusBadge kind="unknown" word="Missing information" /> {s.text}
              <Cited ids={s.fact_ids} facts={facts} />
            </div>
          ) : (
            <div key={j}>
              {s.text}
              <Cited ids={s.fact_ids} facts={facts} />
            </div>
          ),
        )}
      </div>
      <div className="mt-4">
        <Choice
          legend={`Checkpoint 2: your decision on answer ${n}`}
          options={ACTIONS}
          value={value.action}
          onChange={(a) => onChange({ ...value, action: a as Action })}
          invalid={missing}
        />
      </div>
      {value.action === 'edit' && (
        <div className="mt-3 space-y-4">
          {value.edits.map((e, j) => (
            <div key={j} className="rounded-[10px] border border-border bg-bg p-3">
              <TextArea
                label={`Sentence ${j + 1}`}
                rows={3}
                value={e.text}
                onChange={(ev) =>
                  onChange({ ...value, edits: value.edits.map((x, k) => (k === j ? { ...x, text: ev.target.value } : x)) })
                }
              />
              <fieldset className="mt-2 min-w-0 border-0 p-0">
                <legend className="font-medium">Facts sentence {j + 1} relies on</legend>
                <div className="mt-1 grid gap-1">
                  {factList.map(([id, text]) => (
                    <label key={id} className="flex min-h-11 cursor-pointer items-start gap-2 py-1">
                      <input
                        type="checkbox"
                        className="mt-1 h-5 w-5 shrink-0 accent-accent"
                        checked={e.fact_ids.includes(id)}
                        onChange={(ev) =>
                          onChange({
                            ...value,
                            edits: value.edits.map((x, k) =>
                              k === j
                                ? { ...x, fact_ids: ev.target.checked ? [...x.fact_ids, id] : x.fact_ids.filter((f) => f !== id) }
                                : x,
                            ),
                          })
                        }
                      />
                      <span>
                        <Chip id={id} /> {text}
                      </span>
                    </label>
                  ))}
                </div>
              </fieldset>
            </div>
          ))}
          <p className="m-0 text-sm text-text-2">Empty a sentence to remove it.</p>
        </div>
      )}
      <div className="mt-3">
        <TextField label="Note (optional)" value={value.note} onChange={(e) => onChange({ ...value, note: e.target.value })} />
      </div>
    </li>
  )
}

export function DraftsStep() {
  const app = useApp()
  const state: State | null = app.state
  const facts = new Map((state?.facts ?? []).map((f) => [f.id, f.text]))
  const drafts = state?.drafts ?? []
  const [decisions, setDecisions] = useState<Decision[]>(() => initial(drafts, facts))
  const [error, setError] = useState('')
  const [missing, setMissing] = useState<number | null>(null)
  const errorRef = useRef<HTMLDivElement>(null)
  if (!state) return null

  if (state.phase !== 'checkpoint2') {
    return (
      <Note title="Nothing to review here" kind="informative">
        <Button onClick={() => app.goTo(6)}>Go to the export</Button>
      </Note>
    )
  }

  const submit = () => {
    const answers = []
    for (let i = 0; i < drafts.length; i++) {
      const d = decisions[i]
      if (!d || d.action === null) {
        setMissing(i)
        setError(`Choose Approve, Edit or Reject for answer ${i + 1}. Nothing is automatic.`)
        document.getElementById(`draft-${i + 1}`)?.scrollIntoView({ block: 'center' })
        errorRef.current?.focus({ preventScroll: true })
        return
      }
      const item: { index: number; action: string; note: string; sentences?: Edit[] } = {
        index: i,
        action: d.action,
        note: d.note,
      }
      if (d.action === 'edit') {
        const sentences = d.edits.filter((e) => e.text.trim()).map((e) => ({ text: e.text.trim(), fact_ids: e.fact_ids }))
        if (!sentences.length) {
          setMissing(i)
          setError(`Answer ${i + 1} has no sentence left. Reject it instead.`)
          errorRef.current?.focus({ preventScroll: true })
          return
        }
        item.sentences = sentences
      }
      answers.push(item)
    }
    setError('')
    setMissing(null)
    void app.decide2(answers)
  }

  return (
    <div className="flex flex-col gap-4">
      <Overview state={state} />
      {state.draft_warnings.map((w) => (
        <Note key={w} kind="unknown" role="status" title="Please note">
          {w}
        </Note>
      ))}
      <p className="m-0 text-text-2">
        Each sentence lists the facts it relies on (the F-numbers, with their text). A sentence marked “Unsupported claim” is not
        backed by those facts: it is left out of the export unless you edit it. [MISSING: …] marks information you still need to
        provide.
      </p>
      {drafts.length === 0 ? (
        <Note title="No draft">No answer was drafted for this call.</Note>
      ) : (
        <ol className="m-0 p-0">
          {drafts.map((d, i) => (
            <DraftCard
              key={d.index}
              n={i + 1}
              draft={d}
              facts={facts}
              value={decisions[i] ?? { action: null, note: '', edits: [] }}
              onChange={(v) => {
                setDecisions((all) => all.map((x, k) => (k === i ? v : x)))
                // The message was about this answer: once it is fixed, the message must go too.
                const fixed = v.action !== null && (v.action !== 'edit' || v.edits.some((e) => e.text.trim()))
                if (missing === i && fixed) {
                  setMissing(null)
                  setError('')
                }
              }}
              missing={missing === i}
            />
          ))}
        </ol>
      )}
      <Gate number={2} title="Finish your review">
        <p className="mt-0">
          Nothing is final until you have approved, edited or rejected every answer. Only what you approve or edit goes in the export.
        </p>
        <div ref={errorRef} tabIndex={-1}>
          {error && <FormError>{error}</FormError>}
        </div>
        <div className="mt-2">
          <Button variant="primary" disabled={app.busy} onClick={submit}>
            Finish my review
          </Button>
        </div>
      </Gate>
    </div>
  )
}
