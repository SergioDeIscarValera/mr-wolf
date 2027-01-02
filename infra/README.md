# infra

What a deployment runs, on one Linux machine:

| Part | Runs as | Why |
| --- | --- | --- |
| [wolf-api](../services/wolf-api/README.md), with the agent | A systemd service of your user | The agent works with your login to Claude Code, your tools and your projects |
| [wolf-web](../apps/wolf-web/README.md) | A container, on the network of the host | It is only files and a proxy, so it is rebuilt and replaced whole |

A machine whose user may not run Docker sets `WOLF_WEB=built`: the web is built
there with pnpm and the API serves it, on one port, with no container at all.

Out of the box both listen on `127.0.0.1` only and nobody is asked who they
are. To reach it from another machine, see below.

## Start it

It needs [uv](https://docs.astral.sh/uv/), systemd, a user logged in to Claude
Code (`claude`, then `/login`), and one of two: Docker with Compose, which that
user can run, or Node 24 with pnpm for `WOLF_WEB=built`.

uv downloads the Python it runs on when the one of the machine is too old.

```bash
./wolf up        # the first run writes infra/.env and stops: set the projects root in it
./wolf up        # builds, starts both, and waits until the web answers
```

| Command | Does |
| --- | --- |
| `./wolf up` | Starts it, or restarts it on the settings of `infra/.env`. Run it after a `git pull` too |
| `./wolf down` | Stops it and keeps it stopped across a reboot |
| `./wolf status` | Says which part is up, whether it survives a logout, the memory it holds against its limit, and the `WOLF_NAME` of a deployment that has one |
| `./wolf update` | Moves the checkout to the latest release and restarts on it. `--force` even while a session works, `--wait` once none does, `--later` the same without staying |
| `./wolf password` | Sets the password of the administrator, which logs them out everywhere. It is also the way back in when it is forgotten |
| `./wolf logs [api\|web]` | Follows the logs of one part |

A service of a user stops when that user logs out. To keep it up, and to start
it with the machine, run `loginctl enable-linger` once.

## From another machine

Put the server on a private network that encrypts, such as ZeroTier, Tailscale
or WireGuard, and then:

```bash
./wolf password      # asks twice; keeps only a hash, in infra/.env
# set WOLF_WEB_HOST in infra/.env to the address of the server on that network
./wolf up
```

`./wolf up` refuses an address beyond this machine while no password is set.
Never use an address the internet reaches: a password is all that stands
between it and a shell of your user.

## More people

Whoever ran `./wolf password` is the administrator. From **Account**, in the
web, they say their own name and address, and under **People** they invite others
by e-mail.
Nothing is sent: the web gives a link, good once and for seven days, to hand over
by any means. From then on the login asks for the address too; left empty, it is
the administrator's.

- A project belongs to whoever made it and starts private. Its owner shares it
  from its menu. Who it is shared with works in it; only the owner renames it,
  archives it, deletes it or shares it. What was there before belongs to the
  administrator, who makes somebody else the owner from the same window: what was
  spent in it before there were people then counts as theirs.
- A forgotten password: the administrator makes the person a new link. The
  administrator's own is set again with `./wolf password`.
- Somebody taken out is out at once. Their projects, with the chats and jobs in
  them, go to the administrator.
- Each person sees the browsers they are logged in on, and closes any of them.

It all lives in `people.db`, in `data/`. Everybody shares the Claude login, its
limits and the browser of the server, and an agent of one can read the files of
another: see [SECURITY.md](../SECURITY.md).

## HTTPS

A private network already encrypts. HTTPS is for the browser: no warning, and
what it only gives a secure page, such as the clipboard. It takes a domain, not
an open port: the name points to the private address, and the certificate is
earned by a record in the DNS of the domain, so nothing reaches the server.

1. Add an `A` record for a name of your domain, `wolf.example.org`, with the
   address in `WOLF_WEB_HOST`. In Cloudflare set it to DNS only, not proxied.
2. Get a certificate for that name with a DNS challenge. With certbot and
   Cloudflare, as your own user, and a token that may only edit the DNS of that
   zone in `~/.config/letsencrypt/cloudflare.ini`, as
   `dns_cloudflare_api_token = <token>`, with mode 600:

   ```bash
   uv tool install certbot --with certbot-dns-cloudflare
   cd ~/.config/letsencrypt
   certbot certonly --config-dir . --work-dir work --logs-dir logs \
     --dns-cloudflare --dns-cloudflare-credentials cloudflare.ini -d wolf.example.org
   ```

3. Set `WOLF_WEB_NAME` to the name, `WOLF_TLS_CERT` to its `fullchain.pem` and
   `WOLF_TLS_KEY` to its `privkey.pem`, and run `./wolf up`.

Run `certbot renew` with the same three directories every day from a timer: it
does nothing until the certificate is close to its end. With `WOLF_WEB=built`
the new one is served from the next connection on. The container reads it when
it starts: give certbot `--deploy-hook "docker restart <container>"`.
`./wolf status` says until when the certificate holds.

The port no longer answers plain HTTP, and the login is asked for once more: it
belongs to the name now, not to the address.

## Updates

`./wolf update` asks the repository for its releases, checks out the highest
one and runs `./wolf up` from it. It never goes backwards: a checkout that
already holds that release, a branch ahead of it for instance, is left alone.
It also leaves alone a checkout with changes of its own, and a deployment where
a session is working: in the middle of a turn, or with a sub-agent or a command
it left running, which would end with it.

`./wolf update --wait` stays until no session is working, six hours at most,
and then moves; the timer runs it that way. When the six hours run out nothing
moves: `./wolf status` names the sessions that would be cut, and
`./wolf update --force` cuts them. `./wolf update --later` hands the
same to the service of the user and returns. That is the one to run from a
session of the deployment itself: the session is working while it asks, and a
restart ends every command the deployment started.

A release that does not answer within a minute of starting is not kept: the
checkout goes back to where it was and that is started again. `./wolf status`
says what the last update did, and a release that did not start is not tried
again until `./wolf update --force`.

With `WOLF_AUTO_UPDATE=daily` a timer of the user runs it once a day. The
server asks; nothing reaches into it. What it installs is whatever was
released, unread: leave it empty on a machine where that is not acceptable.

## Two on one machine

A second checkout runs beside the first when its `infra/.env` gives it a
`WOLF_NAME` and ports of its own: its units are `<name>-api.service` and
`<name>-update`, its sessions are kept in its own `data/`, and a browser stays
logged in to both. `./wolf up`
refuses to start a checkout under the name another one already runs.

That is how a change is tried before it is released: the branch runs under
another name and port, on the machine the released one keeps serving. Leave
`WOLF_BROWSER_PROFILE` empty in the second: one profile takes one browser.

## The browser

A session can drive a web browser through the Claude extension. Which one is
set by name: `WOLF_BROWSERS=server=<device id>,laptop=<device id>`. Each
session holds one of them, picked in its chat, and cannot touch another.

For the server to have a browser of its own, opened when a session needs it
and closed after:

1. Set `WOLF_BROWSER_COMMAND` to what starts it, `brave` or `chromium`. Name
   it in `WOLF_BROWSERS` with any id for now, `server=pending`, set
   `WOLF_BROWSER` to that name and run `./wolf up`. It opens on no screen of
   the machine: it is seen from the panel of a session, and nowhere else.
2. In a session that holds that browser, open its panel, from the top right
   of the chat, and there the browser: take control.
   It is a browser on a profile of its own, empty, with no tab: write an
   address to open one.
3. In it, install the Claude extension and sign in to the same account as
   Claude Code. This is done once. Do not load it with `--load-extension` from
   the profile of another browser: its folder goes with its next update.
4. Ask the session to list the connected browsers. The new one is there with
   its device id: put it in `WOLF_BROWSERS` and run `./wolf up` again.

Or skip steps 2 to 4 with a browser that already has the extension: set
`WOLF_BROWSER_PROFILE` to the directory of its profile, give `WOLF_BROWSERS`
its device id, and close every window of it. Mr. Wolf then opens that same
browser, with everything it is signed in to. While a window of it is open the
panel says so and opens nothing: a browser started over it would only add a
window to the one already open.

A browser the API leaves open, as when it restarts in the middle of a turn, is
taken over by the next run, with its tabs.

When it does not start within 30 seconds the panel says so, and `./wolf logs`
has the last the browser said, which is why.

The extension loses its sign-in now and then, and its agent cannot use the web
until it signs in again. The chat of a session that holds that browser says so
above the message, with a button: it opens the browser, as for a person and on
the page where the extension signs in, once no agent is at work on it.

From then on a session that holds that browser has it opened for its turns,
jobs included. The panel of that session shows what the agent sees, and
whoever is logged in can take it over when the agent is not at work on it. A
browser named in `WOLF_BROWSERS` that the server does not open is driven the
same, but is not shown.

## Voice

Turn on listening, speaking or both in the web, under **Settings**: the server
fetches the speech model of each once, 640 and 140 MB in `~/.cache/mr-wolf`, and the
chat gets a microphone and a voice. `WOLF_VOICE=on` starts a deployment with both. What a
person says is
written down as they say it, by the machine itself: no service, nothing to pay,
and the sound is not kept. A browser gives its microphone only to a page over
[HTTPS](#https) or on localhost, so the button shows nowhere else.

Under the last message of the agent a button says it aloud, code aside, with a voice
made on the machine too. It works over plain HTTP as well.

With both on, and over HTTPS too, there are calls: a telephone beside each project, and
one at the top for no project in particular. **Settings** turns them off and leaves the
voice. The sound stays on the machine; the words go to Claude, as any message does, and
count against the same limits.

While a model is on its way, or when the machine could not reach it, the rest works
as always and **Settings** says so.

## Notices

Nothing to set. Each device turns them on in the web, over [HTTPS](#https), and
the server needs to reach the push service of its browser: Google, Mozilla,
Apple or Microsoft. They are free, ask for no account and cannot read a notice.

## Settings

What can change while it runs is in the web, under **Settings**, for the administrator
alone: how much of the usage the sessions may spend and how it is earned, which model
stands behind Low, Medium and High and which of them they start on, what they may do
without asking, the voice, the calls, and how long an idle one keeps its memory. It
applies at once, with no restart, and stands over the file below until it is undone there.

The rest is in `infra/.env`, copied from [`.env.example`](.env.example) and never committed.
The ports and the settings of the API are described there and in the
[API README](../services/wolf-api/README.md#settings). Every other variable in
the file reaches the API and the agent as it is, for example
`CLAUDE_CODE_TMPDIR`, or `WOLF_DATA_DIR` to keep the sessions somewhere other
than `data/` in the checkout.

## Where it breaks

- The agent can do whatever your user can do on the machine, not only inside
  the projects root. With `WOLF_PERMISSIONS=auto`, the default, what stops an
  action is the judgement of the engine, not a person: set `ask` to decide
  each one yourself.
- A restart of the API keeps the sessions and their transcripts, under `data/`
  in the checkout, but ends a turn that was running. An update is a restart,
  so it waits for turns to end, and for what they left running. When a restart
  cuts something left running all the same, its session gets a turn by itself
  that says what was lost.
- The deployment and everything its sessions run share one limit of memory,
  `WOLF_MEMORY`, half of the machine unless set. Past it the largest process
  is ended, a video being encoded for instance: its tool fails, and the API
  and the other sessions go on. `./wolf status` says how close it has been.
- What a program takes on a graphics card that shares the memory of the machine
  escapes that limit. A model or a render on it can leave the whole machine
  without memory, and then programs outside the deployment are ended too. Of
  the deployment, what the sessions run goes before the API.
- The service gets the `PATH` of the shell that ran `./wolf up`. A tool
  installed later in a new directory needs another `./wolf up`.
- It runs the checkout it was started from. Moving the directory needs another
  `./wolf up`.
- Whoever can log in to the web can drive the browser of the server, with
  whatever it is signed in to. Do not sign it in to anything a person with a
  login should not reach.
- The browser of the server has no graphics card: a page in 3D is drawn by the
  processor, slower, and with the lower guarantees Chromium gives that way of
  drawing (`--enable-unsafe-swiftshader`).
- A browser already open on the profile Mr. Wolf is given keeps it: the one
  Mr. Wolf starts hands over to it and cannot be shown. Close it.
- The name and the private address it points to are public: one in the logs of
  certificates, both in the DNS.
- A router that drops private addresses from DNS answers (rebinding protection)
  hides the name from who is behind it. Allow the domain in it, or use another
  resolver.
- Linux only: it needs systemd, and the container needs the host network of
  Docker.
- Changing `WOLF_WEB` from `container` to `built` leaves the container running:
  run `./wolf down` before the change.
