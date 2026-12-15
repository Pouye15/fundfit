import { KeyRound } from 'lucide-react'
import { Note } from '../components/Badges'
import { Button } from '../components/ui/button'
import { TextArea, TextField } from '../components/ui/field'
import { useApp } from '../state'

function numberOrNull(value: string): number | null {
  if (value.trim() === '') return null
  const n = Number(value)
  return Number.isFinite(n) && n >= 0 ? Math.floor(n) : null
}

export function FactsStep() {
  const app = useApp()
  const { form, config, founders } = app
  const noKey = !!config && !config.live_available && !app.ownKey.trim()
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        void app.analyse()
      }}
    >
      <p className="m-0 text-text-2">
        Call: <b className="text-text">{app.call?.name ?? app.inputs.name}</b>
        {app.call && ` · ${app.call.characters.toLocaleString('en')} characters read`}. Drafts can use only what you write here. Use
        invented or demo data: the free AI providers may keep what they receive.
      </p>
      {app.call?.preview && (
        <details className="rounded-[10px] border border-border bg-card px-3 py-2">
          <summary className="min-h-11 cursor-pointer py-2 font-semibold">Preview of the text</summary>
          <pre className="m-0 whitespace-pre-wrap break-words font-sans text-sm text-text-2">{app.call.preview}</pre>
        </details>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-48 flex-1 flex-col gap-1 font-medium">
          Fictional example founder
          <select
            className="field"
            value=""
            onChange={(e) => e.target.value && void app.loadFounder(e.target.value)}
          >
            <option value="">Load an example founder…</option>
            {founders.map((f) => (
              <option key={f} value={f}>
                {f.replace(/_/g, ' ')}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-3">
          <TextField label="Country" value={form.country ?? ''} onChange={(e) => app.setForm({ country: e.target.value })} />
          <TextField label="Legal status" value={form.legal_status ?? ''} onChange={(e) => app.setForm({ legal_status: e.target.value })} />
          <TextField
            label="Company age (months)"
            type="number"
            inputMode="numeric"
            min={0}
            step={1}
            value={form.company_age_months ?? ''}
            onChange={(e) => app.setForm({ company_age_months: numberOrNull(e.target.value) })}
          />
          <TextField label="Sector" value={form.sector ?? ''} onChange={(e) => app.setForm({ sector: e.target.value })} />
          <TextField label="Stage" value={form.stage ?? ''} onChange={(e) => app.setForm({ stage: e.target.value })} />
          <TextField
            label="Team size"
            type="number"
            inputMode="numeric"
            min={0}
            step={1}
            value={form.team_size ?? ''}
            onChange={(e) => app.setForm({ team_size: numberOrNull(e.target.value) })}
          />
        </div>
        <TextArea
          label="Facts, one per line"
          hint="Each line becomes a numbered fact (F1, F2…). Answers cite these numbers."
          rows={14}
          value={form.facts_text}
          onChange={(e) => app.setForm({ facts_text: e.target.value })}
        />
      </div>

      {noKey && (
        <Note title="A live analysis needs a key" kind="unknown">
          This server holds no free model key, so it cannot read a new call by itself. Add your own free key in the menu ("Use your
          own free API key"), or open an example: examples need no key.
        </Note>
      )}
      {app.ownKey.trim() && (
        <p className="m-0 flex items-center gap-2 text-sm text-text-2">
          <KeyRound aria-hidden="true" size={16} /> Your own {app.ownProvider} key will be used for this run only. It is not stored.
        </p>
      )}
      <p className="m-0 text-sm text-text-2">
        A live analysis takes about 1 to 5 minutes on free models, mostly waiting for their rate limits. The examples are instant.
      </p>
      <div className="flex flex-wrap gap-3">
        <Button variant="primary" type="submit" disabled={app.busy || noKey}>
          Analyse the call
        </Button>
        <Button disabled={app.busy} onClick={() => app.goTo(1)}>
          Back to the call
        </Button>
      </div>
    </form>
  )
}
