/** What an address of the web names: a session of a project, a project alone, or neither. */
export interface Address {
  project?: string
  session?: string
}

export function addressOf({ project, session }: Address) {
  const parts = project ? [project, ...(session ? [session] : [])] : []
  return `/${parts.map(encodeURIComponent).join('/')}`
}

export function readAddress(path: string): Address {
  try {
    const [project, session] = path.split('/').filter(Boolean).map(decodeURIComponent)
    return { project, session }
  } catch {
    return {}
  }
}
