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
- [ ] The chat: one session from the browser, with tool calls and permission
      prompts
- [ ] One command to start it on the machine the agent works on

The micro MVP listens on localhost only and has no login.

## After

Not ordered, not promised.

- Login and users
- Many sessions and projects side by side
- Sessions that survive a restart, with their history
- Browser control and web search wired into every session
- Deployment on a home server, updated on each release
- A second engine behind the same contract
