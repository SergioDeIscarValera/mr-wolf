# Security

## What it protects, and what it does not

Mr. Wolf runs an agent on your machine with the rights of your user. That is
its job, not a flaw: an agent session can run any command you could run.

Today it has **no login**. The web and the API listen on `127.0.0.1` only.
Anyone who can reach those ports can drive the agent, so do not publish them:
no reverse proxy, no port forward, no tunnel open to others.

These are worth a report:

- A way to reach the API or the web from outside the machine as it ships.
- A way past a permission prompt: a tool that runs without being allowed.
- A way past the usage limits.
- A way for a project, a page or a file the agent reads to make the web or the
  API do something its reader did not ask for.
- A secret written to a log, a response or the repository.

## Reporting

Do not open a public issue. Use **Report a vulnerability** under the
[Security tab](../../security/advisories/new) of this repository, which reaches
the maintainers in private. Say what you did, what happened and on which
version.

You get an answer within a week. A fix ships as a new release, and the
advisory is published with it.

## Versions

Only the latest release gets fixes.
