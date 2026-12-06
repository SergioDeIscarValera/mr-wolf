import { Icon, type SymbolName } from '@/components/Icon'
import { small } from '@/components/row'
import { cn } from '@/lib/utils'

interface Props {
  /** What it does to what, for whoever cannot see the icon. */
  label: string
  /** What it does, shown under the pointer. */
  hint: string
  icon: SymbolName
  /** A symbol drawn larger, for one that is light, such as a plus. */
  large?: boolean
  onClick: () => void
}

/** One button at the end of a row of the sidebar. */
export function RowButton({ label, hint, icon, large, onClick }: Props) {
  return (
    <button aria-label={label} title={hint} className={small} onClick={onClick}>
      <Icon name={icon} className={cn(large ? 'text-[1.125rem]!' : 'text-[1rem]!')} />
    </button>
  )
}
