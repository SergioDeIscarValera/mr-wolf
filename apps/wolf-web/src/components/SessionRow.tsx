import { useState } from 'react'
import { Name } from '@/components/Name'
import { row } from '@/components/row'
import { RowButton } from '@/components/RowButton'
import { RowTools } from '@/components/RowTools'
import { SessionLink } from '@/components/SessionLink'
import type { SessionInfo } from '@/contracts.gen'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

// The longest name the contract takes.
const NAME_LENGTH = 60

interface Props {
  session: SessionInfo
  selected: boolean
  pinned: boolean
  onSelect: () => void
  onClose: () => void
  onPin: () => void
  onRename: (title: string) => void
  onArchive: () => void
}

/** A session at work under its project, and what can be done with it. */
export function SessionRow({ session, selected, pinned, onSelect, onClose, onPin, onRename, onArchive }: Props) {
  const [renaming, setRenaming] = useState(false)
  const title = session.title ?? t('side.session.new')

  if (renaming)
    return (
      <li className={row}>
        <Name
          label={t('side.session.rename.field', { title })}
          held={session.title ?? ''}
          limit={NAME_LENGTH}
          onDone={() => setRenaming(false)}
          onName={(next) => {
            if (next !== session.title) onRename(next)
            setRenaming(false)
          }}
        />
      </li>
    )
  return (
    <li className={cn(row, selected && 'bg-accent')}>
      <SessionLink session={session} selected={selected} onSelect={onSelect} />
      <RowTools
        pin={{ pinned, name: title, onToggle: onPin }}
        more={{
          label: t('side.session.more', { title }),
          tools: (
            <>
              <RowButton
                label={t('side.session.rename.of', { title })}
                hint={t('side.session.rename')}
                icon="edit"
                onClick={() => setRenaming(true)}
              />
              <RowButton label={t('side.archive.of', { name: title })} hint={t('side.archive')} icon="archive" onClick={onArchive} />
            </>
          ),
        }}
      >
        <RowButton label={t('side.session.close.of', { title })} hint={t('side.session.close')} icon="close" onClick={onClose} />
      </RowTools>
    </li>
  )
}
