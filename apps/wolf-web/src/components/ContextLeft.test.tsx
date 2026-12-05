import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { ContextLeft } from '@/components/ContextLeft'

afterEach(cleanup)

test('the share of context left is said, and darkens as it runs out', () => {
  render(<ContextLeft gauge={{ used: 950, limit: 1000, model: 'claude-opus-5-5' }} />)
  const meter = screen.getByRole('meter', { name: '5% of the context left before it is compacted' })
  expect(meter.getAttribute('aria-valuenow')).toBe('5')
  expect(meter.className).toContain('text-destructive')
})

test('a context that is still roomy stays quiet', () => {
  render(<ContextLeft gauge={{ used: 100, limit: 1000, model: 'claude-opus-5-5' }} />)
  expect(screen.getByRole('meter').className).toContain('text-muted-foreground')
})
