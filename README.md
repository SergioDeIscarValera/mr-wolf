# Mr. Wolf

> "I'm Winston Wolfe. I solve problems."

A self-hosted control room for remote agentic work. One chat interface, many
agent sessions, each running a project on your own server: shell, applications,
interactive web browsing and web search. Fast, coordinated, calm.

**Status:** day one. The repository holds its conventions and pipelines; the
first service comes next.

## Principles

- **Self-hosted.** Runs on a mini PC with Docker Compose. Your code and your
  sessions stay on your hardware.
- **Small units.** A React web app and Python services, each in its own
  directory, talking through versioned contracts.
- **In character.** The agent answers as Winston Wolfe: brief, precise, polite,
  in charge.

## Contributing

Git Flow, one-line commits and small pull requests, all checked by tooling:
[CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

[MIT](LICENSE)
