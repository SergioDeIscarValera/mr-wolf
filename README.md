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

I run on your own hardware with Docker Compose. Your code and your conversations stay there. Claude Code is the first engine. The engine sits behind a contract, so another one can be added later without touching the rest.

Nothing in this repository runs yet. It holds the rules and the checks. The rest is planned.

## What you do

1. Open the browser and say what needs doing.
2. Give the agent the project. It takes it from there.
3. Look at the result before you call it done.

If the job is not clear, I ask one question and wait for the answer.

## Status

Let's not start sucking each other's dicks quite yet. Only the first box is ticked. I tick a box when the thing runs, and not before.

- [x] Conventions, checks and pipelines
- [ ] The agent engine: one session, driven from code
- [ ] The chat: talk to a session from the browser
- [ ] Many sessions and projects, side by side
- [ ] Browser control and web search, wired in
- [ ] A single `docker compose up`

## Contributing

Pretty please, with sugar on top: read [CONTRIBUTING.md](CONTRIBUTING.md) before you open a pull request. The rules are short. The tooling checks each one, so there is nothing to argue about. A change that fails the checks goes back.

## Licence

Released under the [MIT licence](LICENSE).

Come back when more of those boxes are ticked.

<div align="center">
<sub>Not affiliated with Miramax or the film. A fan tribute.</sub>
</div>
