import { useEffect, useState } from 'react'
import { Doorway } from '@/components/Doorway'
import { Field } from '@/components/Field'
import { Button } from '@/components/ui/button'
import type { Access, Person } from '@/contracts.gen'
import { useSending } from '@/hooks/useSending'
import { api } from '@/lib/api'
import { t } from '@/lib/i18n'
import { PASSWORD_LENGTH } from '@/lib/password'

interface Props {
  /** The token of the invitation. */
  token: string
  onDone: (access: Access) => void
  onLeave: () => void
}

/** Takes an invitation up: whoever holds it says their name and chooses a password. */
export function Join({ token, onDone, onLeave }: Props) {
  const [person, setPerson] = useState<Person>()
  const [refused, setRefused] = useState<string>()
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const { sending, error, send } = useSending()
  useEffect(() => {
    api.invited(token).then(
      (invited) => {
        setPerson(invited)
        setName(invited.name ?? '')
      },
      (thrown: Error) => setRefused(thrown.message),
    )
  }, [token])
  return (
    <Doorway
      error={refused ?? error?.message}
      sending={sending}
      ready={Boolean(person && name.trim() && password.length >= PASSWORD_LENGTH)}
      action={t('join.submit')}
      onSubmit={() => void send(api.join({ token, name: name.trim(), password }), onDone)}
    >
      {person && (
        <>
          <p className="mb-1 text-center text-sm text-muted-foreground">{t('join.about')}</p>
          <Field label={t('login.email')} type="email" autoComplete="username" readOnly value={person.email} />
          <Field
            autoFocus
            label={t('join.name')}
            autoComplete="name"
            maxLength={60}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <Field
            label={t('join.password')}
            hint={t('join.password.hint')}
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </>
      )}
      {refused && (
        <Button type="button" variant="outline" onClick={onLeave}>
          {t('join.login')}
        </Button>
      )}
    </Doorway>
  )
}
