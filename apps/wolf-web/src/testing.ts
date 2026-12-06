import { vi } from 'vitest'

// jsdom matches no media query, and has no way to ask: every page it draws is wide, under a mouse.
vi.stubGlobal('matchMedia', (query: string) => ({ matches: false, media: query }))
