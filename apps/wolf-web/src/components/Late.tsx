import { type ComponentType, useEffect, useState } from 'react'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'
import { t } from '@/lib/i18n'

/** A part of the screen that comes the first time it is shown, apart from what every visit needs. */
export function late<P extends object>(fetch: () => Promise<ComponentType<P>>) {
  let here: ComponentType<P> | undefined
  return function Late(props: P) {
    const [View, setView] = useState(() => here)
    const [failed, setFailed] = useState(false)
    useEffect(() => {
      if (here) return
      fetch().then(
        (view) => {
          here = view
          setView(() => view)
        },
        () => setFailed(true),
      )
    }, [])
    if (View) return <View {...props} />
    return (
      <div className="grid min-w-0 flex-1 place-items-center p-6">
        {failed ? (
          // The usual reason is a deployment that moved on: the page of before names files that are gone.
          <div role="alert" className="flex flex-col items-center gap-3 text-center">
            <p className="text-muted-foreground">{t('late.failed')}</p>
            <Button size="sm" onClick={() => window.location.reload()}>
              {t('late.reload')}
            </Button>
          </div>
        ) : (
          <Spinner className="size-6" />
        )}
      </div>
    )
  }
}
