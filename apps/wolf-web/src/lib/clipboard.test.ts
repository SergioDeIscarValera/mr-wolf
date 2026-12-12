import { expect, test, vi } from 'vitest'
import { copy } from '@/lib/clipboard'

test('copied the old way, the focus goes back to where it was', async () => {
  vi.stubGlobal('navigator', { clipboard: { writeText: () => Promise.reject(new Error('not secure')) } })
  const executed = vi.fn(() => true)
  document.execCommand = executed
  const view = document.createElement('div')
  view.tabIndex = 0
  document.body.append(view)
  view.focus()

  expect(await copy('The Bonnie situation')).toBe(true)
  expect(executed).toHaveBeenCalledWith('copy')
  expect(document.activeElement).toBe(view)
  expect(document.querySelector('textarea')).toBeNull()
  vi.unstubAllGlobals()
})
