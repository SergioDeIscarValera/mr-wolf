const SERVED = /^mcp__(.+?)__(.+)$/

/** A tool by what it does: `mcp__wolf__send_file` reads “send file”; one of the CLI keeps its name. */
export const toolName = (tool: string) => tool.match(SERVED)?.[2].replaceAll('_', ' ') ?? tool

/** Who serves a tool that is not of the CLI: `mcp__claude_ai_Linear__SearchEntities` is of Linear. */
export const toolServer = (tool: string) =>
  tool.match(SERVED)?.[1].replace(/^claude_ai_/, '').replace(/[_-]/g, ' ')
