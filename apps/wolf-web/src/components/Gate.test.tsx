import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { Gate } from '@/components/Gate'
import { ApiError, UNAUTHENTICATED, api } from '@/lib/api'

const inside = (logout?: () => void) => <button onClick={logout}>{logout ? 'Log out' : 'Open house'}</button>

const PERSON = { id: 'admin', name: 'Winston', email: 'wolf@example.com' }
const CLOSED = { login: true, authenticated: false }

afterEach(cleanup)

test('a deployment with no login shows the app at once, with no way out to offer', async () => {
  vi.spyOn(api, 'access').mockResolvedValue({ login: false, authenticated: true })
  render(<Gate>{inside}</Gate>)
  expect(await screen.findByText('Open house')).toBeTruthy()
})

test('the password opens the app, and a session that ends closes it again', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'access').mockResolvedValue({ login: true, authenticated: false })
  const login = vi
    .spyOn(api, 'login')
    .mockRejectedValueOnce(new ApiError(401, { code: 'wrong_password', message: 'That is not the password.' }))
    .mockResolvedValue({ login: true, authenticated: true })
  vi.spyOn(api, 'logout').mockResolvedValue()
  render(<Gate>{inside}</Gate>)

  await user.type(await screen.findByLabelText('Password'), 'please{Enter}')
  expect((await screen.findByRole('alert')).textContent).toContain('That is not the password.')
  expect(screen.queryByText('Log out')).toBeNull()

  await user.type(screen.getByLabelText('Password'), ' with sugar on top{Enter}')
  expect(login).toHaveBeenLastCalledWith('please with sugar on top', '')
  // Somebody was invited meanwhile: from now on it asks who.
  vi.mocked(api.access).mockResolvedValue({ login: true, authenticated: false, shared: true })
  await user.click(await screen.findByText('Log out'))
  await user.type(await screen.findByLabelText('E-mail'), 'wolf@example.com')

  await user.type(screen.getByLabelText('Password'), 'again{Enter}')
  await screen.findByText('Log out')
  window.dispatchEvent(new Event(UNAUTHENTICATED))
  expect(await screen.findByLabelText('Password')).toBeTruthy()
})

test('where several people come in it asks who, and does not say which of the two was wrong', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'access').mockResolvedValue({ ...CLOSED, shared: true })
  const login = vi
    .spyOn(api, 'login')
    .mockRejectedValueOnce(new ApiError(401, { code: 'wrong_password', message: 'That is not the password.' }))
    .mockResolvedValue({ login: true, authenticated: true, person: PERSON })
  render(<Gate>{(_, person) => <p>Welcome, {person?.name}</p>}</Gate>)

  await user.type(await screen.findByLabelText('Password'), 'please')
  expect(screen.getByRole('button', { name: 'Log in' })).toHaveProperty('disabled', true)
  await user.type(screen.getByLabelText('E-mail'), 'wolf@example.com{Enter}')
  expect((await screen.findByRole('alert')).textContent).toBe('That e-mail and that password do not go together.')
  await user.type(screen.getByLabelText('Password'), '{Enter}')
  expect(await screen.findByText('Welcome, Winston')).toBeTruthy()
  expect(login).toHaveBeenLastCalledWith('please', 'wolf@example.com')
})
