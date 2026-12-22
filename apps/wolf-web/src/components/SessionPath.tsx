import { Icon } from '@/components/Icon'
import type { SessionInfo } from '@/contracts.gen'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

/** Where the session shown is: its project and its name, or that it is a temporary chat, which has neither. */
export function SessionPath({ session }: { session: SessionInfo }) {
  if (session.project === null)
    return (
      <h2 className="flex min-w-0 items-center gap-2 font-medium">
        <Icon name="chat_dashed" className="text-[1.125rem]!" />
        {t('temporary.title')}
      </h2>
    )
  return (
    <nav aria-label={t('chat.path')} className="min-w-0">
      <ol className="flex min-w-0 items-center gap-1.5">
        <li className="flex max-w-[40%] min-w-0 shrink-0 items-center gap-2 text-muted-foreground">
          <Icon name="folder" className="text-[1.125rem]!" />
          <span className="truncate">{session.project}</span>
        </li>
        <li aria-hidden className="flex text-muted-foreground">
          <Icon name="chevron_right" className="text-[1rem]!" />
        </li>
        <li className="min-w-0" aria-current="page">
          <h2 className={cn('truncate font-medium', !session.title && 'text-muted-foreground')}>
            {session.title ?? t('side.session.new')}
          </h2>
        </li>
      </ol>
    </nav>
  )
}
