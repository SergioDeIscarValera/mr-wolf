import { useEffect, useState } from 'react'
import type { DeploymentSettings, SettingsChange } from '@/contracts.gen'
import { useSending } from '@/hooks/useSending'
import { api } from '@/lib/api'
import { told } from '@/lib/settings/told'
import { unchanged } from '@/lib/unchanged'

const FETCHING_MS = 1000

/** What the administrator set of the deployment, read again when told that it changed, and
 * each second while a speech model arrives. */
export function useSettings() {
  const [settings, setSettings] = useState<DeploymentSettings>()
  const { error, send } = useSending()
  const fetching = [settings?.hears, settings?.speaks].some((ability) => ability?.state === 'fetching')
  useEffect(() => {
    const read = () => void send(api.settings(), setSettings)
    if (!settings) return read()
    if (!fetching) return
    const timer = setInterval(read, FETCHING_MS)
    return () => clearInterval(timer)
    // oxlint-disable-next-line react/exhaustive-deps -- `send` is new on every draw, and does the same
  }, [Boolean(settings), fetching])
  useEffect(() => {
    // One that cannot be read now leaves what is shown, and what the person was told of their own change.
    const hear = () => void api.settings().then((next) => setSettings(unchanged<DeploymentSettings | undefined>(next)), () => {})
    told.addEventListener('change', hear)
    return () => told.removeEventListener('change', hear)
  }, [])
  return {
    settings,
    error,
    change: (wanted: SettingsChange) => send(api.changeSettings(wanted), setSettings),
    reset: () => send(api.resetSettings(), setSettings),
  }
}
