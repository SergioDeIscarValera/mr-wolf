import { useCallback, useMemo, useState } from 'react'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import { Window } from '@/components/Window'
import { usePicture } from '@/hooks/usePicture'
import { SIZE, paint } from '@/lib/analytics/paint'
import { type Shown, posterOf } from '@/lib/analytics/poster'
import { t } from '@/lib/i18n'
import { copies, copyPicture, savePicture, sharePicture, shares } from '@/lib/picture'
import { REPOSITORY } from '@/lib/repository'

/** The slice looked at as one picture, for the person to post wherever they like. */
export function PosterWindow({ slice, onClose }: { slice: Shown; onClose: () => void }) {
  const poster = useMemo(() => posterOf(slice), [slice])
  const { canvas, picture, failed } = usePicture(useCallback((surface) => paint(surface, poster), [poster]))
  const [copied, setCopied] = useState(false)
  const [refused, setRefused] = useState(false)
  const name = `mr-wolf-${slice.range}.png`
  const sheet = shares()
  const attempt = (act: Promise<void>, done?: () => void) => {
    setRefused(false)
    act.then(done, () => setRefused(true))
  }
  return (
    <Window title={t('analytics.poster.title')} about={t('analytics.poster.about')} className="sm:max-w-3xl" onClose={onClose}>
      {failed ? (
        <p role="alert" className="text-destructive">
          {t('analytics.poster.failed')}
        </p>
      ) : (
        <canvas
          ref={canvas}
          role="img"
          aria-label={t('analytics.poster.of', { tokens: poster.tokens, period: poster.period })}
          className="w-full rounded-lg border bg-background"
          style={{ aspectRatio: SIZE.width / SIZE.height }}
        />
      )}
      {refused && (
        <p role="alert" className="text-xs text-destructive">
          {t('analytics.poster.refused')}
        </p>
      )}
      <div className="flex flex-wrap justify-end gap-2 max-sm:*:grow">
        <Button variant="outline" disabled={!picture} onClick={() => picture && savePicture(picture, name)}>
          <Icon name="download" />
          {t('analytics.poster.save')}
        </Button>
        {copies() && (
          <Button variant={sheet ? 'outline' : 'default'} disabled={!picture} onClick={() => picture && attempt(copyPicture(picture), () => setCopied(true))}>
            <Icon name={copied ? 'check' : 'content_copy'} />
            {t(copied ? 'analytics.poster.copied' : 'analytics.poster.copy')}
          </Button>
        )}
        {sheet && (
          <Button disabled={!picture} onClick={() => picture && attempt(sharePicture(picture, name, REPOSITORY))}>
            <Icon name="ios_share" />
            {t('analytics.poster.send')}
          </Button>
        )}
      </div>
    </Window>
  )
}
