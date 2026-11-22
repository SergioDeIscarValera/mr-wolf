import { useCallback, useEffect, useState } from 'react'
import type { Project, SessionInfo, UsageStatus } from '@/contracts.gen'
import { api } from '@/lib/api'

const REFRESH_MS = 30_000

/** The projects, the sessions and the usage, refreshed on a timer and on demand. */
export function useWorkspace() {
  const [projects, setProjects] = useState<Project[]>([])
  const [sessions, setSessions] = useState<SessionInfo[]>([])
  const [usage, setUsage] = useState<UsageStatus>()
  const [error, setError] = useState<string>()

  const refresh = useCallback(async () => {
    try {
      const [nextProjects, nextSessions] = await Promise.all([api.projects(), api.sessions()])
      setProjects(nextProjects)
      setSessions(nextSessions)
      setUsage(await api.usage())
      setError(undefined)
    } catch (thrown) {
      setError((thrown as Error).message)
    }
  }, [])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- it sets state after the fetch, not in the effect
    void refresh()
    const timer = setInterval(() => void refresh(), REFRESH_MS)
    return () => clearInterval(timer)
  }, [refresh])

  return { projects, sessions, usage, error, refresh }
}
