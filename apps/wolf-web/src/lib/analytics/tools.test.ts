import { expect, test } from 'vitest'
import { branches, familyOf, sectors, toolName } from '@/lib/analytics/tools'

test('a tool goes under the kind of work it does', () => {
  expect(familyOf('Bash')).toBe('shell')
  expect(familyOf('Edit')).toBe('files')
  expect(familyOf('mcp__claude-in-chrome__navigate')).toBe('browser')
  expect(familyOf('mcp__wolf__send_file')).toBe('wolf')
  expect(familyOf('mcp__blender__look')).toBe('mcp')
  expect(toolName('mcp__claude-in-chrome__navigate')).toBe('navigate')
})

test('a family folds its tail past the tools it shows, and keeps every call', () => {
  const uses = ['Read', 'Write', 'Edit', 'Glob'].map((tool, index) => ({ hour: 0, project: 'car', tool, calls: 4 - index, errors: 0 }))
  const [files] = branches(uses, 2)
  expect(files.tools.map(({ tool }) => tool)).toEqual(['Read', 'Write', ''])
  expect(files.calls).toBe(10)
})

test('sectors follow one another round the circle, each its share of it', () => {
  const [first, second] = sectors([1, 3], (value) => value, 4)
  expect(first.end).toBeCloseTo(Math.PI / 2)
  expect(second.start).toBeCloseTo(first.end)
  expect(second.end).toBeCloseTo(Math.PI * 2)
})
