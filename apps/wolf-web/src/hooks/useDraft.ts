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

/** The message being written to `session`, kept by this browser until it is sent or emptied. */
export function useDraft(session?: string) {
  const [text, setText] = useState(() => read(session))
  useEffect(() => {
    if (session) write(session, text)
  }, [session, text])
  return [text, setText] as const
}
