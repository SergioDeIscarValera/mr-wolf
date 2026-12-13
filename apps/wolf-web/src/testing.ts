import { beforeEach, vi } from 'vitest'

// jsdom matches no media query, and has no way to ask: every page it draws is wide, under a mouse.
vi.stubGlobal('matchMedia', (query: string) => ({ matches: false, media: query }))

// What one test leaves in the browser, a draft or an address among it, is no part of the next.
beforeEach(() => {
  localStorage.clear()
  history.replaceState(null, '', '/')
})
