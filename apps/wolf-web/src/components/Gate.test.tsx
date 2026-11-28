import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { Gate } from '@/components/Gate'
import { ApiError, UNAUTHENTICATED, api } from '@/lib/api'

const inside = (logout?: () => void) => <button onClick={logout}>{logout ? 'Log out' : 'Open house'}</button>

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
  expect(login).toHaveBeenLastCalledWith('please with sugar on top')
  await user.click(await screen.findByText('Log out'))
  expect(await screen.findByLabelText('Password')).toBeTruthy()

  await user.type(screen.getByLabelText('Password'), 'again{Enter}')
  await screen.findByText('Log out')
  window.dispatchEvent(new Event(UNAUTHENTICATED))
  expect(await screen.findByLabelText('Password')).toBeTruthy()
})
