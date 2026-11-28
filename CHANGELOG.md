# Changelog

Written by hand at each release from the merged pull requests.

## Unreleased

## v0.1.0 (2026-11-28)

The micro MVP: from a browser on the machine, talk to an agent session working
on one of its projects. It listens on localhost only and has no login.

- **Agent engine.** Claude Code sessions driven from code, on the login of the
  machine, behind a contract another engine can implement. Every tool the
  settings do not allow asks for permission first. A session speaks as
  Winston Wolfe.
- **Usage limits.** A share of the five-hour and weekly windows of the account
  that sessions may spend. It is measured before each prompt and on a timer,
  at no cost; a prompt over the limit is refused and running turns are stopped.
  Unknown usage counts as spent.
- **API.** Projects, sessions, commands and usage over HTTP, and the events of
  a session over a WebSocket that resumes where a reader left off. Every
  failure is a `Problem`, and a failure of the engine says why.
- **Web.** The sessions, a chat with each, Markdown replies, tool calls and
  permission prompts, and meters of the account beside their limits. A session
  opens on the model and effort picked, from the ones the login offers.
- **One command.** `./wolf up` starts the API as a service of the user and the
  web in a container; `down`, `status` and `logs` do the rest.
- **Conventions.** Git Flow, commit and pull request checks, one gate in CI,
  and stacked pull requests merged whole.
