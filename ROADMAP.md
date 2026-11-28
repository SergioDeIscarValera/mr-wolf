# Roadmap

## v0.1: the micro MVP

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

Released as v0.1.0. It listens on localhost only and has no login.

## v0.2: on the server

Run it on a home server and reach it from somewhere else.

- [x] A login for one user, so the web can listen beyond localhost
- [x] The address the web listens on is a setting: a private network such as
      ZeroTier, never the open internet
- [x] A deployment without Docker, for a user who may not run it
- [ ] Sessions that survive a restart, with their history
- [x] `./wolf update`: move a deployment to the latest release, by hand or daily
- [ ] The persona, sharper: closer to Wolfe in manner, and better at closing a
      job without being led
- [ ] A trial of the browser extension on the server, to learn what v0.6 can
      count on before it is planned

## v0.3: the look

- [ ] The web rebuilt in the style of the film
- [ ] Usable from a phone

## v0.4: media

- [ ] Images, audio, video and files in a reply or a tool result
- [ ] The same attached to a prompt

## v0.5: scheduled jobs

- [ ] A job told to the agent: once at a date and time, or on a schedule
- [ ] What a job may do without asking, and how much of the account it may spend
- [ ] A notice when a job ends or a session waits for an answer, without the
      page open

## v0.6: the browser

- [ ] A session drives the browser of the server through the Claude extension,
      each action behind the same permission prompt
- [ ] A live view of the agent's tab from the chat
- [ ] Taking control of that tab

## After

Not ordered, not promised.

- Many sessions and projects side by side
- Web search wired into every session
- A second engine behind the same contract
- Reaching it over the open internet, with TLS
