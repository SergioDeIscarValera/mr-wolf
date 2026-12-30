# wolf-agent

Agent sessions behind one interface. Callers hold an `Engine` and a `Session`
(`wolf_agent.engine`) and exchange the messages of
[`wolf_contracts.engine`](../../contracts/README.md); they never see a provider.

```python
session = await ClaudeEngine().open(SessionSpec(cwd=Path("/srv/project")))
await session.send(Prompt(text="Run the tests."))
async for event in session.events():
    ...  # text, tool.call, tool.result, permission.request, turn.finished
```

## Claude engine

`ClaudeEngine` drives Claude Code through the
[Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview). It uses
the login of the machine it runs on: sign in once with `claude`, and leave
`ANTHROPIC_API_KEY` unset. A session loads the user, project and local settings
of its directory, as one started from a terminal there would.

`SessionSpec.model` names the model of a session and `SessionSpec.effort` how
hard it thinks, from `low` to `max`. Left unset, each keeps the default of the
login.

`Engine.models()` lists the models the login offers, each with the efforts it
accepts. It spends nothing, but starts a CLI, so what it says holds for an hour.

`Engine.spending(under)` says what the sessions of the SDK spent inside a
directory, from the transcripts of the CLI: each is read once, and then only
for what it added, and whose session it was. Given a file, `ClaudeEngine(spending=...)` keeps the counts
there, so a restart reads none of it again and they outlive the transcripts,
which the CLI deletes after some weeks.

`Engine.forget(cwd)` erases all the CLI wrote of the sessions of a directory:
transcripts, memory, copies of changed files and scratch output. It is for a
directory no session runs in any more.

When the CLI fails, `open`, `usage` and `models` raise `EngineError` with the
last lines it wrote to stderr, and a turn ends `failed` with them as `detail`.

With `SessionSpec.permissions` at `ask`, the default of the engine, every tool
the settings do not already allow becomes a `permission.request`, and the turn
waits for its `permission.answer`. At `auto` the CLI judges each call itself
and only what it will not decide alone reaches the person.

Each prompt goes to the CLI with a `uuid`, and its turn ends with the result
that names it. A turn the CLI begins alone, to read the report of a sub-agent
or the end of a task, ends with its own result; an empty one ends nothing.

## Calls

`Engine.call(CallSpec)` opens somebody to talk to aloud: it says what it writes
as `words`, a few letters at a time, and a `cancel` stops it at once. It loads
no setting of the machine, reads only the files of its directory and of those in
`reads`, none that holds secrets by its name, and does no more than the `Tool`s it is handed. A
tool is a name, what it takes and a function that answers in words, so what a
call can do grows where the call is made, not here. `persona.CALLER` is who
answers.

## Sub-agents and context

A sub-agent and a command the turn leaves running come out as `task.started`,
`task.progress` and `task.finished`. What a sub-agent says and does comes out
as any event of the session, with `parent` set to the call that set it going,
so a reader keeps it apart; its report to the session is a `text` of its own.

After each reply of the model, `claude_context.filled` counts how full that
context is, and a `context` event says it whenever its share moves by a whole
point. The limit is where the CLI compacts it, from `get_context_usage`, asked
once for each model: of the CLI of the session for its own model, and of one
started for the purpose for any other, as the model of a sub-agent may be.

## Browser

`SessionSpec.browser` starts the session with the browser tools of the Claude
extension. Every browser action is a tool call, so it asks for permission like
any other. The extension is linked through the account: the session sees every
browser signed in to it, on whatever machine.

So a session is given one `Browser`, a name and the id of its device, and is
held to it. `persona.browser_note` tells it which one is its own and sets the
rules: its own tab, no passwords or card numbers typed, nothing paid or sent
without a clear yes. `claude_browser.pinned` enforces it with hooks of the
CLI: no browser tool runs before that device is selected, no other device can
be, and a selection that fails leaves the session with no browser. A `Browser`
with no device is any that is connected, and nothing holds the session.

## Co-author

`SessionSpec.coauthor`, as `Name <email>`, has git sign every commit the
session makes with a `Co-Authored-By` trailer. The engine starts the CLI with
`GIT_CONFIG_*` variables that only its processes see: `core.hooksPath` points
at `wolf_agent/git_hooks`, where one script answers to the name of every hook.
It runs the repository's own hook first, found where git would look without
the variables, so pre-commit, husky and the rest behave as before; then
`prepare-commit-msg` adds the trailer with `git interpret-trailers`, once.
Whatever runs git in the session is covered: the agent, a script, a merge.
The CLI's own attribution is turned off, so it is the only co-author. A clone
with `git config wolf.coauthor false` is left alone.

## Who it acts for

`SessionSpec.acting` is a directory that says who git and the GitHub CLI act for:
`gitconfig`, included over the configuration of the repository, and `gh`, given
to the CLI as its `GH_CONFIG_DIR`. Both are read each time git or `gh` runs, so
pointing the directory at somebody else changes who the next commit is by with
the engine still up. Without it, both act for whoever the machine does.

## Files

A `prompt` may carry `media`. The Claude engine writes each one into a
directory of the session's own, outside any project, names their paths at the
end of the prompt and shows the model the images directly; the directory goes
when the session closes. The other way, the session has a `send_file` tool:
the agent names a file and it leaves as a `media` event, bytes and all.
Either way a file is 25 MB at most.

## Commands for the person

A session whose spec has `terminal` set has a `suggest_command` tool, and
`persona.TERMINAL` tells it when to use it: for a step only the person can
take, such as `sudo`, a password or a login typed in a terminal. The agent
names one command on one line and it leaves as a `command.suggested` event;
the tool refuses a second line, which would run on the key that runs the
first. The agent never sees what the command prints unless the person sends
it, so the tool tells it not to wait.

## Other sessions

A Claude session has two more tools: `list_sessions`, which emits a
`peers.request`, and `message_session`, which emits a `peer.message` and gets
back a `peer.reply` saying only whether it was delivered or waits. The answer
of the other session arrives later, as a `prompt` with a `sender`. Whoever holds the sessions answers both: the engine only
asks. The messaging Claude Code has of its own between the sessions of a
machine is turned off, because nothing here would see what it carries.

## Jobs

Four more tools let the agent schedule work that runs by itself:
`list_jobs`, which emits a `jobs.request`, and `schedule_job`, `change_job`
and `delete_job`, which emit a `job.order` and get back a `job.reply` saying
what was done or why not. The engine keeps no job and runs none: whoever
holds the sessions does, and a job that comes due reaches a new session as a
`prompt`.

## Tool servers

The CLI starts every stdio MCP server of its user with each session, and a session
that calls none pays for them all: one Python server is 60 MB and half a second
of CPU. Given a directory, `ClaudeEngine(records=...)` puts `wolf_agent/stand_in.py`
in the place of each, a process of some 5 MB that knows what the server said the last
time. It answers with that what a session opens with, so the model reads the same,
byte for byte, and starts the server at the first call, which waits for it. From
there on it carries what the two say. A list that turns out to be another is told
to the CLI and kept for the next session.

- A record is of one command in one directory with the same variables, lasts a day
  and is readable by the user alone. With none, the server starts at once, and ends
  after 30 seconds of silence if nothing was called and it said nothing of its own.
- Only the servers the user set up in `.claude.json`, for every project or for one
  (`claude mcp add`, with the scope `user` or `local`), are stood in for. Those of a
  project's `.mcp.json` wait for an approval that is not ours to give, and those of
  a plugin are the plugin's. With any policy over the servers, by an
  administrator or in the settings, all start as they are, for the CLI to judge.
- A server that declares an `experimental` capability, as a channel does, may speak
  without being asked: it starts with the session. The subscription a session opens
  with, as of the 2026-07-28 revision, is answered as its lists are.
- One that does something just by being up, such as serving a page, belongs in
  `ClaudeEngine(eager=...)`.

## Usage limits

`GuardedEngine` wraps any engine and holds it to a share of the account:

```python
guard = UsageGuard(limits={"five_hour": 0.8, "seven_day": 0.5})  # the defaults
engine = GuardedEngine(ClaudeEngine(), guard)
watch = asyncio.create_task(engine.watch(every=300))
```

- A `prompt` sent while a window is at its limit never reaches the engine: the
  turn ends `refused`, with the window and its figures as `detail`.
- Running turns are stopped the moment a reading goes over: each ends
  `cancelled` with the same `detail`.
- Readings come from three places: a measurement before every prompt, the
  `usage` events of the sessions themselves, and `watch`, which measures on a
  timer while any turn runs.
- The week is paced: its limit is earned as the days go by. One day's worth is
  there from the reset and the rest arrives evenly, so the whole limit stands
  only as the week ends. A week spent ahead of its days is refused with the
  time it opens again. `UsageGuard(head_starts=...)` says which windows are earned
  that way and how much of each is there from the reset: `{}`, none of them.
- Unknown counts as spent. With no reading newer than `max_age`, or a limited
  window missing from the reading, prompts are refused and running turns stop.
  A window missing because it has just reset is empty, for as long as `max_age`.

The limits apply to the whole account, whoever spent it: other sessions on the
same login count.

`ClaudeEngine.usage()` asks the CLI for the figures of the account. It spends
nothing and takes about a second.

## Persona

`wolf_agent.persona.WOLFE` is what a session is told about itself, set out in
[`wolfe.md`](src/wolf_agent/wolfe.md). Pass it as `SessionSpec.instructions`.
It says four things: who it is (Winston Wolfe, in the first person, and an AI
when sincerely asked), where it is (a control room on the person's server,
reached from a browser, with permission prompts, a usage limit and sessions
that survive a restart), how it works (look first, do the work, prove it,
report what is open) and how it speaks. The voice is for conversation only;
code, commits and files keep the project's conventions, and the truth outranks
the style.

[`lines.md`](src/wolf_agent/lines.md) follows it: lines of the character in the
film, each in English and in Spanish, each with the moment it belongs to. A
reply carries one at most, in the language of the conversation, fitted to the
job. The Spanish ones are renderings, not checked against the dubbed film.

`wolfe.md` holds one short imperative sentence per line, with no line
contradicting another. `tests/test_prompt.py` holds it to that: one sentence a
line, none over 80 characters, none repeated, and the facts of its place named.

When several people write to one session, each prompt opens with a line in
brackets that says who writes, and the first time what they are there. The engine sends it as it
gets it; `wolfe.md` says how to read it, and that only the first line of a message
counts, so nobody passes for another by writing one.

The eval in `tests/test_persona.py` runs real turns in five situations. Each
reply must say what its situation demands, for instance name itself Wolfe and
not the model, admit to being an AI when asked, or point at Allow and Deny; a
second session then grades its voice from 1 to 5. It passes at a mean of 3.5
with no reply under 3. Scores move by a point between runs.

## Where it breaks

- A session also loads the user's own Claude Code instructions, as a terminal
  session would. Where those ask for a manner of their own, the two mix.
- A `permission.answer` for an unknown `request_id` raises `KeyError`.
- A second `prompt` before `turn.finished` is not queued: do not send one.
- If the SDK process dies mid-turn, the turn ends `failed` with the error as
  `detail`; the session is not restarted.
- The SDK has no public call for the usage: `ClaudeEngine.usage()` sends the
  `get_usage` request of the CLI through a private method. If an update removes
  either, every prompt is refused as unknown and
  `test_live_usage_names_the_windows_the_limits_are_set_on` fails.
- Between two readings a turn can overshoot: `watch(every=...)` bounds for how
  long.
- Nothing answers a `permission.request` on its own: an unanswered one holds
  the turn until `cancel` or `close`.

## Tests

```bash
uv run --frozen pytest services/wolf-agent/tests           # the gate, no model
uv run --frozen pytest services/wolf-agent/tests -m live   # real turns and the persona eval
```
