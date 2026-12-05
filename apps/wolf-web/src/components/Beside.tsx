import { Icon } from '@/components/Icon'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

export type Side = 'browser' | 'terminal'

const TABS = {
  browser: { icon: 'language', label: 'panel.browser' },
  terminal: { icon: 'terminal', label: 'panel.terminal' },
} as const

interface Props {
  tabs: Side[]
  shown: Side
  onShow: (side: Side) => void
  onClose: () => void
}

/** What stands beside the chat, one at a time: the browser of the server, its terminal. */
export function Beside({ tabs, shown, onShow, onClose }: Props) {
  return (
    <nav className="flex h-9 shrink-0 items-center gap-1 border-b px-2">
      <div role="tablist" aria-label={t('beside.label')} className="flex min-w-0 flex-1 items-center gap-1">
        {tabs.map((side) => (
          <button
            key={side}
            role="tab"
            aria-selected={side === shown}
            className={cn(
              'flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring',
              side === shown && 'bg-accent text-foreground',
            )}
            onClick={() => onShow(side)}
          >
            <Icon name={TABS[side].icon} className="text-[1rem]!" />
            {t(TABS[side].label)}
          </button>
        ))}
      </div>
      <button
        aria-label={t('beside.close')}
        title={t('beside.close')}
        className="grid size-7 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:size-9"
        onClick={onClose}
      >
        <Icon name="close" className="text-[1.125rem]!" />
      </button>
    </nav>
  )
}
