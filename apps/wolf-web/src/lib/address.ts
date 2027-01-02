const BOARDS = ['control', 'health', 'analytics', 'jobs', 'settings'] as const
/** What takes the place of a chat: the sessions followed at once, the machine now, what the agents did, the scheduled jobs, or how it is set. */
export type Board = (typeof BOARDS)[number]

/** What an address of the web names: a board, a session of a project, a project alone, or none of them. */
export interface Address {
  board?: Board
  /** Null: a new temporary chat. One left is over, so none is named. */
  project?: string | null
  session?: string
}

// Hidden directories are never projects, so no project has a name that starts like these.
const HIDDEN = '.'
const TEMPORARY = `${HIDDEN}temporary`

export function addressOf({ board, project, session }: Address) {
  if (board) return `/${HIDDEN}${board}`
  const place = project === null ? TEMPORARY : project
  const parts = place ? [place, ...(session ? [session] : [])] : []
  return `/${parts.map(encodeURIComponent).join('/')}`
}

export function readAddress(path: string): Address {
  try {
    const [place, session] = path.split('/').filter(Boolean).map(decodeURIComponent)
    const board = BOARDS.find((name) => place === HIDDEN + name)
    if (board) return { board }
    return { project: place === TEMPORARY ? null : place, session }
  } catch {
    return {}
  }
}
