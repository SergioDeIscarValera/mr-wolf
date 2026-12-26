import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { OwnPrompt } from '@/components/OwnPrompt'
import { Account } from '@/components/people/Account'
import { Share } from '@/components/people/Share'
import { SessionLink } from '@/components/SessionLink'
import type { Person, Project } from '@/contracts.gen'
import { Crew } from '@/hooks/usePeople'
import { api } from '@/lib/api'
import type { Said } from '@/lib/transcript'

const WINSTON: Person = { id: 'admin', name: 'Winston', email: 'wolf@example.com' }
const MIA: Person = { id: 'm1', name: 'Mia Wallace', email: 'mia@example.com' }
const BUTCH: Person = { id: 'b1', email: 'butch@example.com', invited: true }
const GONE: Person = { id: 'v1', name: 'Vincent', gone: true }
const PEOPLE = [WINSTON, MIA, BUTCH, GONE]
const CAR: Project = { name: 'car', owner: 'admin', members: ['m1'] }

const as = (me: Person, children: ReactNode) => render(<Crew value={{ me, people: PEOPLE }}>{children}</Crew>)
const invitation = (person: Person) => ({ person, token: 't0ken', expires_at: Date.now() / 1000 + 7 * 24 * 3600 })

afterEach(cleanup)

test('the owner shares a project by e-mail, hands over the link of somebody new and takes people out', async () => {
  const user = userEvent.setup()
  const share = vi.spyOn(api, 'share').mockResolvedValue({ project: CAR, invitation: invitation(BUTCH) })
  const unshare = vi.spyOn(api, 'unshare').mockResolvedValue()
  as(WINSTON, <Share project={CAR} onClose={() => {}} />)
  const offered = [...document.querySelectorAll('datalist option')].map((option) => option.getAttribute('value'))
  expect(offered).toEqual(['butch@example.com'])

  await user.type(screen.getByLabelText('E-mail of whoever you add'), 'butch@example.com{Enter}')
  expect(share).toHaveBeenCalledWith('car', 'butch@example.com')
  const link = await screen.findByRole('region', { name: 'Invitation for butch@example.com' })
  expect(within(link).getByRole('textbox')).toHaveProperty('value', `${location.origin}/#join=t0ken`)
  await user.click(within(link).getByRole('button', { name: 'Copy' }))
  expect(await within(link).findByText('Copied')).toBeTruthy()
  expect(await navigator.clipboard.readText()).toBe(`${location.origin}/#join=t0ken`)

  await user.click(screen.getByRole('button', { name: 'Take Mia Wallace out of car' }))
  expect(unshare).toHaveBeenCalledWith('car', 'm1')
})

test('the owner gives a project to a member, once asked', async () => {
  const user = userEvent.setup()
  const give = vi.spyOn(api, 'giveProject').mockResolvedValue({ ...CAR, owner: 'm1', members: ['admin'] })
  as(WINSTON, <Share project={CAR} onClose={() => {}} />)
  await user.click(screen.getByRole('button', { name: 'Make Mia Wallace the owner of car' }))
  expect(await screen.findByText('Give car to Mia Wallace?')).toBeTruthy()
  expect(give).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Make them the owner' }))
  await waitFor(() => expect(give).toHaveBeenCalledWith('car', 'm1'))
})

test('a member sees whose the project is and may only leave it', async () => {
  const user = userEvent.setup()
  const unshare = vi.spyOn(api, 'unshare').mockResolvedValue()
  const close = vi.fn()
  as(MIA, <Share project={CAR} onClose={close} />)
  expect(screen.getByText(/It belongs to Winston/)).toBeTruthy()
  expect(screen.queryByRole('textbox')).toBeNull()
  expect(screen.queryByRole('button', { name: /Take|Make/ })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Leave the project' }))
  await waitFor(() => expect(close).toHaveBeenCalled())
  expect(unshare).toHaveBeenCalledWith('car', 'm1')
})

test('what kept a project from being shared is said where it was asked', async () => {
  const user = userEvent.setup()
  vi.spyOn(api, 'share').mockRejectedValue(new Error('Nobody here has that e-mail.'))
  as(WINSTON, <Share project={CAR} onClose={() => {}} />)
  await user.type(screen.getByLabelText('E-mail of whoever you add'), 'jules@example.com{Enter}')
  expect((await screen.findByRole('alert')).textContent).toContain('Nobody here')
  expect(screen.getByLabelText('E-mail of whoever you add')).toHaveProperty('value', 'jules@example.com')
})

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

test('a session and a prompt of somebody else say whose they are, and mine say nothing', () => {
  const said = (seq: number, author: string): Said => ({ kind: 'prompt', seq, text: 'Clean it.', media: [], sender: '', author })
  as(
    WINSTON,
    <>
      <SessionLink session={{ id: 's1', project: 'car', state: 'idle', owner: 'm1' }} selected={false} onSelect={() => {}} />
      <SessionLink session={{ id: 's2', project: 'car', state: 'idle', owner: 'admin' }} selected={false} onSelect={() => {}} />
      <OwnPrompt session="s1" item={said(1, 'm1')} />
      <OwnPrompt session="s1" item={said(2, 'admin')} />
    </>,
  )
  expect(screen.getByText('Opened by Mia Wallace')).toBeTruthy()
  expect(screen.queryByText('Opened by Winston')).toBeNull()
  expect(screen.getByText('Mia Wallace')).toBeTruthy()
  expect(screen.queryByText('Winston')).toBeNull()
})
