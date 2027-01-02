# wolf-api

Agent sessions over HTTP and WebSocket, in the models of
[`wolf_contracts.api`](../../contracts/README.md). It holds a `GuardedEngine`
from [wolf-agent](../wolf-agent/README.md) and never sees a provider.

```bash
WOLF_PROJECTS_ROOT=~/projects \
  uv run --frozen wolf-api --host 127.0.0.1 --port 8000
```

Without a password it has no login: bind it to `127.0.0.1` and nothing else.

## Routes

| Route | Does |
| --- | --- |
| `GET /projects` | Lists the directories right under the root, each saying whether it is archived |
| `POST /projects` | Makes an empty project |
| `PATCH /projects/{name}` | Renames one that no session is open in: its jobs and its archived mark follow it. Archives it, which lets go of the engines of its idle sessions and ends what they left running, or brings it back. A prompt a person sends to one of its sessions brings it back too |
| `DELETE /projects/{name}` | Moves it to `.trash` under the root, with the time in its name: no file is erased. Its sessions are closed and its jobs deleted |
| `GET /options` | Lists the models and efforts a session can run on, the defaults, and the levels: Low, Medium and High, each a model and an effort the login offers |
| `POST /sessions` | Opens a session in a project, speaking as Wolfe, on the model and effort asked for. With `project` null, opens a [temporary chat](#temporary-chats) |
| `GET /sessions`, `GET /sessions/{id}` | Lists the sessions, the last one touched first, each with a title: the name a person gave it, or else the start of its first prompt; reads one |
| `PATCH /sessions/{id}` | Sets the model, the effort or the browser of a session that is not in a turn, from its next prompt. Sets its `title` at any time: the name it is listed by, and the one the other sessions know it by. Archives it, which lets go of its engine and ends what it left running, or brings it back: so does the next prompt a person sends it |
| `DELETE /sessions/{id}` | Closes a session and forgets it. Every process its engine started carries `WOLF_SESSION=<id>`, and whatever of them is still running is ended with it |
| `POST /sessions/{id}/media?name=` | Takes one file, as the body, typed by `content-type`, and returns it as a `Media` with an `id` to attach to a prompt |
| `GET /sessions/{id}/media/{media}` | Serves a media of the session by the `id` in its frame: attached by the person, brought back by a tool or handed over by the agent |
| `POST /sessions/{id}/commands` | Takes a `prompt`, a `permission.answer`, a `question.answer` or a `cancel` |
| `POST /sessions/{id}/wake` | Says a person is writing to the session: an idle one starts its engine, so the prompt finds it up. Left untouched, it is let go again |
| `WS /sessions/{id}/stream?after=N` | Sends every event past frame `N`, then the new ones. With `batch=true`, those ready together come as one list; with `brief=true`, the long texts of a tool call or its result are cut and the frame says `cut` |
| `GET /sessions/{id}/frames/{seq}` | One frame of the transcript, whole: what a brief stream cut of it |
| `GET /jobs` | Lists the scheduled jobs, by name |
| `PATCH /jobs/{id}` | Pauses a job or resumes it, or sets the model and the effort of its next runs |
| `DELETE /jobs/{id}` | Deletes a job. The sessions it opened stay |
| `WS /sessions/{id}/terminal` | The terminal of a session: what its shell says as bytes, and back what is typed as bytes, its size and a command to leave at its prompt as text |
| `POST /speech` | Says a piece of a message aloud, as a WAV file: see [Voice](#voice) |
| `WS /call` | A conversation aloud with a project, or with Mr. Wolf: see [Calls](#calls) |
| `GET /call/greetings`, `GET /call/greetings/{id}` | What a call is picked up with, recorded. See [Calls](#calls) |
| `WS /dictation` | Turns what a person says into text while they say it: see [Voice](#voice) |
| `GET /push/key` | The key a browser signs up for [notices](#notices) with |
| `PUT /push/devices/{name}`, `DELETE /push/devices/{name}` | Sets where a device is reached and what it is told, or forgets it. The name is the device's own |
| `GET /browser/status` | Whether the Claude extension of the browser of this machine is signed in, as last seen, and whether the browser is open for a person to sign in |
| `WS /browser` | Shows the browser of this machine to a viewer and takes what they do on it: the tabs and who may drive it as text, the picture as bytes, and back the pointer, the wheel, keys, where to go, and the answer to a dialog or a list |
| `WS /changes` | Says which list changed, `projects`, `sessions`, `jobs` or `people`, each time one does, and `browser` when the browser of this machine signs in or out or opens for a person to sign in |
| `GET /settings` | What the administrator can set while it runs, as it stands. For them alone, like the next two |
| `PATCH /settings` | Sets some of it, at once and for good: see [Settings](#settings) |
| `DELETE /settings` | Undoes all that was set, back to the environment |
| `GET /usage` | Measures the account and returns it beside the limits |
| `GET /analytics` | What the agents of this deployment did and spent, as tables by hour: see [Analytics](#analytics) |
| `DELETE /machine/sessions/{id}/processes` | Ends what a session runs while it is not working: its engine, which starts again at its next prompt, and whatever it left running. Of a closed session, what it left behind. `409 session_busy` during a turn |
| `WS /said` | Sends a list of `LastSaid`: the start of the last thing said in every session the caller sees, then in each that says another. Unlike a stream, it marks nothing as read |
| `WS /machine` | Sends a `MachineReading` every `every` seconds, 1 unless said, while it is open: see [The machine](#the-machine) |
| `GET /health` | Says the service is up |
| `GET /access` | Says whether a login is asked for, whether several people use the deployment, and who the caller is |
| `POST /login`, `POST /logout` | Takes an address and a password and sets the session cookie; closes that login. With no address, it is the administrator |
| `POST /invitation`, `POST /join` | Whose an invitation is; takes it, with the name and the password chosen, and logs in |
| `GET /people`, `POST /people` | Lists everybody; invites an address, which only the administrator does |
| `DELETE /people/{id}`, `POST /people/{id}/invitation` | Takes somebody out; makes them a new invitation, for a forgotten password. The administrator's alone |
| `PATCH /me` | Changes the name, the address or the password of the caller |
| `GET /me/logins`, `DELETE /me/logins/{id}` | Lists the browsers the caller is logged in on; closes one, with its streams and its notices |
| `GET`, `POST`, `DELETE /me/github` | How the GitHub account of the caller stands; starts connecting one, with the code to type on GitHub; disconnects it, or gives up on one under way |
| `PUT /projects/{name}/owner/{id}` | Makes a member the owner, of the sessions and jobs its last one had in it too. That one stays as a member |
| `POST /projects/{name}/members`, `DELETE /projects/{name}/members/{id}` | Shares a project by address; takes somebody out of it, or oneself |

Commands go in by HTTP and events come out by the stream. A command fails with
a status and a `Problem`: `engine_failed` (502) carries what the engine said,
`internal_error` (500) points at the log; the stream only ever carries `Frame`s.

Every event of a session gets a `seq`, starting at 1, and so does every prompt
it is sent and every answer to a question: the stream is the whole transcript. A reader that drops
reconnects with `after` set to the last `seq` it saw and misses nothing.
Each frame also carries `at`, when the API took it in, in seconds since 1970:
how long the agent has worked is counted from it.

## Analytics

`GET /analytics` gathers, at most once every 30 seconds whoever asks:

- **Sessions, turns, tools, files and pull requests**, folded from the journals into
  `analytics.json` in the data directory. Each journal is read once and then only for what
  it added, and a closed session keeps its history there after its journal is gone.
- **Tokens**, by hour, project and model, from the engine: for Claude Code, the transcripts
  of the sessions the SDK started inside the projects root. A person's own use of the same
  account, from the CLI or elsewhere, is not counted.
- **Commits** of the last year of every project that is a git repository, Mr. Wolf's told
  apart by its `Co-authored-by` trailer. A history is listed again only once a ref moves,
  and each commit is weighed once.

What was counted of the transcripts and the commits is kept in `spending.json` and
`commits.json` in the data directory, so a restart reads none of it again. All three files
are made again from what there is when one is deleted or cannot be read.

## The machine

`WS /machine` reads the machine only while somebody watches it, from `/proc`, `/sys` and the
control group of the deployment, and sends the newest reading to each watcher: one slow to
take it skips the ones it missed.

- **Whose a process is.** A process is a session's when it carries `WOLF_SESSION=<id>`, or
  when an ancestor does: `sudo` and its like start with an environment of their own. Of
  several marks the outermost counts, so the sessions of a Wolf that a session runs, as its
  tests do, are that session's and not closed ones. What runs in the terminal of a session
  is the session's too. A process whose `WOLF_DATA_DIR` is not this deployment's belongs to
  another one of the machine: it is listed as nobody's here, never as a closed session's.
  The rest of what the deployment started, its browser and itself, is the deployment's.
- **CPU** is counted in cores, as `top` does: 1.0 is one core busy for the whole second.
- **Sleeping processes** that are neither a session's nor the deployment's are asked again
  every five seconds, not at every reading: one that wakes up is listed that late at most.
- **The control group** is where the kernel ends a process once the deployment holds more
  memory than its limit: the reading gives what it holds, the limit, and the share at which
  idle engines are let go.
- **GPUs** that say how busy they are in `/sys`, as amdgpu does, are read there; NVIDIA's,
  from `nvidia-smi`, when the machine has it.
- **GPU time of a process** is what its DRM clients' engines worked, from their `fdinfo`, for
  the processes of sessions, of the deployment and the busiest of the rest. Which files of a
  process are on a GPU is looked for again every five seconds, not at every reading.

## Settings

The administrator sets from the web, with the service running, the limits and how
each is earned, the model and the effort behind each level and in the calls, those
and the browser a session gets unasked, the permissions, the co-author, the terminals, the voice, the calls
and how long an engine is kept. It is kept in `settings.json`, under
`WOLF_DATA_DIR`, and stands over the variable of the same thing until it is
undone.

- A limit holds from the next prompt, and for the turns running from the next
  measurement: a slip of the hand can be undone before it ends them.
- The permissions, the co-author and the terminals reach the sessions already
  open, once their engine rests. The model and the effort of an open session stay, and
  those of a call under way.
- A speech model that is missing is fetched by a process apart, now or whenever
  the service starts without it.
- A `settings.json` that cannot be read is left out, and the log says so.

The rest is only in the environment: what the service cannot change without
starting again, and what opens it to others.

| Variable | Default | Meaning |
| --- | --- | --- |
| `WOLF_PROJECTS_ROOT` | required | The directory whose children are the projects; `~` is the home |
| `WOLF_NAME` | `wolf` | What the deployment is called. Its login cookie is called after it |
| `WOLF_LIMITS` | `five_hour=0.8,seven_day=0.5` | The share of each usage window sessions may spend |
| `WOLF_PACED` | `seven_day` | The windows whose limit is earned as they go by: a seventh from the reset, a day of a week, and the rest evenly. Empty paces none |
| `WOLF_USAGE_CHECK_SECONDS` | `300` | How often the usage is measured while turns run |
| `WOLF_MODEL` | the login's default | The model every session runs on |
| `WOLF_PASSWORD_HASH`, `WOLF_SECRET` | unset | The hash of the administrator's password, and the key `./wolf` signs a pass of one minute with, to ask the API whether a session works. Set both and every route asks for the cookie, except `/health`, `/access`, `/login`, `/logout`, `/invitation` and `/join`. `./wolf password` writes them. Read once at start and taken out of the environment of the API: no session, terminal or browser it starts inherits them |
| `WOLF_PERMISSIONS` | `auto` | `auto`: the engine judges each tool call, runs what it finds safe and asks about the rest. `ask`: every tool the settings do not allow waits for an answer in the chat |
| `WOLF_BROWSERS` | unset | The browsers a session may be given: `server=<device id>,laptop=<device id>`, or `on` for any that is connected, unnamed. Unset or `off`, sessions have no browser |
| `WOLF_BROWSER` | the first of them | The browser a session gets when it asks for none by name, and the one every job gets |
| `WOLF_BROWSER_COMMAND` | unset | How the browser of this machine is started, as `brave` or `brave-browser`. Set, the API opens it for the sessions that drive it and closes it when nobody does |
| `WOLF_BROWSER_PROFILE` | one of its own | The directory of the profile that browser runs on. Set to the profile the browser already uses, it comes with its extension and its logins, and nothing else may have that profile open |
| `WOLF_COAUTHOR` | `on` | Git signs every commit a session makes with `Co-Authored-By: Mr. Wolf`, the bot of the Mr. Wolf GitHub App, whose logo GitHub shows beside the person. A clone with `git config wolf.coauthor false` is left alone. `off`, nobody |
| `WOLF_TERMINAL` | `on` | Gives each session a terminal of this machine for the person to type in. `off`, none |
| `WOLF_VOICE` | `off` | `on` turns what the person says into text, and says aloud what the agent writes, with the models of [wolf-voice](../wolf-voice/README.md) which the service fetches by itself |
| `WOLF_IDLE_SECONDS` | `60` | How long a session sits untouched before its engine process is let go: only the sessions at work hold one. Its next prompt starts another, which resumes it in under a second. An engine with tasks running is kept until they end. With four fifths of `WOLF_MEMORY` taken, every idle one is let go at once |
| `WOLF_EAGER_SERVERS` | unset | The [tool servers of the user](../wolf-agent/README.md#tool-servers) that start with every session, by name and separated by commas, instead of when a session first calls them. `*`, all of them |
| `WOLF_DATA_DIR` | unset | Where sessions are kept. Set, they survive a restart; unset, they live in memory |
| `WOLF_WEB_DIST` | unset | A directory holding the built web. Set, the API serves it and answers under `/api` |
| `WOLF_EFFORT` | `medium` | How hard every session thinks: `low`, `medium`, `high`, `xhigh` or `max` |

## Layout

| Module | Holds |
| --- | --- |
| `app` | `create_app(engine, settings, registry, jobs)`: everything is passed in |
| `routes`, `stream` | The HTTP routes and the WebSocket |
| `sessions` | `LiveSession`: one engine session, its state and its numbered events |
| `journal` | `Journal`: one session on disk, its `meta.json` and its `frames.jsonl` |
| `brief` | A frame with the long texts of its tool cut, for a chat that shows a line of it |
| `recall` | `Recalled`: what a session brought back needs of its transcript, folded in one pass |
| `registry` | `SessionRegistry`: the one in memory and the one that also keeps journals |
| `closing` | How a session ends for good, and the temporary chats nobody came back to |
| `workspaces` | `Workspaces`: the directories temporary chats work in, made and erased |
| `schedule`, `jobs` | When a schedule is next due, and `Jobs`: the jobs of the deployment, in one file |
| `aftermath` | What a restart leaves to do: a turn for each session whose work it cut |
| `runs` | What makes a job happen: a new session for each run that is due |
| `browser` | `ManagedBrowser`: the browser of this machine, started on a profile of its own, reached over the DevTools protocol and closed when idle |
| `cdp` | `Cdp`: one connection of the DevTools protocol, to the browser or to one of its pages |
| `view` | The browser in a chat: its picture going out when it changes, a hand on it coming in |
| `pages` | `Pages`: what the pages say by themselves, that they load and what they ask |
| `under` | What is under the pointer on a page: its shape there, and a list, shown to the viewer instead of opened |
| `picture` | `Pictures`: the picture of a page as its browser draws it, no faster than it is looked at |
| `terminal` | `Terminals`: the shell of each session, on a terminal of its own |
| `console` | The terminal in a chat: what its shell says going out, what is typed coming in |
| `dictation` | What a person says to the page: their voice coming in, its text going out |
| `speech` | What the agent writes, said aloud |
| `calls` | The calls: `call` holds the conversation, `desk` what its agent can do, `state` what it is told of the machine, `line` the browser at the other end, `exchange` the calls under way |
| `push/` | The [notices](#notices): what is worth telling and when (`herald`), whom (`devices`), sealed for each (`seal`) and handed to its push service (`post`) |
| `fake` | `FakeBrowser`: a scripted debugging endpoint, for the tests |
| `changes` | `Changes`: whoever listens is told which list changed, so nobody has to ask on a timer |
| `auth` | The password hash, the cookie and the limit on wrong attempts |
| `people/` | The [people](#people): the `database`, who they are (`accounts`), where they are logged in (`logins`), whose each project is (`sharing`), what an agent is told of them (`introductions`) and the account of GitHub each one connects (`github`) |
| `preferences` | `Preferences`: what the administrator set while it ran, over the environment, in one file |
| `control` | The [settings](#settings) the administrator reads and changes, and what each change moves |
| `errors` | `ApiError` and the handlers that turn every error into a `Problem` |
| `site` | `Site`: the built web and the API on one port |
| `settings`, `main` | The environment, and the service assembled on the Claude engine |

## Sessions on disk

With `WOLF_DATA_DIR` set, each session has a directory under `sessions/`, named
by its id, readable by its owner only. `frames.jsonl` holds every frame, one a
line, only ever added to; `meta.json` holds its project, model and effort, the
job that opened it if one did and the name a person gave it; `read` holds how far a person has read.

The transcript is never held in memory: a stream sends the lines of the file as
they are, read off the event loop, and goes on from the byte it reached. Only
without a data directory, where there is no file, does a session keep its frames.

What it takes to send one is given back. glibc keeps what a program frees, and
opens a heap for each thread that competes for one: `memory` holds every thread
to a single heap, and every ten seconds returns what is free in it. On another C
library neither is done. Before that it collects what is held only by itself: a
download over TLS that its reader cuts short, as a player does with a film,
leaves a megabyte so. What the service is made of is set apart once it is up, or
each of those collections would go through all of it.

With no memory left the kernel ends the process with the highest score, and a child
starts with the score of its parent. So every ten seconds `memory` raises the score of
what the sessions started above that of the API, whoever started it: an engine, a
terminal, a browser, and all they run. What starts between two looks has the score
of the API until the next one.

A session says two things for whoever is not looking at it. It is `unread`
while its transcript is longer than what a stream has carried to somebody:
an open stream is a person reading. It is `waiting` while a permission or a
question of its agent has no answer, until the turn ends.

After a restart every session is back, idle, with its transcript. Its engine
session is not started until the next prompt, and then it resumes the one the
last `session.started` named, so the agent remembers. A turn the restart cut
ends in the transcript as `failed`. Closing a session deletes its directory.

What an agent leaves running, a sub-agent or a command, ends with the service
too, and no turn is there to say so. The journal knows it: a task with no end
since the last `session.started`. It is ended there as `stopped`, and `aftermath`
gives its session a turn with nobody asking, a `prompt` marked `restart` that names
what was lost, so the agent sees what was left halfway and starts it again.
An archived session gets none, nor one told less than an hour ago: work that
brings the service down would otherwise start itself again each time.

## Temporary chats

A session with no project. It has the tools of any other and an empty
directory of its own under `/var/tmp`, which is on disk where `/tmp` is often
memory. It keeps no journal: its transcript is in memory, and it is in no
analytics.

It ends when the person leaves it, for another place or with the page: that
ends what it left running and erases its directory and all the engine kept of
it. A page whose connection dropped without a word, such as one on a locked
phone, gets an hour to come back; work under way is not cut, and an answer
nobody gives does not count as work. A restart erases every one of them. The
directories in use are listed in `temporary.json`, under `WOLF_DATA_DIR`, so
the next start erases what a process that died left behind. It schedules no
jobs, which would have no project to run in. What it changed outside its
directory stays changed.

## Sessions that talk

A session may ask which others there are and send one of them a message. The
API answers the first itself. The second it carries, and says at once whether
it arrived: nobody waits. An idle session reads the message as a prompt that
names its sender; a busy one keeps it, with any others, and reads them in
order as its turns end. What it says in that turn goes back the same way, as
a prompt in the session that asked, and starts a turn there. That answer is
owed no answer, so two sessions do not talk for ever on their own. A turn that
fails, and a session closed with a message unread, answer with why.

## Jobs

A job is a prompt with a schedule: five cron fields in the time of the
machine, or one moment for a job that runs once. Nobody fills in a form: the
agent is told, and schedules it with the tools the engine gives it, in the
project of its session and on its model and effort. The list is for reading,
pausing and deleting.

Every twenty seconds the jobs are looked at. One that is due opens a new
session of its project, marked with the name of the job, and tells it the
prompt with a note that nobody is watching. The turn is held to the usage
limits like any other. A run that cannot start says why in its session; a
job whose project is gone opens nothing. Either way the run is noted and the
job waits for its next moment. A job missed while the service was down runs
once when it is back. With `WOLF_DATA_DIR` set the jobs are kept in
`jobs.json` beside the sessions; without it they go with the process.

## The browser of this machine

With `WOLF_BROWSER_COMMAND` set, the browser named by `WOLF_BROWSER` is the
API's to open and close. Before each turn of a session that drives it, it is
started if it is not up: on a profile of its own, under the data directory,
with the DevTools protocol on a local port. Two minutes after the last turn
that needed it, with nobody watching it, it is asked to close and then made
to. A browser that will not start does not stop the turn: the agent finds no
browser and says so.

The profile is its own because a browser only opens that port away from its
usual profile. So the Claude extension is installed and signed in to once in
this one. The port takes no password: it listens on this machine only.

It opens on no screen (`--ozone-platform=headless`), as a window of 1440 by 900
that only its viewers see. On the screen of the machine it would draw nothing
while that is locked: pages that wait for a frame, as many do, would stand
still for the agent too. It is not the headless mode of the browser: it says
the same of itself to a page, and runs its extensions. Its tabs behind the one
in front rest, as in the browser of anybody.

`WS /browser` shows it. Watching opens it and keeps it open. The browser sends
the picture of the tab shown each time the page changes and none while it
stands still, so a page at rest costs nothing to watch. One picture travels at
a time, the last there is: thirty a second at most while the hand of the
viewer is on the page, light ones if it keeps moving and a sharp one once it
stops, and ten when it moves by itself. The browser skips what comes while it
waits, the last picture too, so the stream is started again when the page
settles. No picture is bigger than the room the viewer says it has, and with
`fit` the page takes the size of that room while it is theirs to drive.
A viewer who says they do not look, a tab hidden or a phone locked, is sent
nothing, and after ten minutes of it no longer keeps the browser open. A page
behind another tab is not drawn: it is looked at twice a second instead.
What the viewer does on the picture, pointer and keys, is done on the page,
but only while no session is at work on the browser: it is the agent's until
its turn ends or it stops to ask. Looking at another tab is always allowed.
It is done in order and without waiting for the page to answer: a busy one
holds nobody.

Tabs are listed in the order they were opened, each saying whether it loads.
One that opens because of what the viewer pressed, a window to sign in for
one, is shown to them.
What is typed as an address goes where any browser takes it: words to a search,
a machine nearby over `http`, anything else over `https`. The shape of the
pointer is asked of the page ten times a second at most, while it moves.

A page also opens windows of its own, which are in no picture. A dialog,
`alert`, `confirm`, `prompt` or the question before leaving, holds the page
until it is answered, the agent on it too, and takes an answer only from a
connection that was there before it. So each page is listened to from when it
opens, its viewers are told what it asks, and any of them may answer, whoever
has the browser. The options of a list are read when it is pressed, and picked
for the viewer: it never opens. One in a frame of another site is pressed as
anything else, and what it opens is not seen.

Started on the DevTools port, it tells every page it is driven, and some sites
turn it away for that: claude.ai asks it to prove it is a person and never
lets it through. So the Claude extension cannot sign in again from there once
it lost its sign-in. While the browser is open, each start of the worker of
its extension is heard, and a listener put in it says whether it holds a
sign-in, a token or the one it keeps to start with, then and whenever its
storage changes: nothing is asked again and again. A change is told on
`WS /changes` as `browser`, and read from `GET /browser/status`. A viewer who
holds it can ask to sign in: it starts again with
`--disable-blink-features=AutomationControlled`, on the page where the
extension signs in, and says to no page that it is driven. It stays so while
somebody watches it and nobody else needs it. The next turn of an agent starts
it again as it always runs, and so does any start after it closed: no agent
drives a browser that hides it is driven, a browser left open so by an earlier
run included, known by how it was started.

## The terminal of a session

With `WOLF_TERMINAL` on, `WS /sessions/{id}/terminal` starts the login shell of
the user who runs the API, in the directory of the project, the first time it
is watched. It is a terminal of its own, so `sudo` asks for its password there.
It starts without the `WOLF_` settings, which hold the password hash and the
signing key. It outlives its viewers, and one who comes back is shown the end
of what it said; closing the session hangs up on it and on what it runs. A
viewer that cannot keep up makes the shell wait, as a slow terminal does. A
burst of output is gathered for two milliseconds and goes out as one frame; an
echo of a key, small, goes at once.

A `command` is written at the prompt and never run: the person runs it with a
key of their own. It is written only while the shell waits at its prompt, never
into a program open in it, and it clears what was half typed first.

## Voice

Told to hear, `WS /dictation` takes the voice of the person as bytes,
16-bit samples of one channel at 16 kHz, and sends a `Transcript` each time the
text of all they said changes. A text frame, whatever it holds, says they are
done: the last `Transcript` says `done`, and the socket closes. The sound is
kept nowhere. [wolf-voice](../wolf-voice/README.md) hears it on this machine,
told to expect the names of the projects and the terms of the trade.

What was said is heard again as it grows, a quarter of a second after the last
time at least, and four times as long as the last time took: a slower machine
shows the text in larger steps and spends on it a fifth of the time at most.

It closes with 4404 where nothing hears, and with 4500 when what does fails.

`POST /speech` takes a `Speech`, a piece of a message of 600 characters at most
and its language, and answers with its sound as a WAV file, or with 204 when
there is nothing in it to say. The page asks for the next piece as it plays the
one before, so what nobody stays to hear costs nothing.

## Calls

`WS /call?project=<name>&language=<en|es>` calls a project, or Mr. Wolf himself with
no `project`. The voice of the person goes up as bytes, as in a dictation, silence
included; what comes down is `CallOutput`: what was heard, what is said, and the
sound of each piece as its number in four bytes and a WAV file. The page answers
`played` for each piece it has let be heard, for the API to know who is speaking.

He picks up at once, with a line recorded beforehand. `GET /call/greetings?language=`
lists them and `GET /call/greetings/{id}` is the sound of one, which the page has
before anybody calls; `greeting=<id>` tells the API which one it plays. What hears,
what speaks and who answers come up meanwhile, and the page sends no sound until it
is over. They are recorded the first time one is asked for, and kept in the data
directory: a line changed, or another voice, is another recording. So is any piece
of a word or two he says in a call, such as “One moment,”: the voice takes most of a
second for each, and it is what somebody waits for.

Whoever answers is a small, quick model, `haiku` at `low` unless the administrator
sets another, that reads and never writes. It opens any file of the projects of the caller, pictures too, but those that
hold secrets by their name. The rest it can do is in `calls/desk.py`: look at the
sessions, the projects and what changed in them, the services and what they wrote, and
have a session work. That last takes two steps, and the second is
refused until the person has spoken after the first. Give a call another ability by
adding a `Tool` there. It is told how the server and the sessions are at each turn,
so most questions need no tool, and when a session of the project ends or waits, it
says so.

The agent is asked at the first silence, before it is sure that the person is done.
Until it is, nothing of the answer is told and no tool runs; when the person goes on,
it is taken back and asked anew with all they said. Its first turn, twice as slow as
the others, is spent while the greeting plays.

While he speaks, a voice makes his go low. `wolf_voice.turns` tells from the words
whether it is a remark, and his voice comes back, or somebody breaking in, and he
stops. What he had left to say is forgotten, and he is told where he was cut off.

Nobody hears a tool at work, so he says something before he uses one. When the model
does not, `Call` does it for him.

A person is in one call at a time: calling from elsewhere ends the first. One whose
link drops goes on for a minute, and `held=<id>` takes it up again. It ends when they
say goodbye. After half a minute of silence he asks whether they are there, up to three
times, and then hangs up: a call holds an engine and the models of the voice. Nothing of it is kept but the
sessions it started. It closes with 4404 where nothing hears or speaks, 4405 where
the project is not theirs, 4410 when the call held is over, and 4500 when it fails.

## Notices

A device is told what a person who is not looking would want to know, by the
push service of its browser, with no page open:

| Topic | Told |
| --- | --- |
| `waiting` | An agent asks a question, or leave to use a tool |
| `finished` | A turn ends, fails or is stopped by a limit. Not one the person stopped, nor one that goes on with what waited its turn, nor the answer to another session |
| `jobs` | The same, of the turn of a scheduled job |
| `machine` | A disk that holds the projects or the data is 90 % full. Again only after it was under 85 % |

A device picks its topics, and with `mine` it is told only of the sessions its
person wrote to from it, which a prompt says in `x-wolf-device`.

Nobody is told of what they see. A page says over the stream of a session, in a
`Look`, whether somebody is there to see it: while one is, on any device, the
notices of that session are held. When they leave, a question still open is
told, and an end that came after their last sign of being there. A connection
cut says nothing, and is noticed up to 40 seconds late: what ended in them is
told too.

Each notice is encrypted for the device (RFC 8291) and signed with a key made
by the first device (RFC 8292), so its service carries it and cannot
read it. A service that does not answer is tried twice more; a device it says
is gone is forgotten. The key and the devices are in `devices.json` under
`WOLF_DATA_DIR`: without it, a restart forgets them until each page is opened.

## Login

Passwords are kept as scrypt hashes. A right one sets `<name>_session`, a cookie
scripts cannot read and other sites cannot send: a random token, good for 30
days, of which only the digest is kept. HTTP routes answer `unauthenticated`
(401) without it and the streams close with code 4401. Closing a login ends its
streams at once. Five wrong passwords for one person in a minute
close the login to them for that minute, with `too_many_attempts` (429).

A browser does not tell the ports of a machine apart when it keeps a cookie, so it
is called after the `WOLF_NAME` of the deployment: two on one machine keep a login
each. With no name it is `wolf_session`.

The administrator's password comes from `WOLF_PASSWORD_HASH`. When it is not the
one of the last start, their logins are closed.

## People

Without a login everybody is the administrator, and nothing below shows.

- **Whose things are.** A project belongs to whoever made it, a session and a job
  to whoever opened or scheduled them, and what has no owner is the
  administrator's. A person is given their own projects and those shared with
  them, with every session and job inside; anything else answers as if it did not
  exist. Temporary chats are their owner's alone.
- **Giving one away.** An owner makes a member the owner in their place. Their
  sessions and jobs in it go too, so what those spend is no longer theirs. What
  was spent before there were people has nobody noted for it: it counts for
  whoever owns the project now. Whoever is taken out of a project, or leaves it,
  leaves their sessions and jobs in it to its owner.
- **Who may do what.** Whoever a project is shared with works in it. Its owner
  also renames, archives, deletes and shares it. Only the administrator brings in
  or takes out people. What is not allowed answers 403.
- **What the agent knows.** Once more than one person comes in, each prompt
  reaches the engine under the name of who writes it, in brackets. The first time
  it also says what they are: the administrator, the owner of the project or a
  member of it. That is said again only when it changes, or when the agent may no
  longer know it: its context was compacted, the conversation went back, a turn
  did not complete, or the API started again. The transcript keeps the prompt as
  written. A message of another session says whom that one works for, and a job
  who scheduled it. A prompt that starts with `/` is a command of the engine and
  goes as it is.
- **What is shared.** The Claude login and its limits, the browser of the server,
  and the board of the machine, which names every process but no session of
  somebody else.

It is kept in `people.db`, a SQLite database in the data directory that only its
owner can read. Who shares what is also held in memory, so no request waits for
the disk to know it. `MIGRATIONS` only ever grows: each entry runs once.

## GitHub

What a turn commits, pushes or opens on GitHub is by whoever wrote its prompt,
in a shared project too: the owner of a job for its runs, whoever a message of
another session works for, and in the terminal of a session, whoever opened it
last. A prompt that waits behind the work counts once the agent takes it in.

- **Connecting.** `POST /me/github` has the GitHub CLI, `gh`, ask GitHub for a
  code. The person types it on github.com from any device, and `people` is told
  as changed when the login ends, well or not. A code lasts 15 minutes. The login
  asks for the scopes `gh` asks for, and `workflow`.
- **Connected.** Commits carry the name of their profile and the private address
  GitHub gives every account. Pushes and `gh` use their login. `git@github.com:`
  is reached over HTTPS with it: the SSH key of the server is somebody else's.
- **Not connected.** Commits carry their name here and an address that leads
  nowhere, never the one they come in with. What needs GitHub is refused, saying
  where to connect it, and does not fall back on the login of the server.
- **The administrator** is the machine until they connect an account: its git
  configuration and its `gh` login, as with nobody else there.

Each person has a directory under `github/` in the data directory, only for its
owner, where `gh` keeps the token as text. Each session is given a link to the
one of whoever it works for, which `wolf_agent` hands to git and `gh`: moving the
link needs no new engine. Without a data directory there is none of this.

## TLS

`wolf-api --cert <file> --key <file>` serves HTTPS and WSS, and the cookie is
then one the browser never sends over plain HTTP. A certificate renewed on
disk is picked up by the next connection, with no restart. One that cannot be
read, or that does not match its key, is logged and the last good one stays.

A stop gives the requests under way 5 seconds, and a connection with nothing left
to do 1. A browser says no goodbye on an idle one, and TLS would wait 30 for it.

## Where it breaks

- People are kept apart by the API, not by the machine: every agent and every
  terminal runs as the same user, and can read what belongs to anybody.
- A `GH_TOKEN` or `GITHUB_TOKEN` in the environment of the service wins over
  every login of `gh`, whoever asked: log the server in with `gh auth login`.
  A `GIT_AUTHOR_NAME` there likewise names the author of every commit.
- Only github.com is told apart by person. Another host, a commit signed by a hook
  of the repository or an SSH alias of the server's own goes out as the machine's.
- What the agent left running keeps going for whoever the session works for now.
- A notice of a shared session is held back while anybody is looking at it, the
  person it was for or another.
- The limit on wrong passwords counts for each person whoever tries, so somebody
  on the network can keep one out for as long as they keep trying.
- Over plain HTTP the cookie travels readable. Keep it on a private network
  that encrypts, or give it a certificate.
- Without `WOLF_DATA_DIR` a restart forgets the sessions.
- A temporary chat does not survive a restart, an update included. After a
  process killed outright, files attached to one stay in the temporary
  directory of the machine, as those of any session do. Without
  `WOLF_DATA_DIR`, its own directory stays there too.
- A turn running when the process stops is lost: what the agent was doing is
  not picked up, only ended in the transcript, unless it had left something
  running: then its session is told, and may take it up.
- A second restart while the sessions are still being told, seconds after the
  first, leaves those that were not without their notice.
- A session whose project directory is gone is not brought back. Its files
  stay on disk and a warning is logged.
- The journal is written inside the event loop, a line at a time. Fine for a
  few people; a busy deployment would want it off the loop.
- A session keeps every event on disk until it is closed, and in memory too
  without `WOLF_DATA_DIR`. A very long one grows without bound.
- Transcripts are plain text on disk, and hold what the agent read.
- A notice needs the push service of the browser vendor to be reached from the
  server. One that could not be delivered is logged and lost: the session still
  shows it.
- A device whose person logged out with no connection keeps its notices until
  it is turned off there.
- The stream of an unknown session is accepted and closed with code 4404.
- A project is a direct child of the root. A symlink there is followed.

## Tests

```bash
uv run --frozen pytest services/wolf-api/tests           # the gate, no model
uv run --frozen pytest services/wolf-api/tests -m live   # the whole service, real turns
uv run --frozen pytest services/wolf-api/tests -m screen # the built web, in a real browser
```

The gate runs on the scripted engine of `wolf_agent.fake`. No model is called.

The live lane, `test_live.py`, starts the service as `main` builds it, on a
port and a data directory of its own, and talks to it over HTTP and the
stream as the web does. Its turns are real, on the smallest model: a restart
in the middle of a conversation, a background task that comes back, two
sessions that message each other, a stopped turn, a file each way, a job
the agent schedules and that runs by itself. It takes about three minutes and spends usage of the local login, under the
`WOLF_LIMITS` of the environment. A behaviour that only shows with the real
engine gets its scenario here.

The screen lane, `test_screen.py`, serves the built web from the service on a
scripted engine and opens it in a browser with no window, the one
`WOLF_BROWSER_COMMAND` names; a second one is the browser of the server. It
looks at the page and presses it as a person would: a long session that must
open at its end while its pictures still arrive, and the view of the browser,
which must fill its room, never go blank, and take a press where its picture
shows it. It spends nothing and takes under a minute. A behaviour that only
shows in a real browser, layout and timing above all, gets its scenario here.
