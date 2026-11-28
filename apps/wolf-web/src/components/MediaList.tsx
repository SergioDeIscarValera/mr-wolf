import { Icon } from '@/components/Icon'
import type { Media } from '@/contracts.gen'
import { api } from '@/lib/api'
import { t } from '@/lib/i18n'

const size = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`

/** What came with a message, shown as what it is: a picture, a sound, a film, or a file to open. */
export function MediaList({ session, media, from }: { session: string; media: Media[]; from: string }) {
  const kept = media.filter(({ id }) => id)
  if (kept.length === 0) return null
  return (
    <div className="flex flex-wrap gap-2">
      {kept.map(({ id, mime, name, size: bytes = 0 }) => {
        const url = api.media(session, id as string)
        const label = name || t('media.from', { tool: from })
        if (mime.startsWith('image/'))
          return (
            <a key={id} href={url} target="_blank" rel="noreferrer" title={t('media.open')} className="block">
              <img
                src={url}
                alt={label}
                loading="lazy"
                className="max-h-72 max-w-full rounded-lg border bg-card object-contain"
              />
            </a>
          )
        if (mime.startsWith('audio/'))
          return <audio key={id} controls preload="none" src={url} aria-label={label} className="w-full" />
        if (mime.startsWith('video/'))
          return (
            <video
              key={id}
              controls
              preload="metadata"
              src={url}
              aria-label={label}
              className="max-h-80 max-w-full rounded-lg border bg-card"
            />
          )
        return (
          <a
            key={id}
            href={url}
            target="_blank"
            rel="noreferrer"
            className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Icon name="draft" className="text-[1.125rem]! text-muted-foreground" />
            <span className="truncate">{label}</span>
            <span className="text-xs text-muted-foreground">{size(bytes)}</span>
          </a>
        )
      })}
    </div>
  )
}
