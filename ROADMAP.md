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
- [x] Sessions that survive a restart, with their history
- [x] `./wolf update`: move a deployment to the latest release, by hand or daily
- [x] The persona, sharper: closer to Wolfe in manner, and better at closing a
      job without being led
- [x] A trial of the browser extension on the server, to learn what v0.6 can
      count on before it is planned

## v0.3: the look

- [x] The web rebuilt in the style of the film
- [x] Usable from a phone

## v0.4: media

- [x] Images, audio, video and files in a reply or a tool result
- [x] The same attached to a prompt

## v0.5: scheduled jobs

- [x] A job told to the agent: once at a date and time, or on a schedule
- [x] The jobs listed in the web, to pause or delete one
- [x] A mark on the session that holds something unread or waits for an answer

## v0.6: the browser

What the trial on a real server found, with Brave from a snap on Ubuntu:

- The extension works in Brave, and a session started with `--chrome` drives
  it. Through the Agent SDK that is `extra_args={"chrome": None}`.
- Every browser action arrives as a tool call, `mcp__claude-in-chrome__*`, so
  it already goes through the permission prompt of the chat.
- The link runs through the account, not through the machine: a session sees
  every browser signed in to that account, the owner's laptop included. Mr.
  Wolf must pin the browser of the server by its device id, or an agent could
  drive the wrong one.
- That same link is a feature: from the server, a session drove the browser on
  the laptop of the person talking to it, with nothing installed there but the
  extension. Watching the agent work is then looking at one's own browser.
- It needs a desktop session that is logged in, and a browser signed in to the
  same account and organisation as Claude Code. A locked screen is no
  obstacle, and the browser can be opened by a command when it is closed.

- The DevTools port only opens on a profile that is not the usual one, so the
  browser Mr. Wolf opens has its own, and the extension is signed in to there
  once.
- Behind a locked screen a browser draws no frame by itself. The same browser
  started on no screen draws them all, needs nobody logged in to the desktop,
  and keeps its extension, its profile and its logins.

- [x] A session holds one browser by its device, and no tool reaches another
- [x] A session picks its browser: the one of the server, or the one of the
      person talking to it, on their own machine
- [x] The server opens its browser by itself when a session needs it, and
      closes it after
- [x] A live view of the agent's tab from the chat
- [x] Taking control of that tab, when the agent is not at work on it

## Voice

- [x] What a person says, written in the chat by a model on the server
- [x] What the agent writes, said aloud by another

## Notices

- [x] A notice when a session is done or waits for an answer, without the page
      open

## People

- [x] A login for each person, by invitation, each closed on its own
- [x] Projects that are private until their owner shares them
- [x] What each person spends, in the analytics
- [x] An agent that knows who is writing to it, and what they are there

## After

Not ordered, not promised.

- What a job may do without asking, and how much of the account it may spend
- A browser added from the web, without writing its device id in a file
- Many sessions and projects side by side
- Web search wired into every session
- A second engine behind the same contract
- Reaching it over the open internet, behind more than a password
