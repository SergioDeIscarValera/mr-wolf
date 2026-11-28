import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ProjectList } from '@/components/ProjectList'

afterEach(cleanup)

const PROJECTS = [{ name: 'car' }, { name: 'house' }]

function list(filter = '') {
  const actions = { onOpen: vi.fn(), onCreate: vi.fn(), onRename: vi.fn(), onDelete: vi.fn() }
  render(<ProjectList projects={PROJECTS} filter={filter} {...actions} />)
  return actions
}

test('a new project is named in place, and Escape makes nothing', async () => {
  const user = userEvent.setup()
  const { onCreate } = list()
  await user.click(screen.getByRole('button', { name: 'New project' }))
  await user.keyboard('{Escape}')
  expect(onCreate).not.toHaveBeenCalled()

  await user.click(screen.getByRole('button', { name: 'New project' }))
  await user.type(screen.getByLabelText('Name of the new project'), ' garage {Enter}')
  expect(onCreate).toHaveBeenCalledWith('garage')
  expect(screen.getByRole('button', { name: 'New project' })).toBeTruthy()
})

test('finding a project only narrows the list: it makes nothing', () => {
  list(' CAR ')
  expect(screen.getByText('car')).toBeTruthy()
  expect(screen.queryByText('house')).toBeNull()
  cleanup()
  list('garage')
  expect(screen.getByText('Nothing matches “garage”.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /garage/ })).toBeNull()
})

test('a project is renamed in place, and Escape leaves it alone', async () => {
  const user = userEvent.setup()
  const { onRename } = list()
  await user.click(screen.getByRole('button', { name: 'Rename car' }))
  await user.keyboard('{Escape}')
  expect(onRename).not.toHaveBeenCalled()

  await user.click(screen.getByRole('button', { name: 'Rename car' }))
  await user.clear(screen.getByLabelText('New name for car'))
  await user.keyboard('chevy-nova{Enter}')
  expect(onRename).toHaveBeenCalledWith('car', 'chevy-nova')
})

test('a project goes to the bin only after a second, deliberate click', async () => {
  const user = userEvent.setup()
  const { onDelete, onOpen } = list()
  await user.click(screen.getByRole('button', { name: 'Bin house' }))
  await user.click(screen.getByRole('button', { name: 'Keep' }))
  expect(onDelete).not.toHaveBeenCalled()

  await user.click(screen.getByRole('button', { name: 'Bin house' }))
  await user.click(screen.getByRole('button', { name: 'Bin it' }))
  expect(onDelete).toHaveBeenCalledWith('house')
  expect(onOpen).not.toHaveBeenCalled()
})
