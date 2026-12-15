import type { components } from './schema'

export type Schemas = components['schemas']
export type State = Schemas['StateOut']
export type Req = Schemas['ReqOut']
export type Item = Schemas['ItemOut']
export type Draft = Schemas['DraftOut']
export type Cost = Schemas['CostOut']
export type Config = Schemas['ConfigOut']
export type CallInfo = Schemas['CallOut']
export type ProfileForm = Schemas['ProfileForm']
export type Sample = Schemas['SampleOut']
export type Verdict = Schemas['VerdictOut']

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
  /** The server restarted or the session timed out: its memory of this visitor is gone. */
  get sessionEnded() {
    return this.status === 404 && this.message.startsWith('This session has ended')
  }
}

const OFFLINE = 'The server did not answer. Check your connection and try again.'

async function send<T>(method: string, path: string, body?: unknown, raw?: BodyInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: raw ? undefined : body === undefined ? undefined : { 'content-type': 'application/json' },
      body: raw ?? (body === undefined ? undefined : JSON.stringify(body)),
    })
  } catch {
    throw new ApiError(0, OFFLINE)
  }
  if (!res.ok) {
    let message = 'Something went wrong. Try again.'
    try {
      const data = (await res.json()) as { message?: string }
      if (data.message) message = data.message
    } catch {
      /* keep the plain message */
    }
    throw new ApiError(res.status, message)
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const api = {
  config: () => send<Config>('GET', '/config'),
  samples: () => send<Schemas['SamplesOut']>('GET', '/samples'),
  founder: (name: string) => send<ProfileForm>('GET', `/founders/${encodeURIComponent(name)}`),
  createSession: () => send<Schemas['SessionOut']>('POST', '/sessions'),
  reset: (sid: string) => send<State>('POST', `/sessions/${sid}/reset`),
  state: (sid: string) => send<State>('GET', `/sessions/${sid}/state`),
  loadSample: (sid: string, call: string, founder: string) =>
    send<State>('POST', `/sessions/${sid}/sample`, { call, founder }),
  callText: (sid: string, text: string, name: string) =>
    send<CallInfo>('POST', `/sessions/${sid}/call/text`, { text, name }),
  callUrl: (sid: string, url: string, name: string) =>
    send<CallInfo>('POST', `/sessions/${sid}/call/url`, { url, name }),
  callPdf: (sid: string, file: File, name: string) =>
    send<CallInfo>('POST', `/sessions/${sid}/call/pdf?name=${encodeURIComponent(name)}`, undefined, file),
  profile: (sid: string, form: ProfileForm) =>
    send<Schemas['FactsOut']>('PUT', `/sessions/${sid}/profile`, form),
  analyse: (sid: string, own?: { provider: string; key: string }) =>
    send<Schemas['JobOut']>('POST', `/sessions/${sid}/analyse`, {
      own_provider: own?.provider ?? null,
      own_key: own?.key ?? null,
    }),
  checkpoint1: (sid: string, choice: string, note: string) =>
    send<Schemas['JobOut']>('POST', `/sessions/${sid}/checkpoint1`, { choice, note }),
  checkpoint2: (sid: string, answers: Schemas['Checkpoint2Item'][]) =>
    send<State>('POST', `/sessions/${sid}/checkpoint2`, { answers }),
  missingFacts: (sid: string, answers: Record<string, string>) =>
    send<ProfileForm>('POST', `/sessions/${sid}/missing-facts`, { answers }),
  editFacts: (sid: string) => send<ProfileForm>('POST', `/sessions/${sid}/edit-facts`),
  trace: (sid: string) => send<Schemas['TraceOut']>('GET', `/sessions/${sid}/trace`),
  fileUrl: (sid: string, name: 'export.md' | 'checklist.md' | 'dates.ics') =>
    `/api/sessions/${sid}/${name}`,
}

export interface Usage {
  calls: number
  total_tokens: number
  elapsed_s: number
}

/** Follow a background job. The event stream gives live progress; a slow poll of the state
 * is the safety net if the stream is cut (a free host may close long connections). */
export function watchJob(
  sid: string,
  on: { step: (message: string) => void; usage: (u: Usage) => void },
): Promise<State> {
  return new Promise((resolve, reject) => {
    let over = false
    const stream = new EventSource(`/api/sessions/${sid}/events`)
    const finish = (fn: () => void) => {
      if (over) return
      over = true
      stream.close()
      window.clearInterval(poll)
      fn()
    }
    const settle = async () => {
      try {
        const state = await api.state(sid)
        if (state.job?.state === 'error') {
          finish(() => reject(new JobError(state.job?.error ?? 'The step failed.', !!state.job?.offer_examples)))
        } else if (state.job?.state === 'done') {
          finish(() => resolve(state))
        }
      } catch (e) {
        finish(() => reject(e))
      }
    }
    stream.addEventListener('step', (e) => on.step(JSON.parse((e as MessageEvent).data).message))
    stream.addEventListener('usage', (e) => on.usage(JSON.parse((e as MessageEvent).data)))
    stream.addEventListener('done', () => void settle())
    stream.addEventListener('error', (e) => {
      if (e instanceof MessageEvent && e.data) {
        const data = JSON.parse(e.data) as { message: string; offer_examples: boolean }
        finish(() => reject(new JobError(data.message, data.offer_examples)))
      } else if (stream.readyState === EventSource.CLOSED) {
        void settle()
      }
    })
    const poll = window.setInterval(() => void settle(), 4000)
  })
}

export class JobError extends Error {
  offerExamples: boolean
  constructor(message: string, offerExamples: boolean) {
    super(message)
    this.offerExamples = offerExamples
  }
}
