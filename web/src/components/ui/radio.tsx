import * as RadioGroup from '@radix-ui/react-radio-group'
import { useId } from 'react'
import { cn } from '../../lib/cn'

export interface Option {
  value: string
  label: string
}

/** A group of choices with a visible label. Nothing is selected until the person chooses. */
export function Choice({
  legend,
  options,
  value,
  onChange,
  className,
  invalid,
}: {
  legend: string
  options: Option[]
  value: string | null
  onChange: (value: string) => void
  className?: string
  invalid?: boolean
}) {
  const id = useId()
  return (
    <div className={className}>
      <div id={`${id}-legend`} className="mb-1 font-medium">
        {legend}
      </div>
      <RadioGroup.Root
        value={value ?? ''}
        onValueChange={onChange}
        aria-labelledby={`${id}-legend`}
        aria-invalid={invalid || undefined}
        className="flex flex-wrap gap-2"
      >
        {options.map((o) => (
          <label
            key={o.value}
            className={cn(
              'flex min-h-11 cursor-pointer items-center gap-2 rounded-[10px] border bg-bg px-3 py-2',
              value === o.value ? 'border-accent' : invalid ? 'border-not-met' : 'border-control',
            )}
          >
            <RadioGroup.Item
              value={o.value}
              className="grid h-5 w-5 place-items-center rounded-full border-2 border-control data-[state=checked]:border-accent"
            >
              <RadioGroup.Indicator className="block h-2.5 w-2.5 rounded-full bg-accent" />
            </RadioGroup.Item>
            {o.label}
          </label>
        ))}
      </RadioGroup.Root>
    </div>
  )
}
