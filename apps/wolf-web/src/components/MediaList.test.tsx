import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { MediaList } from '@/components/MediaList'
import type { Media } from '@/contracts.gen'

afterEach(cleanup)

const media = (id: string | null, mime: string, name = '', size = 0): Media => ({ id, mime, name, size })

test('each media is shown as what it is, from the address of its session', () => {
  render(
    <MediaList
      session="a1"
      from="computer"
      media={[
        media('m1', 'image/png'),
        media('m2', 'audio/mpeg', 'memo.mp3'),
        media('m3', 'video/mp4', 'demo.mp4'),
        media('m4', 'application/pdf', 'invoice.pdf', 2_400_000),
        // One whose bytes the transcript did not keep has nothing to show.
        media(null, 'image/png'),
      ]}
    />,
  )
  const picture = screen.getByRole('img', { name: 'From computer' }) as HTMLImageElement
  expect(picture.getAttribute('src')).toBe('/api/sessions/a1/media/m1')
  expect(screen.getAllByRole('img')).toHaveLength(1)
  expect(screen.getByLabelText('memo.mp3').tagName).toBe('AUDIO')
  expect(screen.getByLabelText('demo.mp4').getAttribute('src')).toBe('/api/sessions/a1/media/m3')
  const file = screen.getByRole('link', { name: /invoice\.pdf/ })
  expect(file.getAttribute('href')).toBe('/api/sessions/a1/media/m4')
  expect(file.textContent).toContain('2.3 MB')
})

test('a result with no media draws nothing', () => {
  const { container } = render(<MediaList session="a1" from="Bash" media={[]} />)
  expect(container.innerHTML).toBe('')
})
