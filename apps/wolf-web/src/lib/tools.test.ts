import { expect, test } from 'vitest'
import { toolName, toolServer } from '@/lib/tools'

test.each([
  ['Bash', 'Bash', undefined],
  ['mcp__wolf__send_file', 'send file', 'wolf'],
  ['mcp__claude-in-chrome__get_page_text', 'get page text', 'claude in chrome'],
  ['mcp__claude_ai_Linear__SearchEntities', 'SearchEntities', 'Linear'],
])('%s reads as what it does and who serves it', (tool, name, server) => {
  expect(toolName(tool)).toBe(name)
  expect(toolServer(tool)).toBe(server)
})
