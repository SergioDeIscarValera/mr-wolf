import { useState } from 'react'
import { Icon } from '@/components/Icon'
import { Button } from '@/components/ui/button'
import type { Invitation } from '@/contracts.gen'
import { nameOf } from '@/hooks/usePeople'
import { day } from '@/lib/analytics/format'
import { copy } from '@/lib/clipboard'
import { t } from '@/lib/i18n'
import { linkOf } from '@/lib/invitation'

/** The link that lets somebody in, for whoever made it to hand over. */
export function InvitationLink({ invitation }: { invitation: Invitation }) {
  const [copied, setCopied] = useState(false)
  const name = nameOf(invitation.person)
  const link = linkOf(invitation.token)
  return (
    <section aria-label={t('people.link', { name })} className="flex flex-col gap-2 rounded-lg border border-primary/40 bg-primary/10 p-3">
      <p className="text-xs wrap-anywhere">{t('people.link.about', { name, when: day(invitation.expires_at) })}</p>
      <div className="flex gap-2">
        <input
          readOnly
          aria-label={t('people.link', { name })}
          className="h-8 min-w-0 flex-1 rounded-lg border border-input bg-card px-2 font-mono text-xs outline-none focus:border-ring/60"
          value={link}
          onFocus={(event) => event.target.select()}
        />
        <Button type="button" onClick={() => void copy(link).then(setCopied)}>
          <Icon name={copied ? 'check' : 'content_copy'} />
          {t(copied ? 'people.link.copied' : 'people.link.copy')}
        </Button>
      </div>
    </section>
  )
}
