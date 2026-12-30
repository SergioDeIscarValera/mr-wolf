import { Deployment } from '@/components/settings/Deployment'
import { GitHub } from '@/components/settings/GitHub'
import type { Options, UsageStatus } from '@/contracts.gen'
import { usePeople } from '@/hooks/usePeople'
import { t } from '@/lib/i18n'

interface Props {
  options?: Options
  usage?: UsageStatus
}

/** What whoever is here may set. Of the deployment, only the administrator. */
export function SettingsView({ options, usage }: Props) {
  const { admin } = usePeople()
  return (
    <main aria-label={t('settings.title')} className="min-w-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-7xl space-y-4 p-4 sm:p-6">
        <GitHub />
        {admin && <Deployment options={options} usage={usage} />}
      </div>
    </main>
  )
}
