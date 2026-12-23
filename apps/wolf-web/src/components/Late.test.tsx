import { act, cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { late } from '@/components/Late'

afterEach(cleanup)

const Board = ({ name }: { name: string }) => <p>The board of {name}</p>

test('a part comes once, and is there at once the next time it is shown', async () => {
  const fetch = vi.fn(async () => Board)
  const Late = late(fetch)
  const { unmount } = render(<Late name="health" />)
  expect(screen.queryByText('The board of health')).toBeNull()
  expect(await screen.findByText('The board of health')).toBeTruthy()
  unmount()
  render(<Late name="analytics" />)
  expect(screen.getByText('The board of analytics')).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('a part that is gone, as after an update, offers to reload the page', async () => {
  const Late = late<{ name: string }>(() => Promise.reject(new Error('404')))
  render(<Late name="health" />)
  expect(await screen.findByRole('button', { name: 'Reload the page' })).toBeTruthy()
})

test('a part warmed before it is shown is there at once, and one that failed is asked for again', async () => {
  const fetch = vi.fn(async () => Board).mockRejectedValueOnce(new Error('offline'))
  const Late = late(fetch)
  await act(async () => Late.warm())
  await act(async () => Late.warm())
  render(<Late name="health" />)
  expect(screen.getByText('The board of health')).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(2)
})
