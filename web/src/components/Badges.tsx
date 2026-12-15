import { Check, CircleHelp, Contrast, Info, TriangleAlert, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { cn } from '../lib/cn'

/** Every status is an icon AND a word AND a colour, never colour alone. */
const KINDS = {
  met: { icon: Check, word: 'Met', cls: 'border-met text-met' },
  not_met: { icon: X, word: 'Not met', cls: 'border-not-met text-not-met' },
  unknown: { icon: CircleHelp, word: 'Unknown', cls: 'border-unknown text-unknown' },
  informative: { icon: Info, word: 'Informative', cls: 'border-informative text-informative' },
  preference: { icon: Contrast, word: 'Preference', cls: 'border-preference text-preference' },
  unsupported: { icon: TriangleAlert, word: 'Unsupported claim', cls: 'border-unsupported text-unsupported' },
} as const

export type BadgeKind = keyof typeof KINDS

export function StatusBadge({ kind, word }: { kind: BadgeKind; word?: string }) {
  const { icon: Icon, word: defaultWord, cls } = KINDS[kind]
  return (
    <span className={cn('inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-sm font-semibold', cls)}>
      <Icon aria-hidden="true" size={14} strokeWidth={3} />
      {word ?? defaultWord}
    </span>
  )
}

export function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-block rounded-lg border border-border bg-bg px-2 py-0.5 text-sm text-text-2">
      {children}
    </span>
  )
}

/** A fact id such as F1. The text of the fact is always printed next to it, never hidden. */
export function Chip({ id }: { id: string }) {
  return (
    <span className="inline-block rounded-lg border border-accent bg-bg px-1.5 font-mono text-sm text-accent-soft">
      {id}
    </span>
  )
}

export function Note({
  title,
  kind = 'informative',
  children,
  role,
  level = 3,
}: {
  title: string
  kind?: BadgeKind
  children?: ReactNode
  role?: 'alert' | 'status'
  level?: 2 | 3
}) {
  const Heading = level === 2 ? 'h2' : 'h3'
  const { icon: Icon, cls } = KINDS[kind]
  return (
    <section
      role={role}
      className={cn('rounded-card border border-dashed bg-card p-4', kind === 'unknown' || kind === 'unsupported' ? cls.split(' ')[0] : 'border-border')}
    >
      <Heading className={cn('m-0 flex items-center gap-2 text-base font-semibold', cls.split(' ')[1])}>
        <Icon aria-hidden="true" size={18} />
        {title}
      </Heading>
      {children && <div className="mt-1 text-text-2">{children}</div>}
    </section>
  )
}
