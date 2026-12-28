import { useCallback, useMemo, useState } from 'react'
import { Choices } from '@/components/Choices'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import { Window } from '@/components/Window'
import { usePicture } from '@/hooks/usePicture'
import { LAYOUTS, SHAPES, type Shape } from '@/lib/analytics/layout'
import { paint } from '@/lib/analytics/paint'
import { type Shown, posterOf } from '@/lib/analytics/poster'
import { t } from '@/lib/i18n'
import { copies, copyPicture, savePicture, sharePicture, shares } from '@/lib/picture'
import { REPOSITORY } from '@/lib/repository'

const NARROW = '(max-width: 640px)'
// How much of the screen the picture may take in height, so that its buttons stay in sight.
const TALLEST = 0.6

/** The slice looked at as one picture, for the person to post wherever they like. */
export function PosterWindow({ slice, onClose }: { slice: Shown; onClose: () => void }) {
  const poster = useMemo(() => posterOf(slice), [slice])
  const [shape, setShape] = useState<Shape>(() => (matchMedia(NARROW).matches ? 'portrait' : 'landscape'))
  const layout = LAYOUTS[shape]
  const { canvas, picture, failed } = usePicture(useCallback((surface) => paint(surface, poster, layout), [poster, layout]))
  const [copied, setCopied] = useState(false)
  const [refused, setRefused] = useState(false)
  const name = `mr-wolf-${slice.range}-${shape}.png`
  const sheet = shares()
  const attempt = (act: Promise<void>, done?: () => void) => {
    setRefused(false)
    act.then(done, () => setRefused(true))
  }
  const reshape = (chosen: Shape) => {
    setShape(chosen)
    setCopied(false)
  }
  const ratio = layout.width / layout.height
  return (
    <Window title={t('analytics.poster.title')} about={t('analytics.poster.about')} className="sm:max-w-3xl" onClose={onClose}>
      <Choices label={t('analytics.poster.shape')} options={SHAPES} chosen={shape} says={(each) => t(`analytics.poster.${each}`)} className="justify-self-center" onChoose={reshape} />
      {failed ? (
        <p role="alert" className="text-destructive">
          {t('analytics.poster.failed')}
        </p>
      ) : (
        <canvas
          ref={canvas}
          role="img"
          aria-label={t('analytics.poster.of', { tokens: poster.tokens, period: poster.period })}
          className="justify-self-center rounded-lg border bg-background"
          style={{ aspectRatio: ratio, width: `min(100%, calc(var(--screen) * ${TALLEST * ratio}))` }}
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
