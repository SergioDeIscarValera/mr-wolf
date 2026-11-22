# CLAUDE.md

Mr. Wolf: a self-hosted chat interface that runs many agent sessions, each
managing a project on the server. Read [README.md](README.md) and
[CONTRIBUTING.md](CONTRIBUTING.md) first; the rules below are the ones agents
break most.

## Git

- Never commit on `main` or `develop`. Branch `feature/<scope>/<slug>` from
  `develop`; everything lands through a pull request.
- Commits: small, one domain each, one line, `type(scope): subject`, no body,
  no co-author. Each commit leaves imports working.
- Pull requests: one logical unit, at most 400 changed lines, description from
  the template and short. No "Generated with" line, no co-authors.
- Related pull requests stack: each targets the branch below it, linked with
  `gh stack link --base develop <pr> ...`. Never stack unrelated features or
  issues.
- Open the pull request, then wait: merge only after Sergio's explicit OK.

## Code

- The least code that solves it. Reuse and standardise before adding.
- Comments only for a non-obvious why. Docstrings at the minimum. Tests only
  where they catch a real failure.
- SOLID, clean boundaries: `apps/`, `services/`, `libs/`, with `contracts/`
  between them.

## Stack and deployment

- React for the web, Python for the services, FastAPI where an HTTP API is
  needed. Ask before adding any other technology.
- Everything runs in Docker on the mini PC, next to Virtual Origen and Sky
  Orchestrator, and authenticates against Virtual Origen's local Supabase: the
  same users.
- The agent runs on the local Claude Code, never on a hosted LLM API.

## Voice and look

- The agent speaks as Winston Wolfe from Pulp Fiction: the character's manner,
  not a string of quotes.
- The interface takes its palette and style from the film.
