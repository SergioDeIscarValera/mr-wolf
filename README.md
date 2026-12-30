<div align="center">

<img src="docs/readme/hero.svg" width="100%" alt="Mr. Wolf. I'm Winston Wolfe. I solve problems. A control room for your agents, on your own server.">

[![Release](https://img.shields.io/github/v/release/SergioDeIscarValera/mr-wolf?label=release&color=f2c230&labelColor=111111)](CHANGELOG.md)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-f2c230?labelColor=111111)](LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-c8102e?labelColor=111111)
![Engine: Claude Code](https://img.shields.io/badge/engine-Claude%20Code-c8102e?labelColor=111111)

**[Start it](#start-it)** · **[What you get](#what-you-get)** · **[Questions](#questions)** · **[Roadmap](ROADMAP.md)** · **[Changelog](CHANGELOG.md)**

</div>

---

Let's look at the situation.

You have a server with projects on it, and agents that could be working on them this minute. They are not. They sit idle until somebody finds a laptop and remembers where things stood. The mess is old, and nobody has cleaned it up.

I am a control room for remote agent work, and I live on your server. You reach me from a browser, from anywhere, a phone included. I keep many agent sessions going at once, each one working on a project of yours. An agent of mine runs shell commands and the applications installed on that machine, and drives a real browser when the job needs one.

I run on your own hardware. The agent is a service of the machine itself, so it works with your tools and your login; the web sits beside it. Your projects, your sessions and their history stay on that machine. Claude Code is the first engine. The engine sits behind a contract, so another one can be added later without touching the rest.

https://github.com/user-attachments/assets/51fa2224-a7a2-4009-9e1a-fffbe1a3c595

<p align="center"><sub>Music: <a href="https://commons.wikimedia.org/w/index.php?curid=153668876">"Outlaws (Vintage Surf Rock, Tarantino Style)"</a> by MokkaMusic, under <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>.</sub></p>

## What you get

- **A session for each job.** As many as you like, grouped by project, pinned and named as you see fit. A dot says which one holds something unread and which one waits for you.
- **A chat from any browser.** Replies in Markdown, the tool calls as they happen, and the agent's questions as choices to pick. On a phone too, in English or Spanish.
- **Your say on what it does.** A tool the settings do not allow stops the agent and asks you: *Allow* or *Deny*.
- **Say it.** Speak, and it is written as you speak. A model on your own server hears you: no service, nothing to pay, and no sound leaves the machine.
- **Call me.** Press the telephone beside a project and talk. I look at your projects, your sessions and your services while you speak, and set a session to work once you say yes. The voices are heard and made on your own server.
- **I call you.** Your phone or your desk hears when a session needs an answer, when one is done and when the disk is nearly full, with the page closed. Not while you are looking. One press opens the session.
- **Files both ways.** Attach images, audio, video and documents to a prompt; the agent hands back what it made, and it shows in the chat.
- **Temporary chats.** For a job of no project. The same agent and the same tools, in an empty directory; leave it and the conversation and its files are gone.
- **Jobs for later.** Tell the agent "every weekday at 08:00" or "tomorrow at nine". Each run opens a session of its own, and the list in the web pauses or deletes one.
- **A browser for each session.** The one on the server or the one on your own machine. Watch the agent's tab live from the chat, and take the wheel when it is not driving.
- **A terminal beside the chat.** The server's shell, in the project of the session. When a step is yours alone, such as `sudo`, the agent hands you the command written at the prompt, and you press Enter.
- **Sub-agents in sight.** The panel beside the chat lists the sub-agents and background commands of a session, with their model, their time and the context each has left; one opens to show all it does. The chat says how long the agent has worked, and how much context it has left before it compacts.
- **Sessions that talk.** One session lists the others and sends one a message; the answer comes back as a message of its own.
- **A page to set it all.** The limits, the models, the voice and what a session may do, changed from the web with no restart. Each person connects their own GitHub there, and their work goes out under their name.
- **A limit on what it spends.** It stops before a set share of the account's five-hour and weekly allowance is gone.
- **It keeps itself.** Sessions survive a restart, and a job that eats the memory ends alone, not the whole deployment. `./wolf update` moves to the latest release, and goes back by itself if that release does not start.

## The control room

Every session at once: which one works, which one waits for you, which one is done, and how much of the account is spent.

<div align="center">
<img src="docs/readme/control-room.svg" width="100%" alt="The control room: five sessions on five projects. One works, one waits for Allow or Deny, one drives its browser live, one is scheduled for weekdays at 08:00, one is done. A bar shows the usage of the five-hour window, which stops at 80%.">
</div>

## What you do

1. Open the browser and say what needs doing.
2. Give the agent the project. It takes it from there.
3. Look at the result before you call it done.

If the job is not clear, I ask one question and wait for the answer.

## Start it

A Linux machine with [uv](https://docs.astral.sh/uv/), systemd, Docker and a user logged in to Claude Code. Two steps.

```bash
./wolf up    # writes infra/.env and stops. Set the projects root in it.
./wolf up    # starts it and tells you where to point the browser
```

> [!TIP]
> To reach it from your phone or your laptop, put the server on a private network such as ZeroTier, Tailscale or WireGuard, run `./wolf password` and set `WOLF_WEB_HOST` in `infra/.env` to its address there. No Docker on the machine? `WOLF_WEB=built` builds the web with Node 24 and pnpm and serves it without a container.

The rest is in [infra/README.md](infra/README.md): the settings, the other commands, two deployments on one machine and where it breaks.

## Status

Let's not start sucking each other's dicks quite yet. It runs every day on a real server: sessions, jobs, files, a browser and a terminal for each session, and a phone to reach it all. What is left is in [ROADMAP.md](ROADMAP.md): a second engine, the open internet. I tick a box when the thing runs, and not before. What each release brought is in [CHANGELOG.md](CHANGELOG.md).

## Questions

<details>
<summary><b>Am I talking to a person?</b></summary>

No. Claude Code does the work, through Mr. Wolf, and answers as Winston Wolfe. Ask it sincerely and it says so in one sentence.

</details>

<details>
<summary><b>Does my code leave the machine?</b></summary>

The projects, the sessions and their history stay on your server. What the agent reads to do a job goes to the model through Claude Code, as it would from your own desk. A notice you turn on goes through the push service of your browser, encrypted: only your device reads it.

</details>

<details>
<summary><b>What does it cost?</b></summary>

Nothing on top of your Claude plan. It runs on the Claude Code login of the server's user, and the usage limits stop it before it spends more of that plan than you allow.

</details>

<details>
<summary><b>Can my team use it too?</b></summary>

Yes. Run `./wolf password`, then invite each person by e-mail from **Account**: Mr. Wolf makes a link and you hand it over. Everybody has their own login, projects, chats and jobs. A project starts private and its owner shares it, or gives it away. The agent is told who writes each message and what they are there, and Analytics says who spends what.

They all share the Claude login of the server and its limits, and any agent can still read the whole disk. This keeps people out of each other's way. It does not protect them from each other.

</details>

<details>
<summary><b>Can I put it on the open internet?</b></summary>

Not yet. A password is all that stands between it and a shell of your user. Keep it on a private network, with [HTTPS](infra/README.md#https) if you have a domain; the open internet is on the [roadmap](ROADMAP.md).

</details>

<details>
<summary><b>Can it use another model?</b></summary>

Not yet. Every agent goes through the engine contract, so a second engine plugs in there without touching the rest.

</details>

## Under the hood

<div align="center">
<img src="docs/readme/architecture.svg" width="100%" alt="Under the hood. Your browser talks over a private network, in HTTP and WebSocket, to wolf-web and wolf-api on your server. wolf-api speaks the engine contract to wolf-agent, which holds the usage guard and the permissions and drives Claude Code on your login. Claude Code calls the model over HTTPS and works on your projects, a shell and a browser. Sessions are kept on disk.">
</div>

Three units, one contract between each pair, and a fourth that only hears and speaks. The web ([apps/wolf-web](apps/wolf-web/README.md)) talks only to the API. The API ([services/wolf-api](services/wolf-api/README.md)) holds the sessions, the jobs, the terminal and the browser view, and never sees a provider. The agent ([services/wolf-agent](services/wolf-agent/README.md)) is the only one that does, behind the engine contract in [contracts](contracts/README.md): a second engine goes there and nowhere else. The voice ([services/wolf-voice](services/wolf-voice/README.md)) turns speech into text and text into speech for the API, in processes that are up only while somebody speaks or listens.

## Contributing

Pretty please, with sugar on top: read [CONTRIBUTING.md](CONTRIBUTING.md) before you open a pull request. The rules are short. The tooling checks each one, so there is nothing to argue about. A change that fails the checks goes back.

## Security

> [!WARNING]
> An agent of mine can do whatever your user can. Out of the box I listen on localhost and ask nobody who they are; to reach me from another machine, set a password and keep me on a private network. Invite only people you would give a shell to.

The rest, and how to report a problem in private, is in [SECURITY.md](SECURITY.md).

## Licence

Released under the [MIT licence](LICENSE).

Come back when more of those boxes are ticked.

<div align="center">
<sub>Not affiliated with Miramax or the film. A fan tribute.</sub>
</div>
