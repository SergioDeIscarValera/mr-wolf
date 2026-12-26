// After the #, which a browser keeps to itself: no server writes the token down in its log.
const MARK = '#join='

export const linkOf = (token: string) => `${location.origin}/${MARK}${token}`

/** The token of the invitation this page was opened with. */
export const invitationHeld = () => (location.hash.startsWith(MARK) ? location.hash.slice(MARK.length) : undefined)

export const dropInvitation = () => history.replaceState(history.state, '', location.pathname)
