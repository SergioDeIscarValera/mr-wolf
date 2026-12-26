import { useState } from 'react'
import { type Asking, Confirm } from '@/components/Confirm'
import { Failure } from '@/components/Failure'
import { AddressForm } from '@/components/people/AddressForm'
import { InvitationLink } from '@/components/people/InvitationLink'
import { PersonLine } from '@/components/people/PersonLine'
import { RowButton } from '@/components/RowButton'
import type { Invitation } from '@/contracts.gen'
import { nameOf, usePeople } from '@/hooks/usePeople'
import { useSending } from '@/hooks/useSending'
import { api } from '@/lib/api'
import { t } from '@/lib/i18n'

/** Everybody who comes in, for the administrator to bring in or take out. */
export function Team() {
  const { me, people } = usePeople()
  const { error, send } = useSending()
  const [invitation, setInvitation] = useState<Invitation>()
  const [asking, setAsking] = useState<Asking>()
  const askRemove = (id: string, name: string) =>
    setAsking({
      title: t('confirm.remove.title', { name }),
      body: t('confirm.remove.body'),
      action: t('confirm.remove.action'),
      onConfirm: () => void send(api.removePerson(id), () => setInvitation(undefined)),
    })
  return (
    <>
      {me?.email ? (
        <AddressForm label={t('people.invite.email')} action={t('people.invite')} send={api.invite} onDone={setInvitation} />
      ) : (
        <p className="text-muted-foreground">{t('people.invite.yourself')}</p>
      )}
      {invitation && <InvitationLink key={invitation.token} invitation={invitation} />}
      <Failure>{error?.message}</Failure>
      <ul className="divide-y">
        {people
          .filter(({ gone }) => !gone)
          .map((person) => {
            const name = nameOf(person)
            return (
              <PersonLine key={person.id} person={person} note={person.id === me?.id ? t('people.admin') : undefined}>
                {person.id !== me?.id && (
                  <>
                    <RowButton
                      label={t('people.link.new', { name })}
                      hint={t('people.link.new.hint')}
                      icon="link"
                      onClick={() => void send(api.readmit(person.id), setInvitation)}
                    />
                    <RowButton
                      label={t('people.remove', { name })}
                      hint={t('people.remove', { name })}
                      icon="delete"
                      onClick={() => askRemove(person.id, name)}
                    />
                  </>
                )}
              </PersonLine>
            )
          })}
      </ul>
      <Confirm asking={asking} onDone={() => setAsking(undefined)} />
    </>
  )
}
