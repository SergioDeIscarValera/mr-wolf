# Roadmap

## Micro MVP

The smallest thing worth using: talk from a browser to one agent session
working on a project on the same machine.

- [x] Conventions, checks and pipelines
- [x] The agent engine: a Claude Code session driven from code, on the
      machine's own login, speaking as Winston Wolfe
- [x] Usage limits: stop before a set share of the plan's five-hour and weekly
      allowance is spent
- [x] The API: sessions over HTTP and WebSocket, in the contract's messages
- [x] The chat: one session from the browser, with tool calls and permission
      prompts
- [x] One command to start it on the machine the agent works on

The micro MVP listens on localhost only and has no login.

## After

Not ordered, not promised.

- Login and users
- Many sessions and projects side by side
- Sessions that survive a restart, with their history
- A browser for the agent: a session drives the Chrome of the machine through
  the Claude extension, each action behind the same permission prompt. To
  settle first: whether an organisation account lets a host add this, or any
  MCP server, for that machine alone
- Media in the chat, both ways: images, audio, video and files in a tool
  result or a reply, and attached to a prompt
- A live view of the agent's browser tab from the chat, then taking control of
  it. Not before login: a browser with open sessions steered from outside is
  the most sensitive thing here
- Web search wired into every session
- Deployment on a home server, updated on each release
- A second engine behind the same contract
