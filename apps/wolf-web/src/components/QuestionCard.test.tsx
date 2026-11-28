import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { QuestionCard } from '@/components/QuestionCard'
import type { Item } from '@/lib/transcript'

afterEach(cleanup)

const item: Extract<Item, { kind: 'question' }> = {
  kind: 'question',
  seq: 2,
  open: true,
  request: {
    type: 'question.request',
    request_id: 'q1',
    questions: [
      { question: 'Cans or bottles?', header: 'Format', options: [{ label: 'Cans' }, { label: 'Bottles' }] },
      { question: 'Which extras?', options: [{ label: 'Ice' }, { label: 'Lemon' }], multiple: true },
    ],
  },
}

test('every question needs an answer: one choice, several, or the person\'s own words', async () => {
  const user = userEvent.setup()
  const onReply = vi.fn()
  render(<QuestionCard item={item} onReply={onReply} />)
  const send = screen.getByRole('button', { name: 'Answer' })

  await user.click(screen.getByRole('button', { name: 'Cans' }))
  await user.click(screen.getByRole('button', { name: 'Bottles' }))
  expect((send as HTMLButtonElement).disabled).toBe(true)
  await user.click(screen.getByRole('button', { name: 'Ice' }))
  await user.click(screen.getByRole('button', { name: 'Lemon' }))
  await user.click(send)
  expect(onReply).toHaveBeenCalledWith('q1', { 'Cans or bottles?': 'Bottles', 'Which extras?': 'Ice, Lemon' })
  expect(screen.queryByRole('button', { name: 'Answer' })).toBeNull()
})

test('words of their own replace the choices of that question', async () => {
  const user = userEvent.setup()
  const onReply = vi.fn()
  render(<QuestionCard item={item} onReply={onReply} />)
  await user.click(screen.getByRole('button', { name: 'Cans' }))
  await user.type(screen.getByLabelText('Your own answer to: Cans or bottles?'), 'Two litre bottles')
  await user.type(screen.getByLabelText('Your own answer to: Which extras?'), 'None')
  await user.click(screen.getByRole('button', { name: 'Answer' }))
  expect(onReply).toHaveBeenCalledWith('q1', { 'Cans or bottles?': 'Two litre bottles', 'Which extras?': 'None' })
})

test('an answered question shows what was chosen, and one left behind says so', () => {
  const answers = { 'Cans or bottles?': 'Cans', 'Which extras?': 'Ice' }
  render(<QuestionCard item={{ ...item, open: false, answers }} onReply={vi.fn()} />)
  expect(screen.getByText('Cans')).toBeTruthy()
  cleanup()
  render(<QuestionCard item={{ ...item, open: false }} onReply={vi.fn()} />)
  expect(screen.getAllByText('Not answered.')).toHaveLength(2)
})
