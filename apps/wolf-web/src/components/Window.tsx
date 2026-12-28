import type { ReactNode } from 'react'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

interface Props {
  title: string
  about: string
  className?: string
  children: ReactNode
  onClose: () => void
}

/** A window over the page, open for as long as it is drawn. */
export function Window({ title, about, className, children, onClose }: Props) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className={cn('max-h-[calc(var(--screen)-2rem)] grid-cols-[minmax(0,1fr)] overflow-y-auto sm:max-w-md', className)}>
        <DialogHeader className="pr-8">
          <DialogTitle className="leading-snug wrap-anywhere">{title}</DialogTitle>
          <DialogDescription>{about}</DialogDescription>
        </DialogHeader>
        <DialogClose asChild>
          <Button variant="ghost" size="icon-sm" aria-label={t('people.close')} className="absolute top-2 right-2">
            <Icon name="close" className="text-[1.125rem]!" />
          </Button>
        </DialogClose>
        {children}
      </DialogContent>
    </Dialog>
  )
}
