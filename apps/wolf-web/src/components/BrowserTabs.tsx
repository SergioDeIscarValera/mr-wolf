import { useEffect, useRef } from 'react'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import type { BrowserInput, BrowserTab } from '@/contracts.gen'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

const small =
  'grid size-6 shrink-0 place-items-center rounded-md text-muted-foreground outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-40 pointer-coarse:size-9'

/**
 * The tabs of the browser, in the order they were opened. Whoever watches looks at any of them;
 * to open and close them takes the `hand`.
 */
export function BrowserTabs({
  tabs,
  shown,
  hand,
  send,
  onOpen,
}: {
  tabs: BrowserTab[]
  shown: string
  hand: boolean
  send: (input: BrowserInput) => void
  onOpen: () => void
}) {
  const current = useRef<HTMLDivElement>(null)
  useEffect(() => {
    void current.current?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
  }, [shown])
  const close = (id: string) => send({ type: 'close', id })
  return (
    <div className="flex shrink-0 items-center gap-1 border-b bg-muted/40 px-2 py-1">
      <div role="tablist" aria-label={t('view.tabs')} className="flex min-w-0 gap-1 overflow-x-auto [scrollbar-width:none]">
        {tabs.map(({ id, title, url, loading }) => {
          const name = title || (url === 'about:blank' ? '' : url) || t('view.tab.empty')
          return (
            <div
              key={id}
              ref={id === shown ? current : undefined}
              className={cn('flex max-w-44 min-w-24 shrink items-center rounded-md text-muted-foreground', id === shown ? 'bg-background text-foreground shadow-sm' : 'hover:bg-accent')}
            >
              <button
                role="tab"
                aria-selected={id === shown}
                title={name}
                className="flex min-w-0 flex-1 items-center gap-1.5 rounded-md py-1 pl-2 text-left text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:py-2"
                onClick={() => send({ type: 'tab', id })}
                // As in any browser, the middle button closes it.
                onAuxClick={(event) => hand && event.button === 1 && close(id)}
              >
                {loading && (
                  <span aria-hidden>
                    <Spinner className="size-3" />
                  </span>
                )}
                <span className="truncate">{name}</span>
              </button>
              <button className={small} aria-label={t('view.tab.close', { name })} title={t('view.tab.close', { name })} disabled={!hand} onClick={() => close(id)}>
                <Icon name="close" className="text-[0.875rem]!" />
              </button>
            </div>
          )
        })}
      </div>
      <button className={small} aria-label={t('view.tab.new')} title={t('view.tab.new')} disabled={!hand} onClick={onOpen}>
        <Icon name="add" className="text-[1.125rem]!" />
      </button>
      {tabs.length > 1 && (
        <button
          className={cn(small, 'ml-auto')}
          aria-label={t('view.tab.others')}
          title={t('view.tab.others')}
          disabled={!hand}
          onClick={() => tabs.forEach(({ id }) => id !== shown && close(id))}
        >
          <Icon name="tab_close_right" className="text-[1.125rem]!" />
        </button>
      )}
    </div>
  )
}
