# Contracts

The messages Mr. Wolf's units exchange, as Pydantic models. A unit imports the
models; it never reaches into another unit's code.

## Engine

`wolf_contracts.engine` is what an agent session emits (`Event`) and accepts
(`Command`), whatever engine runs underneath. It follows the shape of the
[Agent Client Protocol](https://agentclientprotocol.com): a session, prompts,
streamed updates, permission requests and cancellation.

| Direction | Message | Meaning |
| --- | --- | --- |
| Event | `session.started` | The session exists; `session_id` resumes it later |
| Event | `text` | The agent said something |
| Event | `tool.call`, `tool.result` | The agent used a tool, paired by `call_id`. A result may carry `media`: images and other files, by `id` once the transcript has put their bytes away |
| Event | `media` | Files the agent hands to the person on purpose, with a note |
| Event | `peers.request`, `peer.message` | The agent asks which other sessions there are, or sends one a message; the `peers.answer` or the `peer.reply` follows at once |
| Event | `jobs.request`, `job.order` | The agent asks which jobs there are, or schedules, changes or deletes one; the `jobs.answer` or the `job.reply` follows at once |
| Event | `permission.request` | The agent waits for a `permission.answer` |
| Event | `question.request` | The agent asks, with choices, and waits for a `question.answer` |
| Event | `turn.finished` | The turn ended: `completed`, `cancelled`, `failed` or `refused` |
| Event | `task.started`, `task.progress`, `task.finished` | Work the agent set going beside its turn, by `task_id`: a sub-agent (`agent`, with the `call_id` of the call that set it going) or a command left running. Progress says what it does and what it has spent; the end is `completed`, `failed` or `stopped`, with a summary |
| Event | `context` | How full the context of an agent is: the tokens `used` against the `limit` its CLI compacts it at, on its `model` |
| Event | `usage` | How much of each allowance window is used, from 0 to 1, and when it resets if it has started |
| Command | `prompt` | Start a turn, with the `media` attached to it if any, its `author`, the person who wrote it, and its `sender` when another session or a job says it |
| Command | `permission.answer` | Allow or deny a request, by `request_id` |
| Command | `question.answer` | Answer a question, by `request_id`: each question with the choice taken |
| Command | `peers.answer`, `peer.reply` | The other sessions there are; whether a message was delivered, waits, or could not be handed over. The answer of the other session is a later `prompt` |
| Command | `jobs.answer`, `job.reply` | The jobs there are; what became of an order about one. A job that comes due is a `prompt` with `job` set, in a new session |
| Command | `cancel` | Stop the turn in progress, with an optional reason |

`text`, `tool.call`, `tool.result` and `context` carry `parent`: the `call_id`
of the sub-agent that said or did it, and none for the agent of the session.

## API

`wolf_contracts.api` is what the API serves. Sessions take the engine's
commands and stream its events, so the two contracts share their messages.

| Model | Where | Meaning |
| --- | --- | --- |
| `Project` | `GET /projects` | A directory sessions may work in, whether it is archived, whose it is and whom it is shared with |
| `ProjectRequest` | `POST /projects` | The name of a new project: a single visible path segment |
| `ProjectChange` | `PATCH /projects/{name}` | The new name of a project, and whether it is archived |
| `Options` | `GET /options` | The models and efforts a session can run on, the defaults, the levels: a model and an effort under one name, and the browsers a session can be given |
| `SessionRequest` | `POST /sessions` | The project to open, the engine session to resume, and the model, effort and browser if chosen |
| `SessionChange` | `PATCH /sessions/{id}` | The model, the effort and the browser an open session has from its next turn, the name it goes by from now on, and whether it is archived |
| `SessionInfo` | `/sessions` | A session: whether it is `idle`, `busy` or `closed`, its title, the name a person gave it or else the start of its first prompt, when it was last active, the `job` that opened it if one did, and whether it holds something `unread` or is `waiting` for an answer |
| `Job` | `GET /jobs` | A prompt that runs by itself on a `schedule`, each time in a new session of its project: when it runs next, when it last ran and in which session |
| `JobChange` | `PATCH /jobs/{id}` | Whether the job is paused, and the model and the effort its runs get |
| `Change` | `WS /changes` | Which list changed: `projects`, `sessions`, `jobs`, `people` or `settings`. The reader asks for that list again |
| `BrowserState`, `BrowserClipboard`, `BrowserList`, `BrowserCursor`, `BrowserInput` | `WS /browser` | The browser of the machine for a viewer: its tabs and which of them load, the one shown and whether the viewer may drive it, and what the page asks in a dialog, as text beside the picture, which comes as bytes; what the viewer copied or cut, for their own clipboard; the options of a list they pressed; and the shape of the pointer where they have it. Back go the tab to show, open or close, the room there is for the picture and whether anybody looks at it, the pointer, the wheel, keys with what they edit, text, where to go, the answer to a dialog and the option picked |
| `Frame` | `WS /sessions/{id}/stream` | One event, or the prompt the session was sent, with `seq`, its place in the stream, so a reader resumes after the last one it saw |
| `MachineReading` | `WS /machine` | The machine as it is now, one reading a second while somebody watches: CPU, memory, GPU, disks, traffic and pressure, the deployment's own control group, the busiest processes and what each session's processes take together |
| `UsageStatus` | `GET /usage` | The last reading of the account and the limits it is held to |
| `DeploymentSettings` | `GET /settings` | What the administrator sets while it runs, as it stands: the limits, the defaults of a session and whether it hears and speaks, with how the model of each is |
| `SettingsChange`, `WindowLimit` | `PATCH /settings` | The settings that change; what is left out stays |
| `Access` | `GET /access` | Whether the deployment asks for a login, whether several people use it, and who the caller is |
| `Login` | `POST /login` | The address and the password. With no address, the administrator |
| `Person` | `GET /people` | Somebody who uses the deployment, invited and yet to come in, or gone |
| `PersonChange` | `PATCH /me` | The name, the address or the password a person changes of themselves |
| `GitHubAccount` | `/me/github` | The account of GitHub a person connected, or the code to type and where while it connects |
| `Address`, `Invitation` | `POST /people` | The person meant, by e-mail, and what lets them in, once |
| `Ticket`, `Joining` | `POST /invitation`, `POST /join` | An invitation brought back, and the name and password chosen with it |
| `Shared` | `POST /projects/{name}/members` | The project shared, and the invitation to hand over when the person is new |
| `Entry` | `GET /me/logins` | A browser a person is logged in on |
| `Problem` | Every error | A stable `code` and a `message` for a person |

A change that breaks a reader bumps the `VERSION` of its module and updates both
sides in the same pull request. The JSON Schema for other languages:

```bash
uv run python -m wolf_contracts.engine
uv run python -m wolf_contracts.api      # the API models with the engine messages
```
