# wolf-web

The control room in the browser: the sessions, a chat with each, and how much
of the account is spent. It talks only to [wolf-api](../../services/wolf-api/README.md),
in the types generated from [the contracts](../../contracts/README.md).

```bash
pnpm install
pnpm dev          # http://127.0.0.1:5173, with the API expected on 127.0.0.1:8000
WOLF_API=http://127.0.0.1:8765 pnpm dev    # the API somewhere else
```

The browser only calls its own origin under `/api`; the dev server passes that
on to the API, WebSocket included.

## Image

A deployment serves the built app from nginx, which also passes `/api` on to
the API, WebSocket included:

```bash
docker build -t wolf-web apps/wolf-web
docker run --network host \
  -e WOLF_WEB_HOST=127.0.0.1 -e WOLF_WEB_PORT=8080 -e WOLF_API_PORT=8765 wolf-web
```

It shares the network of the host, because the API listens on `127.0.0.1` and
nothing else. It listens where `WOLF_WEB_HOST` says.
[`infra/`](../../infra/README.md) starts it beside the API.

## Layout

| Path | Holds |
| --- | --- |
| `src/contracts.gen.ts` | The contract types. Generated: `pnpm contracts`, never by hand |
| `src/lib/api.ts` | Every call to the API; a failure is an `ApiError` with the problem's code |
| `src/lib/transcript.ts` | Frames into what a reader sees. Pure, so it is where the rules live |
| `src/hooks/useSession.ts` | The stream of one session, resumed after the last frame when it drops |
| `src/lib/options.ts` | The names a reader sees for a model and an effort |
| `src/lib/i18n.ts` | Every word the screen says, in English and Spanish, and `t` to say them in the language of the browser |
| `src/hooks/useWorkspace.ts` | Projects, sessions and usage, refreshed on a timer while the page is looked at and after a turn; the options, once |
| `src/hooks/usePeople.ts` | Who uses the deployment, and which of them is here |
| `src/hooks/useRemote.ts`, `src/hooks/useHand.ts` | The browser of the server: its picture and what it says, and the hand of the person on it |
| `src/lib/voice/` | The microphone (`microphone`), its sound at the rate the server hears (`resample`, in the thread of `tap.worklet`) and what is said with it (`dictate`) |
| `src/hooks/useDictation.ts` | What the person says, as text while they say it |
| `src/lib/speech/` | A message in the pieces it is said in, without its code (`pieces`), and what plays them one after another (`speak`) |
| `src/lib/awake.ts` | The screen kept on, asked for again when the person comes back |
| `src/lib/call/` | A call: its link and its microphone (`dial`), what it is picked up with, had beforehand (`greeting`), the voice at the other end (`voice`), where a phone sounds (`route`) and what is being said, pure (`talk`) |
| `src/lib/notices/` | What runs with no page open (`sw`), a notice as the device shows it (`shown`) and signing up for them (`push`) |
| `src/hooks/useControlled.ts`, `src/lib/control.ts` | The sessions on the control page and the one shown; how each stands to the person, and who needs them next. Pure, the second |
| `src/hooks/useSaid.ts` | The last thing said in each session, as it is said |
| `src/hooks/useShape.ts`, `src/lib/shape.ts` | How the chat and the cards share the page, by the room there is |
| `src/hooks/useMachine.ts`, `src/lib/health/` | The machine while it is looked at, as often as asked for, and what is wrong with it (`findings`) |
| `src/lib/whileShown.ts` | A stream held open only while the page is looked at |
| `src/lib/look.ts` | Whether somebody is there to see the page |
| `src/hooks/useNotices.ts` | The notices of this device: whether it gets them, of what, and what keeps it from them |
| `src/hooks/useChoice.ts` | The model and effort of the next session: the last picked, else the API defaults |
| `src/hooks/useWhole.ts` | A tool call and its result with all they said, read when one is opened |
| `src/components/` | The screen: `Gate` (whether to ask for a login), `Login`, `Join` (an invitation), `Sidebar`, `ProjectGroup`, `Notices`, `Confirm`, `QuestionCard`, `Thinking`, `MediaList`, `Chat`, `Composer`, `VoiceBar`, `Listen`, `CallView`, `CallLock`, `Mascot`, `Wave`, `TranscriptItem`, `UsageBar`, `SessionPanel` and `Tasks` (what a session has beside its chat, with its sub-agents and tasks), `ContextLeft`, `Elapsed` |
| `src/lib/analytics/` | The tables of the analytics into what is drawn: cut to a range (`slice`), added up (`totals`), raised as a city (`city`, `iso`), and as a picture to share (`poster` says what is in it, `paint` draws it) |
| `src/components/people/` | The people of the deployment: `Team`, sharing a project (`Share`) and oneself (`You`), with the browsers logged in on |
| `src/components/settings/` | What the administrator sets of the deployment: a page (`SettingsView`), the part of it that is of the deployment (`Deployment`), each limit with its pace drawn (`Limit`, `Pace`), the model behind each level of a chat and behind the calls (`Levels`, a row each by `Mind`) and the speech models as they arrive (`Voice`) |
| `src/hooks/useSettings.ts`, `src/lib/settings/` | Those settings, changed one at a time, and how much of a window is allowed by now |
| `src/components/ui/` | [shadcn/ui](https://ui.shadcn.com) components, owned here: `pnpm dlx shadcn add <name>` |

## Look

The poster of the film: black, the yellow of its title, the red behind it and
paper gone cream. One palette in `src/index.css`, under the role names
shadcn/ui uses (`primary`, `muted`, `destructive`...), plus `blood`, the red of
the poster for shapes. Components name a role, never a colour.

The name is set like the title of the film, in Alfa Slab One over a hard red
shadow (`.title-card`, through `Wordmark`), and only there: everything else is
Inter, with JetBrains Mono for code. `Logo` is the mark, a wolf in a bow tie.
Icons are [Material Symbols](https://fonts.google.com/icons) through `Icon`,
which builds in the SVG of each one it names and nothing else. Fonts and icons
ship with the app: nothing is fetched from another host.

Below 768 px, or on a phone on its side, the sessions and projects are a drawer,
the usage meters lose their labels, and anything that only showed on hover is
always there, sized for a finger. Under a finger the buttons of a sidebar row
that do not fit wait behind its More button, which stays last in the row: one
tap brings them out on the side of the name.

The address names what is shown: `/<project>/<session>` is that session, so a
reload or a link opens it again, and `/<project>` opens a new session of the
project, whose address then takes its place. Back and forward go through the
sessions opened. `/.temporary` opens a new temporary chat: no project has a
hidden name. `/.control`, `/.health` and the other boards have theirs for the same
reason. A temporary chat is listed nowhere, and it ends when the person goes anywhere
else, reloads or closes the page. An address that names nothing there leads to
the start. The server answers any address a browser opens with the web, and a
file the page asks for and the build lacks with 404.

The projects at work go by name, by their last activity or by hand, as chosen
beside New project; the pinned ones always first. By hand, a project is dragged
onto the place of another, or moved up and down from its row, behind More under
a finger. A project the hand never placed goes after the placed ones, by name.
The choice and the places are kept in this browser (`localStorage`,
`wolf.sidebar.order`), and follow a project renamed.

## The browser of the server

`BrowserView` shows it and hands it over. `useRemote` holds the socket: it says
how much room the picture has and whether anybody looks at it, draws one
picture at a time and says when it did. `useHand` turns what a person does on
the picture into what is done on the page: moves and the wheel once a frame,
presses and keys at once and in order. A finger taps, scrolls by dragging, and
holds what it stays on, to drag it. The keys go to a field out of sight, so
AltGr, accents, other alphabets and the keyboard of a phone write as anywhere.
`BrowserTabs` is the strip of tabs; `PageAsks` has the two things a page shows
in windows that are in no picture, its dialogs and its lists.

## Voice

Where the server hears (`WOLF_VOICE`) and the browser gives a microphone, over
HTTPS or on localhost, the button that sends is a microphone while there is
nothing to send. What the person says is written in the message as they say it.
Then it is sent at once, or left written to read over, or forgotten; with keys,
Enter sends it and Escape forgets it.

The page keeps the sound until it ends: when the link drops it opens another
and says it all again, so no word is lost. Whoever leaves the chat halfway
finds the text in the message when they come back. The screen of a phone is
kept on meanwhile. A microphone left open closes by itself after ten minutes,
and what it heard stays written.

Where the server speaks, a button under the last message of the agent, once it
is done, says it aloud. It can be paused or stopped, and goes on while the agent
works on something else. The page asks for the
sound of the first sentence alone, to be heard soon, and for each piece that
follows while the one before plays, so what nobody stays to hear is never made.
Code is not read, and a message is read in the language it is written in,
English or Spanish. Leaving the chat, or starting to dictate, stops it.

Where it does both, each project has a telephone, and so has the head of the page
for Mr. Wolf himself. A call belongs to the page and not to a chat: it is put away
in a strip and goes on while the person looks at anything else.
For that `dial` waits for no clock: the sound that comes and goes is what moves it,
and a page that takes a microphone is not put to sleep on Android. When the
link drops, the same call is taken up again within a minute. Each piece is told to
the server once it was heard whole, and one sent twice is not heard again.

On an Android phone with Chromium the call has a loudspeaker button, and what it was
left at is remembered. Such a phone sounds where its microphone is, so `route` picks a
microphone, `dial` opens it before it closes the other, and `voice` goes on from the
same word. With the button off it sounds by the ear, or in the headset somebody wears.
No other browser lets a page choose, and there the button is not shown.

`Mascot` is Mr. Wolf himself, and tells the call at a glance: he lifts his ears to
whoever speaks, drinks his coffee while he thinks, reads while a tool runs, and moves
his mouth with his own voice. What goes on as long as a mood does moves in steps, and
how loud it is changes him only by tenths, so a silent call draws next to nothing.

A phone that is locked gives a page's microphone silence, on Android a few seconds
later, and no page can change that. So `awake` keeps the screen on, and a touch screen
has a padlock for the phone at the ear: `CallLock` covers the whole screen in black,
stops drawing the call, and opens only with a slide from end to end.

## Settings

Only the administrator has them, at the foot of the sidebar. Each thing is sent
as it is set and applies at once; there is nothing to save. A slider sends once
it is let go. Until then the drawing beside it shows what the limit would be,
with a bar for what is spent, so a limit that would stop the sessions is seen
before it does. What it sets and what stays in the file of the deployment is in
[`infra/`](../../infra/README.md).

## Control

One page to follow many sessions of several projects: the chat of one of them,
and a card for each. Its person puts sessions on it and takes them
off, which neither stops nor deletes anything. The list, the session shown and
whether the cards are pulled down stay in this browser (`localStorage`,
`wolf.control*`). One archived is back in its place once it is at work again.

It is dark while all goes well. Colour is for who needs the person, and a card
has words only when it has something for them: a question, a failure or an
answer not read yet. Nothing changes place by itself. `Auto`, off at first,
brings up whoever needs the person, but never over a message half written nor
over a session that waits for an answer. The digits 1 to 9 bring up a card.

| Shape | When | What is seen |
| --- | --- | --- |
| `wide` | 960 px or more | The chat on one half, the cards on the other |
| `flat` | A phone on its side | The chat, and the cards as a list beside it |
| `tall` | A phone standing | A row of cards over the chat, that a finger pulls down to half the screen |
| `short` | A phone with its keyboard up | The row alone |

On a phone it takes the whole screen when it is opened from the menu, and gives
it back with its button or the way back of the phone.

## A picture to share

"Share", in the analytics, makes a picture of the range on screen, with the address
of Mr. Wolf on it: 2400 by 1350, or 1440 by 1800 for a phone, which is where a phone
starts. `layout` says where each part goes in either shape. The page draws it on a canvas, so nothing
is sent anywhere until the person downloads it, copies it or hands it to an app
from the sheet of the phone. Copying and the sheet need HTTPS or localhost. It
is made for strangers: `posterOf` puts in it no project, no person and no title
of a session, and a test holds it to that.

## Notices

"Notices", under the list of sessions, has the server tell this device what
happens while nobody looks: [what and when](../../services/wolf-api/README.md#notices).
The chat offers it once, the first time a session works. A press on a notice
opens its session in the page there is, or in a new one, and a session looked at
takes its notice away.

A page is looked at while it is in sight and, under a mouse, while the last
sign of its person is less than a minute old.

`sw.ts` is built to `/sw.js`, outside `assets/`: a service worker speaks only
for the addresses under its own. `manifest.json` lets a phone keep the page on
its home screen, which an iPhone asks for before it gives any notice.

## Cost

A transcript grows one frame at a time, so the screen is built to pay for one
frame at a time. `lib/transcript.ts` adds frames to what it already holds and
keeps every unchanged item as the same object; `TranscriptItem` and `Markdown`
are drawn again only when their own item changes; frames that arrive together
are drawn together, once a screen refresh; the input and output of a tool are
drawn only when it is opened. The stream brings their long texts cut, and
`useWhole` reads the rest at that moment, so a long session costs neither the
link nor the memory of the browser what nobody looks at. `Chat.cost.test.tsx` holds this: a text is
parsed once however many frames follow it.

The boards, the view of the browser and the terminal are files of their own,
fetched the first time each is shown (`Late`, `lib/terminal.ts`): what every
visit loads is the chat and the list of sessions.

What turns or beats for as long as it is looked at does it in steps
(`src/index.css`): smoothly, six spinners took the browser from a tenth to a
quarter of a core. The control page asks for the machine every five seconds,
where the health of it asks every second.

## Where it breaks

- A file attached is sent to the session the moment it is picked, pasted or
  dropped, before the prompt. One never sent stays with the session until it
  is closed.
- A file is 25 MB at most, either way. A larger one is refused on the way in
  and the agent is told so on the way out.
- The language is the one of the browser, read once per call: there is no
  switch in the page. What the server says in a refusal the screen does not know
  by its code stays in English, and so does the reason a turn was refused.
- What is said to a microphone reaches the message a second or two late, and its
  last words may change until the person is done.
- Notices need HTTPS, or localhost, and the push service of the browser. Brave
  comes with it off: "Use Google services for push messaging", in
  `brave://settings/privacy`. The page says so when it is refused.
- What a device is told is kept in this browser (`localStorage`,
  `wolf.notices`): clearing it signs the device up again as a new one, and the
  old one is forgotten when its service says it is gone.
- An iPhone keeps the bars of its browser over the control page: Safari gives the
  whole screen to a video and to nothing else.
- The sessions on the control page are those of this browser: another device has
  a list of its own.
- A project is binned, not erased: it moves to `.trash` under the projects
  root, and nothing in the web brings it back or empties that folder.
- A project or a session archived leaves the list for the Archived section
  at its end, and comes back from there or with the next message a person
  sends to it. The sessions of an archived project wait with it, read from the
  archive but not written to, until it comes back; a scheduled job still runs
  in it.
- A project named as a file of the build, `favicon.svg` for one, cannot be
  opened by its address alone: the file answers it.
- The login is asked for when a call is refused, so a page left open notices
  an ended session on its next refresh, up to 30 seconds later.
- The picture of the browser has one dot for each pixel of the page: on a
  screen with more it is as sharp as that. Of the windows a page opens, only
  its dialogs and lists are shown: a date is typed, not picked, a file cannot
  be chosen, and a list in a frame of another site is not seen.
- The image needs the network of the host, which Docker only gives on Linux.
- A session is set, in its chat, to a level or to a model and an effort, and
  changes from its next turn: never under a running one. The last setting made
  is kept in this browser (`localStorage`, `wolf.choice`) and is what the next
  session opens on.
- The models are read until they arrive, and again when the administrator changes
  a setting. The server asks the login for them once an hour, so a model it gains
  shows with a reload after that.
- A permission answered in one tab still shows its buttons in another until
  the turn ends: the stream carries no event for the answer.
- A long transcript is drawn from its end, 150 items at a time; the rest waits
  for "Show earlier". Every frame is still held in memory.
- The session list refreshes every 30 seconds and when a turn starts or ends
  in the open chat; a session busy in the background can look idle for a while.

## Checks

```bash
pnpm check        # types, lint and tests
pnpm contracts    # regenerate the contract types; CI fails when they are stale
```
