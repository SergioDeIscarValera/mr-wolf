import { useState } from 'react'
import { Doorway } from '@/components/Doorway'
import { Field } from '@/components/Field'
import type { Access } from '@/contracts.gen'
import { useSending } from '@/hooks/useSending'
import { ApiError, api } from '@/lib/api'
import { t } from '@/lib/i18n'

/** Asks for the password, and whose it is where more than one person comes in. */
export function Login({ shared, onDone }: { shared?: boolean; onDone: (access: Access) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { sending, error, send } = useSending()
  const mismatched = shared && error instanceof ApiError && error.code === 'wrong_password'
  return (
    <Doorway
      error={mismatched ? t('login.wrong') : error?.message}
      sending={sending}
      ready={Boolean(password && (email || !shared))}
      action={t('login.submit')}
      onSubmit={() => void send(api.login(password, email.trim()), onDone)}
    >
      {shared && (
        <Field
          autoFocus
          label={t('login.email')}
          type="email"
          autoComplete="username"
          aria-invalid={error !== undefined}
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
      )}
      <Field
        autoFocus={!shared}
        label={t('login.password')}
        type="password"
        autoComplete="current-password"
        aria-invalid={error !== undefined}
        value={password}
        onChange={(event) => setPassword(event.target.value)}
      />
    </Doorway>
  )
}
