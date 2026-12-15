import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import {
  api,
  ApiError,
  JobError,
  watchJob,
  type CallInfo,
  type Config,
  type ProfileForm,
  type Sample,
  type Schemas,
  type State,
  type Usage,
} from './api/client'

export type Step = 1 | 2 | 3 | 4 | 5 | 6
export type CallMode = 'text' | 'pdf' | 'url'

export interface Inputs {
  mode: CallMode
  text: string
  url: string
  file: File | null
  name: string
}

export const EMPTY_FORM: ProfileForm = {
  country: '',
  legal_status: '',
  company_age_months: null,
  sector: '',
  stage: '',
  team_size: null,
  facts_text: '',
}

const EMPTY_INPUTS: Inputs = { mode: 'text', text: '', url: '', file: null, name: 'My funding call' }

export interface Notice {
  kind: 'error' | 'info'
  message: string
  offerExamples?: boolean
}

export interface Progress {
  title: string
  lines: string[]
  usage: Usage | null
}

interface Store {
  config: Config | null
  samples: Sample[]
  founders: string[]
  step: Step
  view: 'app' | 'trace'
  inputs: Inputs
  form: ProfileForm
  call: CallInfo | null
  state: State | null
  progress: Progress | null
  notice: Notice | null
  busy: boolean
  ownProvider: string
  ownKey: string // kept in this page's memory only: never saved, never put in a URL
}

interface Actions {
  setInputs: (patch: Partial<Inputs>) => void
  setForm: (patch: Partial<ProfileForm>) => void
  setOwn: (provider: string, key: string) => void
  goTo: (step: Step) => void
  setView: (view: 'app' | 'trace') => void
  dismissNotice: () => void
  retry: () => void
  trySample: (call?: string, founder?: string) => Promise<void>
  readCall: () => Promise<void>
  loadFounder: (name: string) => Promise<void>
  analyse: () => Promise<void>
  decide1: (choice: 'apply' | 'do_not_apply', note: string) => Promise<void>
  decide2: (answers: Schemas['Checkpoint2Item'][]) => Promise<boolean>
  addAnswers: (answers: Record<string, string>) => Promise<void>
  editFacts: () => Promise<void>
  startOver: () => Promise<void>
  fileUrl: (name: 'export.md' | 'checklist.md' | 'dates.ics') => string
  sessionId: () => string | null
}

const Ctx = createContext<(Store & Actions) | null>(null)

export function useApp() {
  const value = useContext(Ctx)
  if (!value) throw new Error('useApp outside its provider')
  return value
}

const PLAIN_ERROR = 'Something went wrong. Try again.'

export function AppProvider({ children }: { children: ReactNode }) {
  const [store, setStore] = useState<Store>({
    config: null,
    samples: [],
    founders: [],
    step: 1,
    view: 'app',
    inputs: EMPTY_INPUTS,
    form: EMPTY_FORM,
    call: null,
    state: null,
    progress: null,
    notice: null,
    busy: false,
    ownProvider: 'groq',
    ownKey: '',
  })
  const ref = useRef(store)
  ref.current = store
  const sid = useRef<string | null>(null)
  // The last thing the person asked for, so "Try again" repeats it with the data already typed.
  const again = useRef<(() => void) | null>(null)
  const self = useRef<Actions | null>(null)
  const patch = useCallback((p: Partial<Store>) => setStore((s) => ({ ...s, ...p })), [])

  useEffect(() => {
    void (async () => {
      try {
        const [config, samples] = await Promise.all([api.config(), api.samples()])
        patch({ config, samples: samples.samples, founders: samples.founders })
      } catch (e) {
        patch({ notice: { kind: 'error', message: e instanceof ApiError ? e.message : PLAIN_ERROR } })
      }
    })()
  }, [patch])

  // A new screen starts at the top, and keyboard and screen-reader users land on its title.
  const { step, view } = store
  const opened = useRef(false)
  useEffect(() => {
    if (!opened.current) {
      opened.current = true // the first screen keeps the natural start: skip link first
      return
    }
    window.scrollTo(0, 0)
    document.getElementById('page-title')?.focus()
  }, [step, view])

  const newSession = useCallback(async () => {
    const created = await api.createSession()
    sid.current = created.id
    return created.id
  }, [])

  const ensure = useCallback(async () => sid.current ?? (await newSession()), [newSession])

  /** Send the call and facts the person typed to the (new) session, so work can go on. */
  const replay = useCallback(async (id: string) => {
    const { inputs, form } = ref.current
    if (inputs.mode === 'text' && inputs.text.trim()) await api.callText(id, inputs.text, inputs.name)
    else if (inputs.mode === 'url' && ref.current.call?.url) await api.callUrl(id, ref.current.call.url, inputs.name)
    else if (inputs.mode === 'pdf' && inputs.file) await api.callPdf(id, inputs.file, inputs.name)
    if (form.facts_text.trim() || form.country) await api.profile(id, form)
  }, [])

  /** Run a call that only needs what the person typed. If the server forgot the session (it
   * restarted or slept), start a new one from the page's own copy and try once more. */
  const withInputs = useCallback(
    async <T,>(fn: (id: string) => Promise<T>): Promise<T> => {
      const id = await ensure()
      try {
        return await fn(id)
      } catch (e) {
        if (e instanceof ApiError && e.sessionEnded) {
          const fresh = await newSession()
          await replay(fresh)
          return fn(fresh)
        }
        throw e
      }
    },
    [ensure, newSession, replay],
  )

  /** A step that needs the run held by the server. If the server lost it, say so plainly. */
  const withRun = useCallback(
    async <T,>(fn: (id: string) => Promise<T>): Promise<T | undefined> => {
      const id = await ensure()
      try {
        return await fn(id)
      } catch (e) {
        if (e instanceof ApiError && e.sessionEnded) {
          await newSession()
          const hasInputs = ref.current.inputs.text.trim() || ref.current.call
          patch({
            state: null,
            progress: null,
            step: hasInputs ? 2 : 1,
            notice: {
              kind: 'error',
              message:
                'The free server restarted and forgot this analysis. Your call and facts are kept: press Analyse to run it again, or open the example.',
            },
          })
          return undefined
        }
        throw e
      }
    },
    [ensure, newSession, patch],
  )

  const fail = useCallback(
    (e: unknown) => {
      const offer = e instanceof JobError ? e.offerExamples : false
      const message = e instanceof ApiError || e instanceof JobError ? e.message : PLAIN_ERROR
      patch({ notice: { kind: 'error', message, offerExamples: offer }, busy: false, progress: null })
    },
    [patch],
  )

  const follow = useCallback(
    async (id: string, title: string) => {
      patch({ progress: { title, lines: [], usage: null } })
      return watchJob(id, {
        step: (message) =>
          setStore((s) => ({ ...s, progress: s.progress && { ...s.progress, lines: [...s.progress.lines, message] } })),
        usage: (usage) => setStore((s) => ({ ...s, progress: s.progress && { ...s.progress, usage } })),
      })
    },
    [patch],
  )

  const actions: Actions = useMemo(
    () => ({
      setInputs: (p) => setStore((s) => ({ ...s, inputs: { ...s.inputs, ...p } })),
      setForm: (p) => setStore((s) => ({ ...s, form: { ...s.form, ...p } })),
      setOwn: (provider, key) => patch({ ownProvider: provider, ownKey: key }),
      goTo: (step) => patch({ step, view: 'app' }),
      setView: (view) => patch({ view }),
      dismissNotice: () => patch({ notice: null }),
      retry: () => {
        patch({ notice: null })
        again.current?.()
      },
      sessionId: () => sid.current,
      fileUrl: (name) => api.fileUrl(sid.current ?? '', name),

      trySample: async (call, founder) => {
        again.current = () => void self.current?.trySample(call, founder)
        const pick = ref.current.samples.find((x) => x.default)
        const c = call ?? pick?.call
        const f = founder ?? pick?.founder
        if (!c || !f) return
        patch({ busy: true, notice: null })
        try {
          const state = await withInputs((id) => api.loadSample(id, c, f))
          patch({
            state,
            call: null,
            busy: false,
            step: 3,
            view: 'app',
            inputs: { ...EMPTY_INPUTS, name: state.call_name },
          })
        } catch (e) {
          fail(e)
        }
      },

      readCall: async () => {
        again.current = () => void self.current?.readCall()
        const { inputs } = ref.current
        patch({ busy: true, notice: null })
        try {
          const call = await withInputs((id) =>
            inputs.mode === 'text'
              ? api.callText(id, inputs.text, inputs.name)
              : inputs.mode === 'url'
                ? api.callUrl(id, inputs.url, inputs.name)
                : api.callPdf(id, inputs.file as File, inputs.name),
          )
          patch({ call, busy: false, step: 2 })
        } catch (e) {
          fail(e)
        }
      },

      loadFounder: async (name) => {
        try {
          patch({ form: await api.founder(name), notice: null })
        } catch (e) {
          fail(e)
        }
      },

      analyse: async () => {
        again.current = () => void self.current?.analyse()
        const { form, ownKey, ownProvider } = ref.current
        patch({ busy: true, notice: null })
        try {
          const own = ownKey.trim() ? { provider: ownProvider, key: ownKey.trim() } : undefined
          const job = await withInputs(async (id) => {
            await api.profile(id, form)
            return api.analyse(id, own)
          })
          void job
          const id = sid.current as string
          const state = await follow(id, 'Analysing the call')
          patch({ state, progress: null, busy: false, step: 3 })
        } catch (e) {
          fail(e)
        }
      },

      decide1: async (choice, note) => {
        again.current = () => void self.current?.decide1(choice, note)
        patch({ busy: true, notice: null })
        try {
          const done = await withRun(async (id) => {
            await api.checkpoint1(id, choice, note)
            return follow(id, choice === 'apply' ? 'Drafting the answers' : 'Saving your decision')
          })
          if (done) patch({ state: done, progress: null, busy: false, step: choice === 'apply' ? 5 : 6 })
          else patch({ busy: false })
        } catch (e) {
          fail(e)
        }
      },

      decide2: async (answers) => {
        again.current = () => void self.current?.decide2(answers)
        patch({ busy: true, notice: null })
        try {
          const state = await withRun((id) => api.checkpoint2(id, answers))
          if (state) patch({ state, busy: false, step: 6 })
          else patch({ busy: false })
          return !!state
        } catch (e) {
          fail(e)
          return false
        }
      },

      addAnswers: async (answers) => {
        again.current = () => void self.current?.addAnswers(answers)
        patch({ busy: true, notice: null })
        try {
          const form = await withRun((id) => api.missingFacts(id, answers))
          if (form) patch({ form, state: null, busy: false, step: 2 })
          else patch({ busy: false })
        } catch (e) {
          fail(e)
        }
      },

      editFacts: async () => {
        again.current = () => void self.current?.editFacts()
        patch({ busy: true, notice: null })
        try {
          const form = await withRun((id) => api.editFacts(id))
          if (form) patch({ form, state: null, busy: false, step: 2 })
          else patch({ busy: false })
        } catch (e) {
          fail(e)
        }
      },

      startOver: async () => {
        try {
          if (sid.current) await api.reset(sid.current).catch(() => undefined)
        } finally {
          setStore((s) => ({
            ...s,
            state: null,
            call: null,
            progress: null,
            notice: null,
            busy: false,
            step: 1,
            view: 'app',
            inputs: EMPTY_INPUTS,
            form: EMPTY_FORM,
          }))
        }
      },
    }),
    [patch, withInputs, withRun, fail, follow],
  )

  self.current = actions
  const value = useMemo(() => ({ ...store, ...actions }), [store, actions])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
