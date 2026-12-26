import type { FormEvent, ReactNode } from 'react'
import { Failure } from '@/components/Failure'
import { Logo, Wordmark } from '@/components/Logo'
import { Spinner } from '@/components/Spinner'
import { Button } from '@/components/ui/button'

interface Props {
  children: ReactNode
  error?: string
  sending: boolean
  ready: boolean
  action: string
  onSubmit: () => void
}

/** What stands in front of the app: the few things asked of whoever wants in. */
export function Doorway({ children, error, sending, ready, action, onSubmit }: Props) {
  const submit = (event: FormEvent) => {
    event.preventDefault()
    onSubmit()
  }
  return (
    <main className="grid h-(--screen) place-items-center overflow-y-auto p-6">
      <form onSubmit={submit} className="flex w-full max-w-xs flex-col gap-3">
        <h1 className="mb-4 flex flex-col items-center gap-4 text-4xl">
          <Logo tie className="size-20" />
          <Wordmark />
        </h1>
        {children}
        <Failure>{error}</Failure>
        <Button type="submit" disabled={!ready || sending}>
          {sending ? <Spinner className="size-4" /> : action}
        </Button>
      </form>
    </main>
  )
}
