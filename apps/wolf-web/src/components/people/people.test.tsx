import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { Account } from '@/components/people/Account'
import type { Person } from '@/contracts.gen'
import { Crew } from '@/hooks/usePeople'
import { api } from '@/lib/api'

const WINSTON: Person = { id: 'admin', name: 'Winston', email: 'wolf@example.com' }
const MIA: Person = { id: 'm1', name: 'Mia Wallace', email: 'mia@example.com' }
const BUTCH: Person = { id: 'b1', email: 'butch@example.com', invited: true }
const GONE: Person = { id: 'v1', name: 'Vincent', gone: true }
const PEOPLE = [WINSTON, MIA, BUTCH, GONE]

const as = (me: Person, children: ReactNode) => render(<Crew value={{ me, people: PEOPLE }}>{children}</Crew>)
const invitation = (person: Person) => ({ person, token: 't0ken', expires_at: Date.now() / 1000 + 7 * 24 * 3600 })

afterEach(cleanup)

test('the administrator invites people and takes them out, once asked', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'logins').mockResolvedValue([])
  const readmit = vi.spyOn(api, 'readmit').mockResolvedValue(invitation(MIA))
  const remove = vi.spyOn(api, 'removePerson').mockResolvedValue()
  as(WINSTON, <Account onClose={() => {}} />)
  expect(screen.getByText(/\.\/wolf password/)).toBeTruthy()
  await user.click(screen.getByRole('radio', { name: 'People' }))
  expect(screen.queryByText('Vincent')).toBeNull()
  expect(screen.getByText(/Invited, not in yet/)).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'New invitation for Mia Wallace' }))
  expect(readmit).toHaveBeenCalledWith('m1')
  expect(await screen.findByRole('region', { name: 'Invitation for Mia Wallace' })).toBeTruthy()

  await user.click(screen.getByRole('button', { name: 'Take Mia Wallace out' }))
  expect(remove).not.toHaveBeenCalled()
  await user.click(await screen.findByRole('button', { name: 'Take them out' }))
  await waitFor(() => expect(remove).toHaveBeenCalledWith('m1'))
})

test('an administrator with no address is told to say it before inviting', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'logins').mockResolvedValue([])
  as({ id: 'admin' }, <Account onClose={() => {}} />)
  await user.click(screen.getByRole('radio', { name: 'People' }))
  expect(screen.getByText(/Say your own name and e-mail first/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Invite' })).toBeNull()
})

test('a person changes who they are and their password, and turns away another browser', async () => {
  const user = userEvent.setup()
  const entry = { agent: 'Mozilla/5.0 (X11; Linux x86_64) Chrome/150.0 Safari/537.36', created_at: 1, seen_at: Date.now() / 1000 }
  const logins = vi.spyOn(api, 'logins').mockResolvedValue([
    { ...entry, id: 'here', current: true },
    { ...entry, id: 'there', agent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) Version/26.0 Safari/604.1' },
  ])
  const close = vi.spyOn(api, 'closeLogin').mockResolvedValue()
  const change = vi.spyOn(api, 'changeMe').mockResolvedValue(MIA)
  as(MIA, <Account onClose={() => {}} />)
  // Bringing people in is not for everybody.
  expect(screen.queryByRole('radio')).toBeNull()

  expect(screen.getByRole('button', { name: 'Save' })).toHaveProperty('disabled', true)
  await user.type(screen.getByLabelText('Name'), ' W.')
  await user.click(screen.getByRole('button', { name: 'Save' }))
  expect(change).toHaveBeenLastCalledWith({ name: 'Mia Wallace W.', email: 'mia@example.com' })

  await user.type(screen.getByLabelText('The one you have'), 'royale with cheese')
  await user.type(screen.getByLabelText(/A new one/), 'five dollar milkshake{Enter}')
  expect(change).toHaveBeenLastCalledWith({ current: 'royale with cheese', password: 'five dollar milkshake' })
  expect(await screen.findByText(/Your other browsers are out/)).toBeTruthy()

  expect(await screen.findByText('Chrome on Linux')).toBeTruthy()
  logins.mockResolvedValue([{ ...entry, id: 'here', current: true }])
  await user.click(screen.getByRole('button', { name: 'Log out Safari on iPhone' }))
  expect(close).toHaveBeenCalledWith('there')
  await waitFor(() => expect(screen.queryByText('Safari on iPhone')).toBeNull())
})
