import { useState } from 'react'
import { Team } from '@/components/people/Team'
import { Window } from '@/components/people/Window'
import { You } from '@/components/people/You'
import { usePeople } from '@/hooks/usePeople'
import { t } from '@/lib/i18n'
import { cn } from '@/lib/utils'

const TABS = ['you', 'team'] as const

/** Who is logged in, and for the administrator, who else may be. */
export function Account({ onClose }: { onClose: () => void }) {
  const { me, admin } = usePeople()
  const [shown, setShown] = useState<(typeof TABS)[number]>('you')
  if (!me) return null
  return (
    <Window title={t('people.account')} about={t('people.account.about')} onClose={onClose}>
      {admin && (
        <div role="radiogroup" aria-label={t('people.account')} className="flex rounded-lg border bg-card p-0.5">
          {TABS.map((tab) => (
            <button
              key={tab}
              role="radio"
              aria-checked={shown === tab}
              className={cn(
                'flex-1 rounded-md px-2.5 py-1 text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:py-2',
                shown === tab ? 'bg-primary font-medium text-primary-foreground' : 'text-muted-foreground hover:text-foreground',
              )}
              onClick={() => setShown(tab)}
            >
              {t(`people.${tab}`)}
            </button>
          ))}
        </div>
      )}
      {shown === 'you' ? <You me={me} /> : <Team />}
    </Window>
  )
}
