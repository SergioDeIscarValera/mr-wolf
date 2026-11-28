import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'
import { Markdown } from '@/components/Markdown'

test('a reply is drawn as Markdown and its HTML stays text', () => {
  const { container } = render(<Markdown>{'**Done.** Ran `ls`.\n\n<img src=x onerror=alert(1)>'}</Markdown>)
  expect(screen.getByText('Done.').tagName).toBe('STRONG')
  expect(screen.getByText('ls').tagName).toBe('CODE')
  expect(container.querySelector('img')).toBeNull()
})
