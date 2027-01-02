import type { SessionInfo } from '@/contracts.gen'

/** How a session stands to the person, who it needs the most first. */
export const STANDINGS = ['waiting', 'finished', 'working', 'idle'] as const
export type Standing = (typeof STANDINGS)[number]

export function standingOf({ waiting, state, background, unread }: SessionInfo): Standing {
  if (waiting) return 'waiting'
  if (state === 'busy') return 'working'
  if (unread) return 'finished'
  return background ? 'working' : 'idle'
}

const needs = (session: SessionInfo) => standingOf(session) === 'waiting' || standingOf(session) === 'finished'
const rank = (session: SessionInfo) => STANDINGS.indexOf(standingOf(session))

/** Who of the others needs the person, the most first: a question before news, and of each the one that came first. */
export const needy = (sessions: SessionInfo[], shown?: string) =>
  sessions
    .filter((session) => session.id !== shown && needs(session))
    .sort((one, other) => rank(one) - rank(other) || (one.active_at ?? 0) - (other.active_at ?? 0))

/** Who takes the place of the session shown: nobody while it waits for the person, and only a question while it is read. */
export function takesOver(sessions: SessionInfo[], shown: SessionInfo) {
  const next = needy(sessions, shown.id).at(0)
  const standing = standingOf(shown)
  if (!next || standing === 'waiting') return undefined
  return next.waiting || standing === 'working' ? next.id : undefined
}
