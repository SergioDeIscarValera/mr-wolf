import { useState } from 'react'
import { Choices } from '@/components/Choices'
import { Team } from '@/components/people/Team'
import { Window } from '@/components/Window'
import { You } from '@/components/people/You'
import { usePeople } from '@/hooks/usePeople'
import { t } from '@/lib/i18n'

const TABS = ['you', 'team'] as const

/** Who is logged in, and for the administrator, who else may be. */
export function Account({ onClose }: { onClose: () => void }) {
  const { me, admin } = usePeople()
  const [shown, setShown] = useState<(typeof TABS)[number]>('you')
  if (!me) return null
  return (
    <Window title={t('people.account')} about={t('people.account.about')} onClose={onClose}>
      {admin && (
        <Choices label={t('people.account')} options={TABS} chosen={shown} says={(tab) => t(`people.${tab}`)} className="*:flex-1" onChoose={setShown} />
      )}
      {shown === 'you' ? <You me={me} /> : <Team />}
    </Window>
  )
}
