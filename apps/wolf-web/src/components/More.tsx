import { Icon } from '@/components/Icon'
import { small } from '@/components/row'
import { cn } from '@/lib/utils'

interface Props {
  label: string
  open: boolean
  onToggle: () => void
}

/** Under a finger the buttons of a row leave no room for its name: the rest wait behind this one. */
export function More({ label, open, onToggle }: Props) {
  return (
    <button
      aria-label={label}
      aria-expanded={open}
      className={cn(small, 'hidden pointer-coarse:grid')}
      onClick={onToggle}
    >
      <Icon name="more_horiz" className="text-[1.125rem]!" />
    </button>
  )
}
