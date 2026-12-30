# Security

## What it protects, and what it does not

Mr. Wolf runs an agent on your machine with the rights of your user. That is
its job, not a flaw: an agent session can run any command you could run.
By default the engine itself judges which actions are safe to run without
asking; `WOLF_PERMISSIONS=ask` puts every one in front of the person.

Out of the box it has **no login** and listens on `127.0.0.1` only. It can be
told to listen on another address, and refuses to unless a password is set.
The login travels over plain HTTP unless it is given a certificate: it is meant
for a private network that encrypts, such as a VPN. Do not put it on an address
the internet reaches: no port forward, no tunnel.

Several people can have a login of their own, and the web and the API keep the
projects, chats and jobs of one from another. **That separates them, it does not
shield them.** Every agent and every terminal runs as the same user of the
machine, so whoever has a login can read every file that user can, those of the
others included, and the GitHub login each one connects. They also share the Claude login, its limits and the browser of
the server. Invite only people you would give a shell to.

These are worth a report:

- A way to reach the API or the web from outside the machine as it ships.
- A way past the login: a route or a stream that answers without the cookie, a
  login that outlives being closed, or a way around the limit on wrong passwords.
- A route or a stream that gives a person a project, a chat or a job that is
  neither theirs nor shared with them, without going through an agent or a
  terminal.
- A way to use an invitation twice, or to become the administrator with one.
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
