import { useEffect, useState } from 'react'

const draftOf = (session: string) => `wolf.draft.${session}`

function read(session?: string): string {
  if (!session) return ''
  try {
    return localStorage.getItem(draftOf(session)) ?? ''
  } catch {
    return ''
  }
}

function write(session: string, text: string) {
  try {
    if (text) localStorage.setItem(draftOf(session), text)
    else localStorage.removeItem(draftOf(session))
  } catch {
    // A browser that keeps nothing still holds the draft until the page closes.
  }
}

export const forgetDraft = (session: string) => write(session, '')

/** What was said goes on from what was written. */
export const withSaid = (written: string, said: string) =>
  said && written && !/\s$/.test(written) ? `${written} ${said}` : written + said

/** The message being written to `session`, as this browser kept it. */
export const useDraft = (session?: string) => useState(() => read(session))

/** Keeps the message to `session` in this browser as it is written, until it is sent or emptied. */
export function useKeepDraft(session: string | undefined, text: string) {
  useEffect(() => {
    if (session) write(session, text)
  }, [session, text])
}
