import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { GitHub } from '@/components/settings/GitHub'
import type { GitHubAccount } from '@/contracts.gen'
import { Crew } from '@/hooks/usePeople'
import { api } from '@/lib/api'

const TYPING: GitHubAccount = { state: 'connecting', code: 'ABCD-1234', address: 'https://github.com/login/device' }
let held: GitHubAccount

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  held = { state: 'disconnected' }
  vi.spyOn(api, 'github').mockImplementation(async () => held)
  vi.spyOn(api, 'connectGitHub').mockImplementation(async () => (held = TYPING))
  vi.spyOn(api, 'disconnectGitHub').mockImplementation(async () => void (held = { state: 'disconnected' }))
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

const hand = () => userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms))

test('the code is shown with the way to GitHub, and the account once it was typed there', async () => {
  const user = hand()
  render(<GitHub />)
  await user.click(await screen.findByRole('button', { name: 'Connect' }))
  expect(await screen.findByText('ABCD-1234')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Open GitHub' }).getAttribute('href')).toBe(TYPING.address)
  held = { state: 'connected', login: 'mia-w' }
  await wait(2000)
  expect(await screen.findByText('@mia-w')).toBeTruthy()
  // Settled, nothing more is asked for.
  const asked = vi.mocked(api.github).mock.calls.length
  await wait(10_000)
  expect(api.github).toHaveBeenCalledTimes(asked)
})

test('a code that ran out says so, and one given up on does not', async () => {
  const user = hand()
  render(<GitHub />)
  await user.click(await screen.findByRole('button', { name: 'Connect' }))
  await screen.findByText('ABCD-1234')
  held = { state: 'disconnected' }
  await wait(2000)
  expect((await screen.findByRole('alert')).textContent).toContain('ran out')
  await user.click(screen.getByRole('button', { name: 'Connect' }))
  await user.click(await screen.findByRole('button', { name: 'Cancel' }))
  expect(await screen.findByRole('button', { name: 'Connect' })).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
})

test('an account is disconnected only once the person says so again', async () => {
  const user = hand()
  held = { state: 'connected', login: 'mia-w' }
  render(<GitHub />)
  await user.click(await screen.findByRole('button', { name: 'Disconnect' }))
  expect(api.disconnectGitHub).not.toHaveBeenCalled()
  await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Disconnect' }))
  expect(await screen.findByRole('button', { name: 'Connect' })).toBeTruthy()
})

test('with none connected, each is told what that means for them', async () => {
  const { unmount } = render(<GitHub />)
  expect(await screen.findByText(/account of the server/)).toBeTruthy()
  unmount()
  const mia = { id: 'mia', name: 'Mia' }
  render(
    <Crew value={{ me: mia, people: [mia] }}>
      <GitHub />
    </Crew>,
  )
  expect(await screen.findByText(/Needed to push/)).toBeTruthy()
})
