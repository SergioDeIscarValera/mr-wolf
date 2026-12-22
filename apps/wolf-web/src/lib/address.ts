/** What an address of the web names: a session of a project, a project alone, or neither. */
export interface Address {
  /** Null: a new temporary chat. One left is over, so none is named. */
  project?: string | null
  session?: string
}

// Hidden directories are never projects, so no project has this name.
const TEMPORARY = '.temporary'

export function addressOf({ project, session }: Address) {
  const place = project === null ? TEMPORARY : project
  const parts = place ? [place, ...(session ? [session] : [])] : []
  return `/${parts.map(encodeURIComponent).join('/')}`
}

export function readAddress(path: string): Address {
  try {
    const [place, session] = path.split('/').filter(Boolean).map(decodeURIComponent)
    return { project: place === TEMPORARY ? null : place, session }
  } catch {
    return {}
  }
}
