import { Lock } from 'lucide-react'
import { useId, type ReactNode } from 'react'

/** A human checkpoint. The agent stops here and nothing goes on until the person decides. */
export function Gate({ number, title, children }: { number: 1 | 2; title: string; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="rounded-card border-2 border-accent bg-card p-4">
      <p className="m-0 flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-accent-soft">
        <Lock aria-hidden="true" size={16} /> Checkpoint {number} · AI proposes, you decide
      </p>
      <h2 id={id} className="mb-1 mt-1 text-xl font-semibold">
        {title}
      </h2>
      {children}
    </section>
  )
}

/** An error written for the person: what happened, and that their work is kept. */
export function FormError({ children }: { children: ReactNode }) {
  return (
    <p
      role="alert"
      className="my-2 rounded-[10px] border border-not-met bg-bg px-3 py-2 font-medium text-not-met"
    >
      {children}
    </p>
  )
}
