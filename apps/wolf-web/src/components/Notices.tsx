import type { ReactNode } from 'react'
import { Icon } from '@/components/Icon'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Switch } from '@/components/ui/switch'
import { type Notices as Held, TOPICS } from '@/hooks/useNotices'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

interface Props {
  open: boolean
  onClose: () => void
  notices: Held
}

/** What this device is told while nobody looks at the page: whether, and of what. */
export function Notices({ open, onClose, notices }: Props) {
  const { on, wanted, refused, turning, start, stop, change } = notices
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent>
        <DialogHeader className="pr-8">
          <DialogTitle>{t('notices.title')}</DialogTitle>
          <DialogDescription>{t('notices.about')}</DialogDescription>
        </DialogHeader>
        <DialogClose asChild>
          <Button variant="ghost" size="icon-sm" aria-label={t('notices.close')} className="absolute top-2 right-2">
            <Icon name="close" className="text-[1.125rem]!" />
          </Button>
        </DialogClose>
        <Choice checked={on} disabled={turning} onChange={(next) => void (next ? start() : stop())} strong>
          {t('notices.here')}
          {turning && <Spinner className="size-3.5" />}
        </Choice>
        {refused && (
          <p role="alert" className="flex gap-2 rounded-lg border border-primary/40 bg-primary/10 px-3 py-2">
            <Icon name="warning" className="mt-px text-[1.125rem]! text-primary" />
            {t(`notices.refused.${refused}`)}
          </p>
        )}
        {on && (
          <div className="flex flex-col gap-1 border-t pt-3">
            {TOPICS.map((topic) => (
              <Choice
                key={topic}
                checked={wanted.topics.includes(topic)}
                disabled={turning}
                onChange={(next) => change({ topics: TOPICS.filter((held) => (held === topic ? next : wanted.topics.includes(held))) })}
              >
                {t(`notices.topic.${topic}`)}
              </Choice>
            ))}
            <div className="mt-2 border-t pt-3">
              <Choice checked={wanted.mine} disabled={turning} onChange={(mine) => change({ mine })} hint={t('notices.mine.hint')}>
                {t('notices.mine')}
              </Choice>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

interface ChoiceProps {
  checked: boolean
  disabled: boolean
  onChange: (next: boolean) => void
  children: ReactNode
  hint?: string
  strong?: boolean
}

function Choice({ checked, disabled, onChange, children, hint, strong }: ChoiceProps) {
  return (
    <label className="flex cursor-pointer items-center gap-4 py-1 pointer-coarse:py-2">
      <span className="min-w-0 flex-1">
        <span className={cn('flex items-center gap-2', strong && 'font-medium')}>{children}</span>
        {hint && <span className="block text-xs text-muted-foreground">{hint}</span>}
      </span>
      <Switch checked={checked} disabled={disabled} onCheckedChange={onChange} />
    </label>
  )
}
