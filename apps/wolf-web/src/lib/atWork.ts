import type { Project, SessionInfo } from '@/contracts.gen'

/** The sessions of a project that go on: neither they nor their project are archived, and none is a temporary chat. */
export function atWork(projects: Project[], sessions: SessionInfo[]) {
  const working = new Set(projects.filter(({ archived }) => !archived).map(({ name }) => name))
  return sessions.filter(({ project, archived }) => !archived && project !== null && working.has(project))
}
