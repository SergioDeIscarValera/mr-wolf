import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import ReactMarkdown from 'react-markdown'
import { afterEach, expect, test, vi } from 'vitest'
import { Markdown } from '@/components/Markdown'
import * as clipboard from '@/lib/clipboard'

afterEach(cleanup)

vi.mock('react-markdown', async (real) => {
  const { default: parse } = await real<typeof import('react-markdown')>()
  return { default: vi.fn(parse) }
})

test('a reply is drawn as Markdown and its HTML stays text', () => {
  const { container } = render(<Markdown of={{ text: '**Done.** Ran `ls`.\n\n<img src=x onerror=alert(1)>' }} />)
  expect(screen.getByText('Done.').tagName).toBe('STRONG')
  expect(screen.getByText('ls').tagName).toBe('CODE')
  expect(container.querySelector('img')).toBeNull()
})

test('a text is parsed once while what holds it lives, however often it is drawn', () => {
  const said = { text: 'Clean the **car**.' }
  render(<Markdown of={said} />).unmount()
  render(<Markdown of={said} />).unmount()
  expect(ReactMarkdown).toHaveBeenCalledTimes(1)
  render(<Markdown of={{ text: 'Clean the **car**.' }} />)
  expect(ReactMarkdown).toHaveBeenCalledTimes(2)
  expect(screen.getByText('car').tagName).toBe('STRONG')
})

test('a block of code is copied as it was written, and a word of code in a line is not a block', async () => {
  const copy = vi.spyOn(clipboard, 'copy').mockResolvedValue(true)
  const said = { text: 'Run `ls`:\n\n```sh\ncd trunk\n  ls -la\n```' }
  render(<Markdown of={said} />).unmount()
  // Drawn again from what was kept of it, it still answers.
  render(<Markdown of={said} />)
  fireEvent.click(screen.getByRole('button', { name: 'Copy' }))
  expect(copy).toHaveBeenCalledWith('cd trunk\n  ls -la')
  expect(await screen.findByRole('button', { name: 'Copied' })).toBeTruthy()
})
