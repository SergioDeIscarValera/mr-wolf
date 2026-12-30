import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { CallView } from '@/components/CallView'
import type { Call, Shown } from '@/lib/call/dial'
import { SILENCE } from '@/lib/call/talk'

afterEach(cleanup)

function drawn(first: Partial<Shown>, folded = false) {
  let shown: Shown = { ...SILENCE, phase: 'open', since: Date.now() / 1000, muted: false, ...first }
  let told = () => {}
  const call: Call = {
    project: 'car',
    shown: () => shown,
    subscribe: (watcher) => {
      told = watcher
      return () => {}
    },
    level: { current: undefined },
    mute: vi.fn(),
    speakLoud: vi.fn(),
    hangUp: vi.fn(),
  }
  const on = { onFold: vi.fn(), onSelect: vi.fn(), onClose: vi.fn() }
  const sessions = [{ id: 's1', project: 'car', title: 'Clean the seats', state: 'busy', active_at: 1 } as const]
  render(<CallView call={call} sessions={sessions} folded={folded} {...on} />)
  return { call, ...on, change: (part: Partial<Shown>) => act(() => ((shown = { ...shown, ...part }), told())) }
}

test('it says what goes on: who speaks, what he looks at, and a microphone that is off', () => {
  const { change } = drawn({})
  const status = () => screen.getByRole('status', { name: '' }).textContent
  expect(status()).toBe('I am listening.')
  const working = () => document.querySelectorAll('.animate-pulse').length > 0
  const mood = () => document.querySelector('.mascot')?.getAttribute('data-mood')
  expect([working(), mood()]).toEqual([false, 'listening'])
  change({ doing: 'look_at_services' })
  expect(status()).toBe('Looking at the services…')
  expect(mood()).toBe('looking')
  expect(working()).toBe(true)
  change({ doing: 'a_tool_nobody_named' })
  expect(status()).toBe('Thinking…')
  change({ speaking: true })
  expect(status()).toBe('Speaking…')
  expect(mood()).toBe('speaking')
  expect(working()).toBe(false)
  change({ speaking: false, doing: undefined, muted: true })
  expect(status()).toBe('Your microphone is off.')
  expect(mood()).toBe('muted')
  change({ hearing: 'How is' })
  expect(mood()).toBe('hearing')
  change({ hearing: '', doing: 'thinking' })
  expect(mood()).toBe('thinking')
  change({ phase: 'away' })
  expect(mood()).toBe('away')
})

test('a session it started leads to it', async () => {
  const { onSelect } = drawn({ lines: [{ type: 'acted', session: 's1', title: 'Clean the seats', started: true }] })
  await userEvent.click(screen.getByRole('button', { name: /Clean the seats/ }))
  expect(onSelect).toHaveBeenCalledWith('s1')
})

test('one that went wrong says why until it is closed, and a goodbye closes it', async () => {
  const { change, onClose } = drawn({ phase: 'over', ended: 'refused', until: Date.now() / 1000 })
  expect(screen.getByText('The account is at its usage limit.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Hang up' })).toBeNull()
  expect(onClose).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(onClose).toHaveBeenCalledOnce()
  change({ ended: 'said' })
  expect(onClose).toHaveBeenCalledTimes(2)
})

test('put away in a strip, it is still muted and hung up from there', async () => {
  const { call, onFold } = drawn({}, true)
  await userEvent.click(screen.getByRole('button', { name: 'Turn the microphone off' }))
  expect(call.mute).toHaveBeenCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'Hang up' }))
  expect(call.hangUp).toHaveBeenCalledOnce()
  await userEvent.click(screen.getByRole('button', { name: 'Show the call' }))
  expect(onFold).toHaveBeenCalledWith(false)
})

test('the loudspeaker is offered only where the page can choose, and pressed when it is on', async () => {
  const { call, change } = drawn({})
  const loudspeaker = () => screen.queryByRole('button', { name: 'Loudspeaker' })
  expect(loudspeaker()).toBeNull()
  change({ loud: false })
  expect(loudspeaker()?.getAttribute('aria-pressed')).toBe('false')
  await userEvent.click(loudspeaker()!)
  expect(call.speakLoud).toHaveBeenCalledWith(true)
  change({ loud: true })
  expect(loudspeaker()?.getAttribute('aria-pressed')).toBe('true')
})

test('locked, it has no button but the one that opens it, and it opens by itself once it is over', async () => {
  const { change } = drawn({})
  const buttons = () => screen.getAllByRole('button').map((one) => one.getAttribute('aria-label') ?? one.textContent)
  await userEvent.click(screen.getByRole('button', { name: 'Lock the screen' }))
  expect(buttons()).toEqual(['Slide to unlock'])
  screen.getByRole('button').focus()
  await userEvent.keyboard('{Enter}')
  expect(buttons()).toContain('Hang up')
  await userEvent.click(screen.getByRole('button', { name: 'Lock the screen' }))
  change({ phase: 'over', ended: 'quiet', until: Date.now() / 1000 })
  expect(buttons()).toContain('Close')
})
