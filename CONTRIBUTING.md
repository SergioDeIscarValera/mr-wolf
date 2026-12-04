# Contributing

Conventions are enforced by tooling, not by memory. A rule here that no hook or
pipeline checks is a gap to close.

Everything is in English: code, commits, issues, pull requests and
documentation.

## Branching: Git Flow

| Branch | From | Into | Purpose |
| --- | --- | --- | --- |
| `main` | | | Released state, tagged. Never committed to directly. |
| `develop` | `main` | | Integration. The default branch. |
| `feature/<scope>/<slug>` | `develop` | `develop` | One unit of work |
| `bugfix/<scope>/<slug>` | `develop` | `develop` | One fix, not yet released |
| `release/vX.Y.Z` | `develop` | `main` | Stabilisation of a release |
| `hotfix/vX.Y.Z` | `main` | `main` | A fix against released state |
| `backmerge/vX.Y.Z` | `main` | `develop` | Carries a release back; opened automatically |

Every arrow is a pull request. `<slug>` is kebab case; `<scope>` comes from the
closed list in `tools/lint_commits.py`:

`web` · `api` · `agent` · `libs` · `database` · `contracts` · `infra` · `tools` · `repo`

## Commits: one line, scoped, in English

```
<type>(<scope>): <subject>
```

That is the whole message: no body, no trailers, no `Co-authored-by`. Types:
`feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`,
`revert`. The subject is imperative, starts in lower case, has no trailing full
stop and is 10 to 72 characters. A breaking change puts `!` after the scope.

```
feat(agent): stream the session's tool calls to the chat
fix(web): keep the scroll position when a message arrives
```

- One domain per commit. A change to `database` and `web` is two commits, the
  database first.
- Every commit stands on its own: no broken import, no reference to a file that
  arrives later.
- Tests land with the code they test.

## Pull requests: the only way anything lands

- One logical unit per pull request. Two features are two pull requests.
- At most **400 changed lines**, lockfiles aside. More only when it cannot be
  split, such as one large atomic file: say why in the description and add the
  `large-pr` label.
- The title follows the commit convention.
- The description follows the template (what, why, evidence), stays under 1500
  characters and reads like a person wrote it for a person. No tool attribution.
- Merge commits only: squash and rebase are disabled, so the small commits stay
  in history.
- A pull request merges with the checks green, by somebody with write access
  to the repository. Nobody merges with a check red.
- The workflows of a pull request from outside the repository run once a
  maintainer approves them.
- The branch is deleted when its pull request merges or closes.
- Pull requests that build on each other form a stack: each one targets the
  branch of the one below it, says so, and merges after it. One stack, one
  feature or issue: unrelated work never shares a stack. Link it on GitHub
  with [gh stack](https://github.com/github/gh-stack):
  `gh stack link --base develop <pr> <pr> ...`, bottom first. A change to a
  lower branch reaches the ones above with `gh stack rebase`, never a merge.
  A stack lands whole, as one merge commit: `gh stack merge <stack> --merge`.

## Code

- Names carry intent. A comment says only why something non-obvious must be so;
  docstrings are the exception, not the rule.
- SOLID, one responsibility per unit, composition over inheritance. The least
  code that solves it: standardise and reuse before writing more.
- Tests only where they catch a real failure. Gate tests are deterministic,
  offline and fast.
- Python: typed, `ruff`, `mypy` strict. TypeScript: strict mode, ESLint.
- One concern, one directory (`apps/`, `services/`, `libs/`); units talk through
  `contracts/`, never through each other's internals.

## Local setup

```bash
git clone https://github.com/SergioDeIscarValera/mr-wolf.git
cd mr-wolf && git switch develop
pip install pre-commit && pre-commit install
PYTHONPATH=tools python3 -m unittest discover -s tools/tests
uv sync --frozen --all-packages
```

The hooks refuse commits on `main` and `develop`, and messages or branch names
that break the convention. Do not use `--no-verify`.

## Releases

```bash
git switch develop && git pull
git switch -c release/v0.1.0 && git push -u origin release/v0.1.0
```

Run the live lanes on the release branch, on a machine with a Claude Code
login, and the screen lane on one with a browser and the web built. They are
not part of the gate, and they are what tells a release that works from one
that passes:

```bash
uv run --frozen pytest services -m live
WOLF_BROWSER_COMMAND=chromium uv run --frozen pytest services -m screen
```

Update `CHANGELOG.md`, open the pull request into `main` and merge it. The
release workflow tags the merge, publishes the notes and opens the back-merge
into `develop`. Never open a pull request from `main` itself.
