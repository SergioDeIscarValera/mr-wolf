import { useState } from 'react'
import { Failure } from '@/components/Failure'
import { AddressForm } from '@/components/people/AddressForm'
import { InvitationLink } from '@/components/people/InvitationLink'
import { PersonLine } from '@/components/people/PersonLine'
import { Window } from '@/components/people/Window'
import { RowButton } from '@/components/RowButton'
import { Button } from '@/components/ui/button'
import type { Invitation, Project } from '@/contracts.gen'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { useSending } from '@/hooks/useSending'
import { api } from '@/lib/api'
import { t } from '@/lib/i18n'

/** Who a project is shared with: for whoever owns it to say, and for the rest to see, or leave. */
export function Share({ project, onClose }: { project: Project; onClose: () => void }) {
  const { me, people, person } = usePeople()
  const { sending, error, send } = useSending()
  const [invitation, setInvitation] = useState<Invitation>()
  const { name, owner = '', members = [] } = project
  const mine = owner === me?.id
  const addable = people.filter(({ id, email, gone }) => email && !gone && id !== owner && !members.includes(id))
  const takeOut = (member: string, onDone: () => void) => void send(api.unshare(name, member), onDone)

  return (
    <Window
      title={t('share.title', { name })}
      about={mine ? t('share.about') : t('share.member', { name: nameOf(person(owner)) })}
      onClose={onClose}
    >
      {mine && (
        <AddressForm
          label={t('share.email')}
          action={t('share.add')}
          known={addable}
          send={(email) => api.share(name, email)}
          onDone={(shared) => setInvitation(shared.invitation ?? undefined)}
        />
      )}
      {invitation && <InvitationLink key={invitation.token} invitation={invitation} />}
      <ul className="divide-y">
        <PersonLine person={person(owner)} note={t('share.owner')} />
        {members.map((member) => (
          <PersonLine key={member} person={person(member)}>
            {mine && (
              <RowButton
                label={t('share.remove', { name: nameOf(person(member)), project: name })}
                hint={t('share.remove', { name: nameOf(person(member)), project: name })}
                icon="close"
                onClick={() => takeOut(member, () => setInvitation((held) => (held?.person.id === member ? undefined : held)))}
              />
            )}
          </PersonLine>
        ))}
      </ul>
      <Failure>{error?.message}</Failure>
      {me && !mine && (
        <Button variant="outline" className="justify-self-start" disabled={sending} onClick={() => takeOut(me.id, onClose)}>
          {t('share.leave')}
        </Button>
      )}
    </Window>
  )
}
