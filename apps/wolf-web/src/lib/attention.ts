import type { SessionInfo } from '@/contracts.gen'

/** The session being looked at is being read: what it holds is not news. */
export const unread = (session: SessionInfo, selected: boolean) => Boolean(session.unread) && !selected

/** Whether a session has something for the person: a question, or words nobody read. */
export const calls = (session: SessionInfo, selected: boolean) =>
  Boolean(session.waiting) || unread(session, selected)
