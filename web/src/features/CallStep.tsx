import { FileText, Globe, Play, Type } from 'lucide-react'
import { Button } from '../components/ui/button'
import { Choice } from '../components/ui/radio'
import { TextArea, TextField } from '../components/ui/field'
import { FormError } from '../components/Gate'
import { useApp, type CallMode } from '../state'

const MODES = [
  { value: 'text', label: 'Paste the text' },
  { value: 'pdf', label: 'Upload a PDF' },
  { value: 'url', label: 'Web address' },
]

export function CallStep() {
  const app = useApp()
  const { inputs, config, samples } = app
  const limit = config?.max_call_chars ?? 60000
  const pdfLimit = config?.max_pdf_bytes ?? 5 * 1024 * 1024
  const tooLong = inputs.mode === 'text' && inputs.text.length > limit
  const tooBig = inputs.mode === 'pdf' && !!inputs.file && inputs.file.size > pdfLimit
  const ready =
    inputs.mode === 'text' ? inputs.text.trim().length > 0 : inputs.mode === 'url' ? inputs.url.trim().length > 0 : !!inputs.file
  const others = samples.filter((s) => !s.default)
  const first = samples.find((s) => s.default)

  return (
    <div className="flex flex-col gap-5">
      <section aria-labelledby="try-title" className="rounded-card border-2 border-accent bg-card p-5">
        <h2 id="try-title" className="m-0 text-xl font-semibold">
          See FundFit work in one click
        </h2>
        <p className="mb-4 mt-2 text-lg">
          FundFit reads a funding call, shows each requirement with its exact quote, compares it with a founder's facts, and
          drafts answers from those facts only. <b>You decide.</b>
        </p>
        <Button variant="primary" disabled={app.busy || !first} onClick={() => void app.trySample()}>
          <Play aria-hidden="true" size={18} /> Try the fictional example
        </Button>
        <p className="mb-0 mt-2 text-sm text-text-2">
          A fictional call and a fictional founder. No key needed, no model is called, about 10 seconds. You still make both decisions
          yourself.
        </p>
        {others.length > 0 && (
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <label className="flex min-w-0 flex-col gap-1 font-medium">
              Other examples
              <select
                className="field"
                defaultValue=""
                onChange={(e) => {
                  const [call, founder] = e.target.value.split('||')
                  if (call && founder) void app.trySample(call, founder)
                }}
              >
                <option value="" disabled>
                  Choose an example
                </option>
                {others.map((s) => (
                  <option key={`${s.call}||${s.founder}`} value={`${s.call}||${s.founder}`}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
      </section>

      <section aria-labelledby="own-title" className="flex flex-col gap-4">
        <h2 id="own-title" className="m-0 text-xl font-semibold">
          Or bring your own call
        </h2>
        <Choice
          legend="How do you give the call?"
          options={MODES}
          value={inputs.mode}
          onChange={(v) => app.setInputs({ mode: v as CallMode })}
        />
        {inputs.mode === 'text' && (
          <TextArea
            label={
              <span className="inline-flex items-center gap-2">
                <Type aria-hidden="true" size={16} /> Text of the call
              </span>
            }
            hint={`${inputs.text.length.toLocaleString('en')} of ${limit.toLocaleString('en')} characters.`}
            rows={10}
            value={inputs.text}
            onChange={(e) => app.setInputs({ text: e.target.value })}
          />
        )}
        {inputs.mode === 'pdf' && (
          <TextField
            label={
              <span className="inline-flex items-center gap-2">
                <FileText aria-hidden="true" size={16} /> PDF of the call
              </span>
            }
            hint={`A PDF with text, up to ${Math.round(pdfLimit / 1024 / 1024)} MB.`}
            type="file"
            accept="application/pdf,.pdf"
            onChange={(e) => app.setInputs({ file: e.target.files?.[0] ?? null })}
          />
        )}
        {inputs.mode === 'url' && (
          <TextField
            label={
              <span className="inline-flex items-center gap-2">
                <Globe aria-hidden="true" size={16} /> Public web address of the call
              </span>
            }
            hint="FundFit reads the page text. Pages behind a login cannot be read."
            type="url"
            inputMode="url"
            placeholder="https://"
            value={inputs.url}
            onChange={(e) => app.setInputs({ url: e.target.value })}
          />
        )}
        <TextField label="Name of the call" value={inputs.name} onChange={(e) => app.setInputs({ name: e.target.value })} />
        {tooLong && (
          <FormError>
            This call is too long ({inputs.text.length.toLocaleString('en')} characters). The limit is {limit.toLocaleString('en')}.
          </FormError>
        )}
        {tooBig && <FormError>This PDF is larger than {Math.round(pdfLimit / 1024 / 1024)} MB.</FormError>}
        <div>
          <Button disabled={!ready || tooLong || tooBig || app.busy} onClick={() => void app.readCall()}>
            {inputs.mode === 'url' ? 'Read this page and continue' : 'Continue to the founder facts'}
          </Button>
        </div>
      </section>
    </div>
  )
}
