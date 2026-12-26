import { Window } from '@/components/people/Window'
import { You } from '@/components/people/You'
import { usePeople } from '@/hooks/usePeople'
import { t } from '@/lib/i18n'

/** Who is logged in. */
export function Account({ onClose }: { onClose: () => void }) {
  const { me } = usePeople()
  if (!me) return null
  return (
    <Window title={t('people.account')} about={t('people.account.about')} onClose={onClose}>
      <You me={me} />
    </Window>
  )
}
