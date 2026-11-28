# infra

What a deployment runs, on one Linux machine:

| Part | Runs as | Why |
| --- | --- | --- |
| [wolf-api](../services/wolf-api/README.md), with the agent | A systemd service of your user | The agent works with your login to Claude Code, your tools and your projects |
| [wolf-web](../apps/wolf-web/README.md) | A container, on the network of the host | It is only files and a proxy, so it is rebuilt and replaced whole |

A machine whose user may not run Docker sets `WOLF_WEB=built`: the web is built
there with pnpm and the API serves it, on one port, with no container at all.

Both listen on `127.0.0.1` only. Nothing has a login yet: do not put either
behind a public address.

## Start it

It needs [uv](https://docs.astral.sh/uv/), systemd, a user logged in to Claude
Code (`claude`, then `/login`), and one of two: Docker with Compose, which that
user can run, or Node 24 with pnpm for `WOLF_WEB=built`.

```bash
./wolf up        # the first run writes infra/.env and stops: set the projects root in it
./wolf up        # builds, starts both, and waits until the web answers
```

| Command | Does |
| --- | --- |
| `./wolf up` | Starts it, or restarts it on the settings of `infra/.env`. Run it after a `git pull` too |
| `./wolf down` | Stops it and keeps it stopped across a reboot |
| `./wolf status` | Says which part is up, and whether it survives a logout |
| `./wolf logs [api\|web]` | Follows the logs of one part |

A service of a user stops when that user logs out. To keep it up, and to start
it with the machine, run `loginctl enable-linger` once.

## Settings

`infra/.env`, copied from [`.env.example`](.env.example) and never committed.
The ports and the settings of the API are described there and in the
[API README](../services/wolf-api/README.md#settings). Every other variable in
the file reaches the API and the agent as it is, for example
`CLAUDE_CODE_TMPDIR`.

## Where it breaks

- The agent can do whatever your user can do on the machine, not only inside
  the projects root. The permission prompts of the chat are the only brake.
- A restart of the API forgets the open sessions: they live in memory.
- The service gets the `PATH` of the shell that ran `./wolf up`. A tool
  installed later in a new directory needs another `./wolf up`.
- It runs the checkout it was started from. Moving the directory needs another
  `./wolf up`.
- Linux only: it needs systemd, and the container needs the host network of
  Docker.
- Changing `WOLF_WEB` from `container` to `built` leaves the container running:
  run `./wolf down` before the change.
