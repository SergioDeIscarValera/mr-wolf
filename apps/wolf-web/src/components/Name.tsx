import { type KeyboardEvent, useState } from 'react'
import { t } from '@/lib/i18n'

interface NameProps {
  label: string
  /** The name it has now, when it has one. */
  held?: string
  /** How many letters it takes, when whoever keeps it sets a limit. */
  limit?: number
  onName: (name: string) => void
  onDone: () => void
}

/** A name typed in place: Enter takes it, Escape or leaving the field drops it. */
export function Name({ label, held = '', limit, onName, onDone }: NameProps) {
  const [name, setName] = useState(held)
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter' && name.trim()) onName(name.trim())
    if (event.key === 'Escape') onDone()
  }
  return (
    <input
      autoFocus
      aria-label={label}
      maxLength={limit}
      placeholder={t('side.name.hint')}
      className="mx-1 my-0.5 h-7 min-w-0 flex-1 rounded-md border border-ring/60 bg-background px-2 text-base outline-none placeholder:text-muted-foreground md:text-sm"
      value={name}
      onChange={(event) => setName(event.target.value)}
      onKeyDown={onKeyDown}
      onBlur={onDone}
      onFocus={(event) => event.target.select()}
    />
  )
}
