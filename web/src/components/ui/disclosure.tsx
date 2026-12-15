import * as Collapsible from '@radix-ui/react-collapsible'
import { ChevronRight } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { cn } from '../../lib/cn'

/** A section that opens and closes. The trigger is a real button with its state announced. */
export function Disclosure({
  title,
  children,
  defaultOpen = false,
  className,
}: {
  title: ReactNode
  children: ReactNode
  defaultOpen?: boolean
  className?: string
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <Collapsible.Root open={open} onOpenChange={setOpen} className={className}>
      <Collapsible.Trigger className="flex min-h-11 w-full cursor-pointer items-center gap-2 rounded-[10px] border border-border bg-bg px-3 py-2 text-left font-semibold">
        <ChevronRight aria-hidden="true" size={18} className={cn(open && 'rotate-90')} />
        {title}
      </Collapsible.Trigger>
      <Collapsible.Content className="pt-3">{children}</Collapsible.Content>
    </Collapsible.Root>
  )
}
