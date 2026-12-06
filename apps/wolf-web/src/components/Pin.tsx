import { Icon } from '@/components/Icon'
import { small } from '@/components/row'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

interface Props {
  pinned: boolean
  /** What it pins, as its row names it. */
  name: string
  className?: string
  onToggle: () => void
}

/** Keeps a row at the top of its list. Pinned, it stays in sight to say so and to undo it. */
export function Pin({ pinned, name, className, onToggle }: Props) {
  return (
    <button
      aria-pressed={pinned}
      aria-label={t(pinned ? 'side.unpin.of' : 'side.pin.of', { name })}
      title={t(pinned ? 'side.unpin' : 'side.pin')}
      className={cn(
        small,
        'mr-1',
        pinned
          ? 'text-primary hover:text-primary'
          : 'hidden group-hover:grid not-pointer-coarse:group-focus-within:grid pointer-coarse:grid',
        className,
      )}
      onClick={onToggle}
    >
      <Icon name={pinned ? 'keep_fill' : 'keep'} className="text-[1rem]!" />
    </button>
  )
}
