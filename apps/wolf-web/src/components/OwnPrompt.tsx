import { type KeyboardEvent, type MouseEvent, useEffect, useRef, useState } from 'react'
import { Icon } from '@/components/Icon'
import { MediaList } from '@/components/MediaList'
import { Button } from '@/components/ui/button'
import type { RewindRequest, VersionRequest } from '@/contracts.gen'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { t } from '@/lib/i18n'
import type { Said } from '@/lib/transcript'
import { cn } from '@/lib/utils'

interface Props {
  session: string
  item: Said
  /** Said during the work, it waits for the agent to take it in. */
  queued?: boolean
  /** The prompts that start each version of the conversation from here, this one among them. */
  versions?: string[]
  /** Set while the conversation may change: says it again from here, edited or as it was. */
  onRewind?: (request: RewindRequest) => void
  onVersion?: (request: VersionRequest) => void
}

const action =
  'grid size-7 place-items-center rounded-md outline-none hover:bg-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-40 pointer-coarse:size-9'

/** What the person said: kept, edited or said again from here, and the versions it has. */
export function OwnPrompt({ session, item, queued, versions = [], onRewind, onVersion }: Props) {
  const { me, several, person } = usePeople()
  const [editing, setEditing] = useState(false)
  const [retrying, setRetrying] = useState(false)
  const [text, setText] = useState(item.text)
  const [files, setFiles] = useState(false)
  // Out of the way until wanted: under a pointer that hovers, while it does; under a finger,
  // once the message is touched, until something else is.
  const [touched, setTouched] = useState(false)
  const own = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!touched) return
    const away = (event: PointerEvent) => {
      if (!own.current?.contains(event.target as Node)) setTouched(false)
    }
    document.addEventListener('pointerdown', away)
    return () => document.removeEventListener('pointerdown', away)
  }, [touched])
  const id = item.id
  const changeable = onRewind && id && !queued && !item.dropped
  const place = id ? versions.indexOf(id) : -1

  const again = (said: string, undo: boolean) => {
    if (!onRewind || !id) return
    setEditing(false)
    setRetrying(false)
    onRewind({ prompt_id: id, text: said, media: item.media, files: undo })
  }
  const show = (to: number) => id && onVersion?.({ prompt_id: versions[to], instead: id })

  if (editing)
    return (
      <form
        className="ml-auto flex w-full max-w-[85%] flex-col gap-2 rounded-2xl border border-input bg-card p-2"
        onSubmit={(event) => {
          event.preventDefault()
          again(text.trim(), files)
        }}
        onKeyDown={(event: KeyboardEvent) => {
          if (event.key === 'Escape') setEditing(false)
        }}
      >
        <textarea
          autoFocus
          aria-label={t('prompt.edit')}
          className="field-sizing-content block max-h-64 min-h-10 w-full resize-none bg-transparent px-1.5 py-1 text-base leading-relaxed outline-none md:text-sm"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <div className="flex flex-wrap items-center justify-end gap-2">
          <label className="mr-auto flex items-center gap-2 px-1 text-xs text-muted-foreground">
            <input type="checkbox" checked={files} onChange={(event) => setFiles(event.target.checked)} />
            {t('prompt.files')}
          </label>
          <Button type="button" variant="ghost" size="sm" onClick={() => setEditing(false)}>
            {t('prompt.cancel')}
          </Button>
          <Button type="submit" size="sm" disabled={!text.trim() && item.media.length === 0}>
            {t('prompt.send')}
          </Button>
        </div>
      </form>
    )

  return (
    <div
      ref={own}
      className={cn('group ml-auto flex max-w-[85%] flex-col items-end gap-2', queued && 'opacity-60')}
      onClick={(event: MouseEvent) => {
        if (!(event.target as Element).closest('button, a, video, audio')) setTouched(true)
      }}
    >
      {several && item.author && item.author !== me?.id && (
        <p className="-mb-1 text-xs text-muted-foreground">{nameOf(person(item.author))}</p>
      )}
      <MediaList session={session} media={item.media} from={t('media.attached')} />
      {item.text && (
        <p className="rounded-2xl rounded-br-md bg-secondary px-3.5 py-2 text-sm leading-relaxed whitespace-pre-wrap wrap-anywhere">
          {item.text}
        </p>
      )}
      {(queued || item.dropped) && (
        <p className={cn('flex items-center gap-1 text-xs', item.dropped ? 'text-destructive' : 'text-muted-foreground')}>
          <Icon name={item.dropped ? 'block' : 'schedule'} className="text-[0.875rem]!" />
          {t(item.dropped ? 'prompt.dropped' : 'prompt.queued')}
        </p>
      )}
      {retrying ? (
        <div role="group" aria-label={t('prompt.retry')} className="flex flex-wrap items-center justify-end gap-1">
          <Button variant="outline" size="xs" onClick={() => again(item.text, false)}>
            {t('prompt.retry.chat')}
          </Button>
          <Button variant="outline" size="xs" onClick={() => again(item.text, true)}>
            {t('prompt.retry.files')}
          </Button>
          <button className={action} aria-label={t('prompt.cancel')} onClick={() => setRetrying(false)}>
            <Icon name="close" className="text-[1rem]!" />
          </button>
        </div>
      ) : (
        (changeable || versions.length > 1) && (
          <div className="flex items-center gap-0.5 text-xs text-muted-foreground">
            {changeable && (
              <span
                className={cn(
                  'flex transition-opacity',
                  !touched &&
                    'pointer-events-none opacity-0 group-hover:pointer-events-auto group-hover:opacity-100 focus-within:pointer-events-auto focus-within:opacity-100',
                )}
              >
                <button
                  className={action}
                  aria-label={t('prompt.edit')}
                  onClick={() => {
                    setText(item.text)
                    setEditing(true)
                  }}
                >
                  <Icon name="edit" className="text-[1rem]!" />
                </button>
                <button className={action} aria-label={t('prompt.retry')} onClick={() => setRetrying(true)}>
                  <Icon name="refresh" className="text-[1rem]!" />
                </button>
              </span>
            )}
            {versions.length > 1 && (
              <>
                <button
                  className={action}
                  aria-label={t('prompt.earlier')}
                  disabled={!onVersion || place <= 0}
                  onClick={() => show(place - 1)}
                >
                  <Icon name="chevron_left" className="text-[1rem]!" />
                </button>
                <span className="tabular-nums" aria-label={t('prompt.version', { n: place + 1, count: versions.length })}>
                  {place + 1}/{versions.length}
                </span>
                <button
                  className={action}
                  aria-label={t('prompt.later')}
                  disabled={!onVersion || place >= versions.length - 1}
                  onClick={() => show(place + 1)}
                >
                  <Icon name="chevron_right" className="text-[1rem]!" />
                </button>
              </>
            )}
          </div>
        )
      )}
    </div>
  )
}
