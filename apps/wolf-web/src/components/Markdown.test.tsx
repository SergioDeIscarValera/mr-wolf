import { render, screen } from '@testing-library/react'
import ReactMarkdown from 'react-markdown'
import { expect, test, vi } from 'vitest'
import { Markdown } from '@/components/Markdown'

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
