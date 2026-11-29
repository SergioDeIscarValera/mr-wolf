import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { BrowserPick } from '@/components/BrowserPick'
import type { Options } from '@/contracts.gen'

afterEach(cleanup)

const OPTIONS: Options = { models: [], model: null, effort: 'medium', levels: [], browsers: ['server', 'laptop'], browser: 'server' }

test('it shows the browser the session holds, or that it has none', () => {
  const { rerender } = render(<BrowserPick options={OPTIONS} browser="laptop" disabled={false} onChange={vi.fn()} />)
  expect(screen.getByRole('combobox', { name: 'Browser of this session' }).textContent).toBe('laptop')
  rerender(<BrowserPick options={OPTIONS} browser="" disabled={false} onChange={vi.fn()} />)
  expect(screen.getByRole('combobox').textContent).toBe('No browser')
})

test('a deployment with no browser shows no choice at all', () => {
  render(<BrowserPick options={{ ...OPTIONS, browsers: [] }} browser="" disabled={false} onChange={vi.fn()} />)
  expect(screen.queryByRole('combobox')).toBeNull()
})

test('it cannot change while a turn is running', () => {
  render(<BrowserPick options={OPTIONS} browser="server" disabled onChange={vi.fn()} />)
  expect((screen.getByRole('combobox') as HTMLButtonElement).disabled).toBe(true)
})
