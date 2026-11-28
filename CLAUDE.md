# CLAUDE.md

The conventions are in [CONTRIBUTING.md](CONTRIBUTING.md) and the hooks and
pipelines enforce them. These are the rules no tool checks:

- Open the pull request and stop. Merge only when the maintainer says so; a
  stack merges whole, never one pull request at a time.
- Change a stacked branch with `gh stack rebase` and `gh stack push`, never by
  merging one branch of the stack into another.
- Write the least code that solves it. No abstraction without a second caller,
  no comment that restates the code, no test that cannot fail for a real reason.
- A pull request that changes how the web looks carries a screenshot of
  before and one of after.
- React, Python and FastAPI are the stack. Ask before adding anything else.
- Nothing calls a model provider directly: every agent goes through the engine
  contract.
- English everywhere: code, commits, issues, pull requests, documentation.
- This is a product for anyone to host. Never name a maintainer, their
  machines or their other projects.
