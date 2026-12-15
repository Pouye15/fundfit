import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import type { ButtonHTMLAttributes } from 'react'
import { cn } from '../../lib/cn'

const button = cva(
  'inline-flex min-h-11 min-w-11 cursor-pointer items-center justify-center gap-2 rounded-[10px] border px-4 py-2 text-center font-semibold no-underline disabled:cursor-not-allowed disabled:border-dashed disabled:bg-card disabled:text-text-2',
  {
    variants: {
      variant: {
        primary: 'border-accent bg-accent text-on-accent',
        outline: 'border-control bg-card text-text',
        ghost: 'border-transparent bg-transparent text-text-2 hover:text-text',
      },
    },
    defaultVariants: { variant: 'outline' },
  },
)

interface Props extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof button> {
  asChild?: boolean
}

export function Button({ className, variant, asChild, type = 'button', ...props }: Props) {
  const Comp = asChild ? Slot : 'button'
  return <Comp className={cn(button({ variant }), className)} {...(asChild ? {} : { type })} {...props} />
}
