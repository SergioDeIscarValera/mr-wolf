import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { Thinking } from '@/components/Thinking'
import type { Options } from '@/contracts.gen'

const OPTIONS: Options = {
  models: [
    { id: 'haiku', name: 'Haiku 5.5', efforts: ['low', 'medium'] },
    { id: 'opus', name: 'Opus 5.5', efforts: ['medium', 'high'] },
  ],
  model: 'haiku',
  effort: 'medium',
  levels: [
    { name: 'Low', model: 'haiku', effort: 'medium' },
    { name: 'High', model: 'opus', effort: 'high' },
  ],
}

beforeEach(() => localStorage.clear())
afterEach(cleanup)

test('a level sets the model and the effort behind its name', async () => {
  const user = userEvent.setup()
  const onChange = vi.fn()
  render(<Thinking of="s1" options={OPTIONS} model="haiku" effort="medium" disabled={false} onChange={onChange} />)
  expect(screen.getByRole('radio', { name: 'Low' }).getAttribute('aria-checked')).toBe('true')
  await user.click(screen.getByRole('radio', { name: 'High' }))
  expect(onChange).toHaveBeenCalledWith({ model: 'opus', effort: 'high' })
})

test('a session on something no level names shows none taken', () => {
  render(<Thinking of="s1" options={OPTIONS} model="opus" effort="medium" disabled={false} onChange={vi.fn()} />)
  for (const level of screen.getAllByRole('radio')) expect(level.getAttribute('aria-checked')).toBe('false')
})

test('the detail is one press away and stays where it was left', async () => {
  const user = userEvent.setup()
  const { unmount } = render(
    <Thinking of="s1" options={OPTIONS} model="haiku" effort="medium" disabled={false} onChange={vi.fn()} />,
  )
  await user.click(screen.getByRole('button', { name: 'Choose the model and the effort' }))
  expect(screen.getByLabelText('Model')).toBeTruthy()
  expect(screen.getByLabelText('Effort')).toBeTruthy()
  expect(screen.queryByRole('radiogroup')).toBeNull()
  unmount()
  render(<Thinking of="s1" options={OPTIONS} model="haiku" effort="medium" disabled={false} onChange={vi.fn()} />)
  expect(screen.getByLabelText('Model')).toBeTruthy()
})

test('nothing changes under a running turn', () => {
  render(<Thinking of="s1" options={OPTIONS} model="haiku" effort="medium" disabled onChange={vi.fn()} />)
  for (const level of screen.getAllByRole('radio')) expect((level as HTMLButtonElement).disabled).toBe(true)
})

test('each session and each job is shown its own way: one in detail leaves the others in levels', async () => {
  const one = render(
    <Thinking of="s1" options={OPTIONS} model="haiku" effort="medium" disabled={false} onChange={vi.fn()} />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Choose the model and the effort' }))
  expect(screen.queryByRole('radiogroup')).toBeNull()
  one.unmount()

  const other = render(
    <Thinking of="j1" options={OPTIONS} model="haiku" effort="medium" disabled={false} onChange={vi.fn()} />,
  )
  expect(screen.getByRole('radiogroup')).toBeTruthy()
  other.unmount()

  render(<Thinking of="s1" options={OPTIONS} model="haiku" effort="medium" disabled={false} onChange={vi.fn()} />)
  expect(screen.queryByRole('radiogroup')).toBeNull()
})
