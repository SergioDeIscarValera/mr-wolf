<div align="center">

# MR. WOLF

**"I'm Winston Wolfe. I solve problems."**

[![Licence: MIT](https://img.shields.io/badge/licence-MIT-f2c230?labelColor=111111)](LICENSE)
![Status: day one](https://img.shields.io/badge/status-day%20one-c8102e?labelColor=111111)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-f2c230?labelColor=111111)

</div>

---

Let's look at the situation.

You have a server with projects on it, and agents that could be working on them this minute. They are not. They sit idle until somebody finds a laptop and remembers where things stood. The mess is old, and nobody has cleaned it up.

I am a control room for remote agent work, and I live on your server. You reach me from a browser, from anywhere. I keep many agent sessions going at once, each one working on a project of yours. An agent of mine can run shell commands and the applications installed on that machine. It can drive a real browser, and it can search the web when it needs to look something up.

I run on your own hardware. The agent is a service of the machine itself, so it works with your tools and your login; the web sits beside it in a container. Your code and your conversations stay there. Claude Code is the first engine. The engine sits behind a contract, so another one can be added later without touching the rest.

Today you get one machine, one browser on that machine, and a chat with an agent working on a project of yours. Set a password and it answers on a private network too.

## What you do

1. Open the browser and say what needs doing.
2. Give the agent the project. It takes it from there.
3. Look at the result before you call it done.

If the job is not clear, I ask one question and wait for the answer.

## Start it

A Linux machine with [uv](https://docs.astral.sh/uv/), Docker and a user logged in to Claude Code. Two steps.

```bash
./wolf up    # writes infra/.env and stops. Set the projects root in it.
./wolf up    # starts it and tells you where to point the browser
```

The rest is in [infra/README.md](infra/README.md): the settings, the other commands and where it breaks.

## Status

Let's not start sucking each other's dicks quite yet. The micro MVP runs: sessions, a chat, permission prompts, a limit on what the account may spend. Out of the box it listens on localhost only. I tick a box when the thing runs, and not before.

The plan, and how far along it is, lives in [ROADMAP.md](ROADMAP.md).

## Contributing

Pretty please, with sugar on top: read [CONTRIBUTING.md](CONTRIBUTING.md) before you open a pull request. The rules are short. The tooling checks each one, so there is nothing to argue about. A change that fails the checks goes back.

## Security

An agent of mine can do whatever your user can. Out of the box I listen on localhost and ask nobody who they are; to reach me from another machine, set a password and keep me on a private network. The rest, and how to report a problem in private, is in [SECURITY.md](SECURITY.md).

## Licence

Released under the [MIT licence](LICENSE).

Come back when more of those boxes are ticked.

<div align="center">
<sub>Not affiliated with Miramax or the film. A fan tribute.</sub>
</div>
