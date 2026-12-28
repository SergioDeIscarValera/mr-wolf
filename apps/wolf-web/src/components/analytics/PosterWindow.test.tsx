import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { PosterWindow } from '@/components/analytics/PosterWindow'
import { LAYOUTS } from '@/lib/analytics/layout'
import { paint } from '@/lib/analytics/paint'

vi.mock('@/lib/analytics/paint', () => ({ paint: vi.fn() }))

const slice = {
  data: { generated_at: 0, sessions: [], turns: [], tokens: [], tools: [], files: [], commits: [], pulls: [] },
  days: [0, 86_400],
  models: new Map<string, string>(),
  range: 'week' as const,
}
const show = () => render(<PosterWindow slice={slice} onClose={() => {}} />)

const button = (name: string) => screen.getByRole<HTMLButtonElement>('button', { name })
const made = () => waitFor(() => expect(button('Download').disabled).toBe(false))

beforeEach(() => {
  vi.mocked(paint).mockResolvedValue()
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((done) => done(new Blob(['png'], { type: 'image/png' })))
  Object.assign(URL, { createObjectURL: () => 'blob:poster', revokeObjectURL: () => {} })
})

afterEach(() => {
  cleanup()
  Reflect.deleteProperty(navigator, 'canShare')
  Reflect.deleteProperty(navigator, 'share')
})

test('the picture says what it shows, and is downloaded under the name of its range', async () => {
  const saved: string[] = []
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    saved.push(`${this.download} ${this.href}`)
  })
  show()
  expect(screen.getByRole('img', { name: '0 tokens. Last 7 days.' })).toBeTruthy()
  await made()
  fireEvent.click(button('Download'))
  expect(saved).toEqual(['mr-wolf-week-landscape.png blob:poster'])
})

test('the other shape is drawn at once, and the file of the one before is not to be had meanwhile', async () => {
  const user = userEvent.setup()
  show()
  await made()
  let drawn = () => {}
  vi.mocked(paint).mockReturnValue(new Promise((done) => (drawn = done)))
  await user.click(screen.getByRole('radio', { name: 'Portrait' }))
  expect(vi.mocked(paint).mock.lastCall?.[2]).toBe(LAYOUTS.portrait)
  expect(button('Download').disabled).toBe(true)
  drawn()
  await made()
})

test('on a phone it starts in the shape of a phone', () => {
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  show()
  expect(screen.getByRole('radio', { name: 'Portrait' }).getAttribute('aria-checked')).toBe('true')
  vi.stubGlobal('matchMedia', () => ({ matches: false }))
})

test('a browser that can neither copy a picture nor hand it over offers the download alone', async () => {
  show()
  await made()
  expect(screen.queryByRole('button', { name: 'Copy the picture' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Share' })).toBeNull()
})

test('changing their mind in the sheet of the phone is no failure, and a refusal is told', async () => {
  const user = userEvent.setup()
  const share = vi.fn().mockRejectedValueOnce(new DOMException('', 'AbortError'))
  Object.assign(navigator, { canShare: () => true, share })
  show()
  await made()
  await user.click(button('Share'))
  expect(share.mock.calls[0][0]).toMatchObject({ text: expect.stringContaining('github.com'), files: [{ name: 'mr-wolf-week-landscape.png', type: 'image/png' }] })
  expect(screen.queryByRole('alert')).toBeNull()
  share.mockRejectedValueOnce(new DOMException('', 'NotAllowedError'))
  await user.click(button('Share'))
  expect((await screen.findByRole('alert')).textContent).toContain('Download the picture instead')
})

test('a picture that cannot be made says so, with nothing to press', async () => {
  vi.mocked(paint).mockRejectedValue(new Error('no canvas'))
  show()
  expect((await screen.findByRole('alert')).textContent).toBe('The picture could not be made.')
  expect(button('Download').disabled).toBe(true)
})
