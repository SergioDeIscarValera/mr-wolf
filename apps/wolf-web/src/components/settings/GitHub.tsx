import { useEffect, useRef, useState } from 'react'
import { type Asking, Confirm } from '@/components/Confirm'
import { Failure } from '@/components/Failure'
import { Section } from '@/components/health/Gauges'
import { Icon } from '@/components/Icon'
import { Setting } from '@/components/settings/Setting'
import { Button } from '@/components/ui/button'
import type { GitHubAccount } from '@/contracts.gen'
import { usePeople } from '@/hooks/usePeople'
import { useSending } from '@/hooks/useSending'
import { api } from '@/lib/api'
import { copy } from '@/lib/clipboard'
import { t } from '@/lib/i18n'

const TYPING_MS = 2000
const COPIED_MS = 2000

/** The account of GitHub what this person asks for goes out under. */
export function GitHub() {
  const { admin } = usePeople()
  const [account, setAccount] = useState<GitHubAccount>()
  const [unfinished, setUnfinished] = useState(false)
  const { sending, error, send } = useSending()
  const [asking, setAsking] = useState<Asking>()
  const connecting = account?.state === 'connecting'

  useEffect(() => {
    let left = false
    const read = () =>
      void send(api.github(), (next) => {
        if (left) return
        setAccount(next)
        // Nobody gave it up here: GitHub refused it, or the code ran out.
        setUnfinished(connecting && next.state === 'disconnected')
      })
    if (!account) read()
    const timer = connecting ? setInterval(read, TYPING_MS) : undefined
    return () => {
      left = true
      clearInterval(timer)
    }
    // oxlint-disable-next-line react/exhaustive-deps -- `send` is new on every draw, and does the same
  }, [Boolean(account), connecting])

  const connect = () => {
    setUnfinished(false)
    void send(api.connectGitHub(), setAccount)
  }
  const disconnect = () => void send(api.disconnectGitHub(), () => setAccount({ state: 'disconnected' }))
  const askDisconnect = () =>
    setAsking({
      title: t('settings.github.disconnect.title'),
      body: t('settings.github.disconnect.body'),
      action: t('settings.github.disconnect'),
      onConfirm: disconnect,
    })

  const failure = error?.message ?? (unfinished ? t('settings.github.unfinished') : undefined)
  return (
    <Section title="GitHub">
      {account?.state === 'connected' && (
        <Setting
          title={`@${account.login}`}
          control={
            <Button size="sm" variant="outline" disabled={sending} onClick={askDisconnect}>
              {t('settings.github.disconnect')}
            </Button>
          }
        />
      )}
      {account?.state === 'disconnected' && (
        <Setting
          title={t(admin ? 'settings.github.none.admin' : 'settings.github.none')}
          hint={!admin && t('settings.github.none.hint')}
          control={
            <Button size="sm" disabled={sending} onClick={connect}>
              {t('settings.github.connect')}
            </Button>
          }
        />
      )}
      {account?.state === 'connecting' && (
        <Setting
          title={t('settings.github.code')}
          control={<output className="rounded-md bg-muted px-4 py-2 font-mono text-2xl tracking-widest select-all">{account.code}</output>}
        >
          {/* Not where the button to connect was: a second tap on that one would give it up. */}
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" asChild>
              <a href={account.address} target="_blank" rel="noreferrer">
                {t('settings.github.open')}
              </a>
            </Button>
            <Copy text={account.code ?? ''} />
            <Button size="sm" variant="ghost" onClick={disconnect}>
              {t('settings.github.cancel')}
            </Button>
          </div>
        </Setting>
      )}
      {account?.state === 'unavailable' && <Failure>{t('settings.github.unavailable')}</Failure>}
      {failure && (
        <div className="mt-3">
          <Failure>{failure}</Failure>
        </div>
      )}
      <Confirm asking={asking} onDone={() => setAsking(undefined)} />
    </Section>
  )
}

function Copy({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  const fading = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => () => clearTimeout(fading.current), [])
  const take = async () => {
    setCopied(await copy(text))
    clearTimeout(fading.current)
    fading.current = setTimeout(() => setCopied(false), COPIED_MS)
  }
  return (
    <Button size="sm" variant="outline" onClick={() => void take()}>
      <Icon name={copied ? 'check' : 'content_copy'} />
      {t(copied ? 'command.copied' : 'command.copy')}
    </Button>
  )
}
