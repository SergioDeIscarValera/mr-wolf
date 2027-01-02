# Changelog

Written by hand at each release from the merged pull requests.

## Unreleased

## v0.30.1 (2027-01-02)

- **The server stays up when the machine runs out of memory.** What the sessions run is
  ended before the API, whichever of them took it. A model on a graphics card that shares
  the memory of the machine could have the API ended with the rest. It can still leave the
  machine without memory, and end programs outside the deployment.

## v0.30.0 (2027-01-02)

Follow many sessions of several projects from one page.

- **Control.** A new page beside Health and Analytics: the chat of one session, and a card
  for each of those you follow, whatever their project. Put sessions on it and take them
  off: none of them stops for it nor is deleted. The list stays in that browser.
- **Dark while all goes well.** A card has colour and words only when its session needs
  you: a question, a failure or an answer you have not read. Press a card, or its number
  from 1 to 9, to bring up its chat. Looking at the cards marks nothing as read.
- **Auto.** Off at first. Turned on, it brings up whoever needs you, and never takes you
  from a message you are writing.
- **On a phone.** It takes the whole screen, and a finger pulls the cards down to half of
  it. On an iPhone the bars of Safari stay.
- **A phone on its side.** The menu of the whole web is a drawer there, and the page keeps
  clear of the notch.
- **The page no longer stays shifted up** after the keyboard of a phone closes, which
  happened with many projects.
- **Each board has an address**, so a reload or a link opens it again: `/.control`,
  `/.health`, `/.analytics`, `/.jobs` and `/.settings`.
- **The browser works less while sessions do.** What turns does it in twelve steps and not
  sixty times a second.

## v0.29.1 (2026-12-31)

Git is quicker inside a session, and an open settings page keeps up with the others.

- **Commits, branches and rebases cost less.** What Mr. Wolf adds to git to sign as
  co-author started four programs for each hook, and now starts one. A commit went from 91
  to 28 ms, and a rebase of five commits from 955 to 258 ms.
- **`git init` says nothing it should not.** It printed "not a git repository" twice in a
  session, though the repository was made, and it skipped the hooks of a template.
- **The settings are the same on every screen.** A page that had them open shows a change
  made on another one, without a reload, and so does a phone that was locked meanwhile.

## v0.29.0 (2026-12-30)

Call a project and talk to it, set the server from the web, and let each person work with
their own GitHub.

- **Calls.** Press the telephone beside a project, or the one at the top for Mr. Wolf in
  general, and talk. He looks at the projects, the sessions, the services and their logs
  while you speak, and sets a session to work once you say yes. You can cut him off, and a
  "vale" does not. The call goes on while you do something else, and through a link that drops.
- **Made for a phone.** It has a loudspeaker, and a padlock that turns the screen black for
  the ear and opens with a slide. Lock it with that and not with the button of the phone:
  Android silences the microphone of a web page once the phone itself is locked.
- **What a call needs.** Dictation and reading aloud turned on, and HTTPS. The voice is
  heard and made on your machine, which downloads one model more, of 2 MB. The words go to
  Claude and count against your limits.
- **A page of settings.** The administrator sets the usage limits and how they are earned,
  the models behind Low, Medium and High and behind the calls, the voice, the calls, the
  permissions, the terminal and the co-author, with no restart. It stands over the
  variables of `infra/.env` until it is undone there.
- **Your own GitHub.** Each person connects theirs in the settings with a code. What a
  session commits, pushes or opens is then by whoever asked for it, in a shared project
  too. Until they connect, the administrator goes on with the login of the machine, and
  anybody else is told to connect before a push. Every agent of the machine can read these
  logins: invite only people you trust.
- **Dictation takes half the processor.** Its last words come about 0.2 seconds later.
- **Two deployments on one machine keep a login each.** Logging in to one closed the other.
- **A tool server ends with its session**, however the session is told to end.

## v0.28.0 (2026-12-28)

The picture of the analytics stands upright for a phone, and the health page holds still.

- **An upright picture.** "Share", in the analytics, now makes it horizontal or vertical.
  A phone opens on the vertical one, and either can be chosen on any screen.
- **The health page stays where you scrolled to.** Processes come and go every second, and
  the page went up and down with them. It no longer moves, and the list keeps the room of
  those that left until you fold it.
- **A shorter list of processes.** It was filled up with idle ones that had just started.
  Among the idle, the largest now come first, and only what uses a GPU is listed for it.

## v0.27.0 (2026-12-28)

The analytics become a picture to share.

- **A picture of what the agents did.** "Share", in the analytics, makes one of the range
  on screen: the token city, the tokens, six numbers more, the models that spent the most
  and the address of Mr. Wolf.
- **To post where you like.** It is downloaded, copied, or handed to an app from the sheet
  of a phone. Copying and the sheet need HTTPS or localhost.
- **Made for strangers.** It names no project, no person and no session. The page draws it,
  and nothing is sent anywhere until you do it.

## v0.26.1 (2026-12-28)

The tool servers nobody calls are gone from the first session of the day too.

- **The first session of the day is as light as the rest.** It starts each server once
  to learn what it offers, and the server then stayed for as long as the session did.
  It now ends after 30 seconds of silence and starts again at the first call. With two
  Python servers, what they held went from 143 to 11 MB.
- **Servers made with the Python SDK 2.x wait as well.** With its defaults they offer to
  tell of changes, the CLI asked them to as it opened, and that started them with every
  session. That request is now answered in their place.

## v0.26.0 (2026-12-27)

A session no longer holds the tool servers it does not use.

- **Lighter sessions.** The Claude CLI starts every local MCP server you set up with
  each session, and most sessions call none. Now a small process of 5 to 8 MB takes
  its place and starts the server at the first call. On a machine with one such
  server, a session at rest went from 113 to 48 MB. With no local MCP server there is
  nothing to save.
- **What it costs.** The first call to a server waits for it to start, about half a
  second, once each time the session wakes. Once a day, a server starts with the first
  session of a project, to learn what it offers.
- **Which servers.** Those you added for yourself, in every project or in one. Those of
  a project's `.mcp.json`, those of a plugin, remote ones, and all of them where an MCP
  policy exists start as before.
- **`WOLF_EAGER_SERVERS`** names the servers that must start with every session, for one
  that works just by being up. `*` is all of them, which turns this off.
- **An update that waits stays small.** `./wolf update --later` gained memory for as
  long as it waited for a session, up to about 450 MB in six hours. It now stays at 23.
  This starts with the update after this one.

## v0.25.2 (2026-12-27)

Health tells a session at work in the background from an idle one.

- **No false notice.** A session whose turn was over, with a sub-agent or a command
  still running, was told as idle next to a button that ends its processes, the
  sub-agent among them. It no longer is.
- **The list of sessions says it.** Such a session keeps its yellow mark and reads
  "Work in the background". One that is really idle and left processes behind is
  told as before.

## v0.25.1 (2026-12-27)

A restart no longer waits for an open page to say goodbye.

- **Back sooner after an update.** A browser with Mr. Wolf open, or a phone out of
  reach, could hold the stop of the service for up to 5 seconds. It now takes about
  1. The requests under way keep their 5 seconds. The update that brings this still
  stops the old way.
- **One false alarm less.** That wait left an error about 0 running tasks in the
  log, with nothing broken.

## v0.25.0 (2026-12-27)

An update no longer cuts the work a session left in the background.

- **Updates wait for sub-agents too.** A session whose turn was over, with a
  sub-agent or a command still running, counted as free, and an update ended that
  work. Now it waits for it. This starts with the update after this one: the one
  that brings it here still waits only for turns.
- **You see who is at work.** The sidebar marks a session with work in the
  background, and other agents are told so too. `./wolf update --later` names the
  sessions it waits for. After six hours it gives up without cutting anything, and
  `./wolf status` says whom `--force` would cut.
- **What is cut anyway is told.** After a crash or a forced update, a session that
  lost work gets a turn by itself that names it, so its agent looks at what was
  left halfway and takes it up. Nobody has to write first. Archived sessions get
  none, nor one told less than an hour ago.
- **A development server left running holds updates back.** Stop it, or force the
  update.

## v0.24.4 (2026-12-27)

The panel of a long session opens at once.

- **No more frozen page.** Opening the panel of a session with hundreds of
  sub-agents and tasks could freeze a phone for seconds. It now shows the first 30
  and brings the rest as you scroll. What a sub-agent said comes the same way.
- **Lighter while the agent works.** The list is drawn again only when a task
  changes, not with every sentence.

## v0.24.3 (2026-12-26)

The log speaks of real faults only.

- **Whoever leaves is not a failure.** Leaving the dictation or the view of the
  browser while it was still starting, or logging out meanwhile, could end in an
  error in the log if the start then failed. Nobody lost anything by it, and now
  it leaves none.
- **The dictation hides nothing.** It used to swallow errors that had nothing to
  do with somebody leaving. Those now reach the log.

## v0.24.2 (2026-12-26)

Nobody misses a notice because their phone lost the network.

- **Notices reach a phone that went out of range.** The server went on taking its
  person for present for half a minute more than it should, and a turn that ended
  then could go without its notice. Now a connection that stops answering is cut
  at once, and the notice goes out.
- **A chat that cannot be read tries again** instead of standing still.
- **Updates no longer hang.** One download left halfway could hold the service for
  90 seconds, until it was killed. It now waits 5 seconds at most and closes in
  order. A request that takes longer, such as a large upload, is cut.
- **Python 3.14.8 or later,** which ends a lost connection only once. A machine
  with an older one downloads about 35 MB with this update.

## v0.24.1 (2026-12-26)

An update no longer says that finished work failed.

- **No false notice after an update.** Updating or stopping the service ends the
  agents at rest too, and each of those chats was marked as failed and told its
  person "It stopped halfway". Work that was already done now stays done. A turn
  that is really cut is told as before.

## v0.24.0 (2026-12-26)

Mr. Wolf speaks.

- **Listen to the last message.** A button under it says it aloud, code aside,
  in Spanish or English. Pause it, stop it, or let it go on while the agent
  works on something else. Dictating silences it.
- **A voice of his own.** Deep, unhurried, and with the accent of Spain. Figures,
  units, dates, paths and initials are said as a person would say them.
- **Nothing leaves the machine.** No service and nothing to pay. It takes no
  memory at rest and up to 0.4 GB while somebody listens.
- **To have it,** `WOLF_VOICE=on`, the same that brings the microphone. Whoever
  has it on already gets the voice with this update, which fetches 140 MB once.

## v0.23.0 (2026-12-26)

More than one person on the same server, each with their own projects.

- **Everybody logs in once more** after this update.
- **Invite people.** From "Account", the administrator writes an e-mail and
  hands over the link it gives. Whoever opens it chooses a name and a password.
  Everybody has their own projects, chats, jobs and notices, sees which browsers
  they are logged in on, and can log any of them out.
- **A project starts private.** Its owner shares it by e-mail, or gives it to
  one of its members. Projects from before this version belong to the
  administrator until given away, and what they had spent goes with them.
- **Who spends what.** Analytics ranks people by tokens and splits them by model.
- **The agent knows who writes.** It is told once what each person is in the
  project, and from then on only their name.
- **Apart, not locked away.** They all share the Claude login of the server and
  its limits, and an agent can still read the whole disk. Invite only people you
  would give a shell to.
- **A new five hour window stops nobody.** The turns running as it reset could
  be cancelled for an "unknown" usage.

## v0.22.0 (2026-12-26)

Your phone tells you when the agent needs you, with the page closed.

- **What is worth telling.** A question or a permission that waits for you, a
  turn that ended, failed or was stopped by a limit, a scheduled job, and a disk
  nearly full. Each device chooses which, under "Notices" in the sidebar.
- **Never what you are looking at.** A session open in front of you says
  nothing. If the connection drops, what ended meanwhile is told all the same.
- **Private and free.** A notice goes through the push service of your browser,
  encrypted: only your device reads it. No account and no new package. It needs
  HTTPS. An iPhone asks for the page on its home screen first, and Brave for its
  push messaging to be turned on.
- **Less memory.** Films and sounds cut short over HTTPS no longer pile up in
  the memory of the service: after 120 of them it held 205 MB, and now 95. At
  rest it takes a little less than before, with the notices in it.

## v0.21.0 (2026-12-25)

Talk to the agent: what you say is written in the message as you say it.

- **One button for both.** While there is nothing to send, the send button is a
  microphone. What you said is sent at once, left written to read over, or
  forgotten.
- **Nothing leaves your server.** The speech model runs on it, with no outside
  service, no key and no cost. It tells by itself which of 25 European
  languages it hears, and expects the names of your projects and the terms of
  the trade.
- **Off until you ask for it.** Set `WOLF_VOICE=on` in `infra/.env` and run
  `./wolf up`, which fetches the model, 640 MB, once. It takes 0.9 GB of memory
  while somebody speaks and none a minute after. The browser gives its
  microphone over HTTPS or on localhost only.
- **No word lost.** A link that drops in the middle is opened again and hears it
  whole, and whoever leaves the chat finds the text in the message.

## v0.20.0 (2026-12-25)

Mr. Wolf over HTTPS, still on a private network.

- **HTTPS with a certificate of your own.** Set `WOLF_WEB_NAME`,
  `WOLF_TLS_CERT` and `WOLF_TLS_KEY` in `infra/.env` and run `./wolf up`. The
  browser stops warning, gives the page its clipboard, and never sends the
  cookie over plain HTTP. With the three empty nothing changes.
- **No port open to the internet.** The name points to the private address and
  the certificate is earned through the DNS of a domain. The steps, with
  certbot and Cloudflare, are in `infra/README.md`.
- **A renewal ends no turn.** With `WOLF_WEB=built` the renewed certificate is
  served from the next connection on, with no restart, and one that cannot be
  read leaves the last good one in use. `./wolf status` says until when it
  holds.

## v0.19.3 (2026-12-24)

Health calls a session closed only when it is.

- **The tests of a session are that session's.** A session that runs a Wolf of
  its own, as the tests of this project do, had its engines listed as closed
  sessions, new ones on every run, and stopping them broke the work in
  progress. They now count as the session that runs them, which cannot be
  stopped while it works.
- **Two deployments on one machine leave each other alone.** Each listed the
  live sessions of the other as closed, with a button to stop them. Now each
  shows only its own.

## v0.19.2 (2026-12-24)

The API holds the memory it uses, not the most it ever used.

- **Memory goes back to the machine.** Opening several long conversations at
  once left the API holding all it took to read them, for as long as it ran.
  What it no longer uses is now returned every ten seconds. With the same work
  on 76 sessions, it rests at 123 MB where it stayed at 439.

## v0.19.1 (2026-12-24)

The analytics and the usage, read well on a phone.

- **What a finger presses stays.** The box of a chart and the limits of the
  usage bars were gone as soon as they showed. They stay until something else is
  pressed. A finger slid across a chart reads it point by point, and one that
  scrolls the page leaves the reading alone.
- **A cloned repository no longer squeezes the charts.** Its old commits
  stretched the days of the city and the river back to the first of them. Those
  days are now the ones the agents worked in; the seismograph still shows every
  commit.
- **Names, dates and hours stay in their card** and off one another, on a phone
  above all. The podium takes the width there is, and the column that is read no
  longer fades with the rest.
- **Only the charts in sight are drawn again** when the range or the data
  changes. On a phone the change shows about four times sooner, and the page
  takes a quarter less memory.

## v0.19.0 (2026-12-24)

The browser of the server in the hand as if it were one's own, and a health and
an analytics that open at once.

- **The browser of the server needs no screen.** It draws at full speed with the
  desktop locked, dark or with nobody logged in, on the same profile and with the
  same extensions. It no longer opens a window on the desktop of the server, and
  draws 3D by software.
- **It answers the hand.** The page is streamed as it draws, where a screenshot
  was taken again and again: a press shows in 17 ms instead of 40, and a scroll
  in 29 pictures a second instead of two. It stops when the hand does. Nothing is
  sent to whoever is not looking.
- **It is used as any browser is.** Dragging, selecting, double press, touch,
  the wheel, accents and every keyboard work on the page, which takes the size
  of the room it is shown in.
- **What a page asks is answered.** Its dialogs and its lists open over the
  picture. An alert used to leave the browser dead, for the agent too, with
  nothing said.
- **Tabs stand in a strip**, in the order they were opened, each with its close
  button and a spinner while it loads. A page can be stopped, and the address
  bar takes words to search.
- **It says why it did not start.** The end of what the browser wrote goes to
  the log. An extension loaded from a folder that is gone is left out, where it
  kept the browser from opening: install it in the profile instead.
- **The analytics open at once after a restart**, in 0.2 seconds instead of
  almost four. What was counted of the sessions and the commits is kept in the
  data directory, and stays counted once the engine deletes its transcripts. The
  first look after this update still reads everything, once.
- **Each chart is drawn where it is scrolled to**, once. The page takes half the
  memory and half the processor to open, and coming back to it shows the last
  reading while it is read again.
- **The health of the machine takes half the processor** to look at, on the page
  and on the server, and opens in half the time. A process of nobody's here that
  wakes up may take five seconds to be listed.
- **The number of a tile stays on one line** where the tiles are narrow.

## v0.18.0 (2026-12-22)

Temporary chats, for a job of no project.

- **Temporary chats.** A button in the header opens a chat with every tool of a
  session, in an empty directory of its own. It is listed nowhere and ends when
  the person leaves it: the conversation, its files and all the engine kept of
  them are erased. Leaving one at work is asked first. It keeps no journal, is
  in no analytics and schedules no jobs, and a restart or an update ends it.
- **It ends with its page too.** Closing the tab or the whole browser erases it
  within a second or so. A page whose connection only dropped, such as one on a
  locked phone, has an hour to come back.
- **Closing a session at work takes a second.** It took almost six: the CLI is
  asked to stop first, where it was waited for and then killed.
- **Log out is at the foot of the sidebar**, with its name. On a phone the
  header shows the logo alone, so both usage meters and the buttons fit.

## v0.17.1 (2026-12-22)

Two fixes for whoever reads on a phone.

- **The start fits the screen.** A long title in the list of recent sessions
  made the start wider than a phone, and it scrolled sideways. It is cut short
  now.
- **The button to the end gets out of the way.** It fades out a second and a
  half after the chat stops moving and is back with the next move. Hidden, it
  takes no clicks, and the keyboard still reaches it.

## v0.17.0 (2026-12-21)

Lighter on the server and on the page, and a chat that is easier to move in.

- **A transcript is never cut on a restart.** A message holding one of the line
  separators of Unicode, as U+2028, was read as a broken line of the journal:
  a restart dropped it and everything after it, on disk too. Only a line feed
  ends a line now.
- **Transcripts stay on disk.** The API no longer holds them in memory: a
  restart folds each one a frame at a time, and a stream sends the lines of the
  file as they are, read off the event loop. With 55 real sessions the API
  takes 57 MB after a restart instead of 119, and opening the longest chat
  holds the others up for 57 ms instead of 338.
- **The work of the agent is read when it is opened.** A stream asked to be
  `brief` cuts the long texts of a tool, and `GET /sessions/{id}/frames/{seq}`
  gives one whole. The chat asks for both, and draws 60 messages at first
  instead of 150: the longest one shows in about half the time.
- **Nothing for whoever is not looking.** A hidden page stops asking for the
  usage, which started a process on the server, and the boards and the view of
  the browser are fetched the first time each is shown.
- **Around a chat.** A button leads back to the end and marks what arrived
  meanwhile, earlier messages load by themselves without moving what is being
  read, and each block of code has a button to copy it.
- **Where one left it.** The start screen lists the five sessions touched last.
- **Tools by what they do.** `mcp__wolf__send_file` reads “send file”, with who
  serves it beside, in the chat, the permission prompt and the analytics.
- **Health without its title**, as the analytics board.

## v0.16.1 (2026-12-21)

Opus 5.6 and Sonnet 5.6.

- **The newest models.** `claude-agent-sdk` 0.2.201 brings Claude Code
  2.1.354, where `opus` is Opus 5.6 and `sonnet` is Sonnet 5.6. The simple
  selector follows: Medium runs Sonnet 5.6 and High runs Opus 5.6. Low stays
  on Haiku 5.5. Opus 5.5 and Sonnet 5.5 stay in the menu by their full ids.

## v0.16.0 (2026-12-14)

How the server is doing right now, and which session is taking it.

- **Health board.** A row above Analytics opens the machine live, a reading a
  second: what is wrong first, the worst at the top; CPU, memory, GPU, heat,
  network and disks with the line of their last minute; the deployment's
  memory against its limit and the mark where idle engines are released, its
  CPU, the processes the kernel ended and the work held up waiting; every
  core; the disks, the swap and the GPU's shared memory.
- **Whose each process is.** A render, a build or an ffmpeg counts for the
  session that started it, also through `sudo` and from its terminal, by the
  mark in its environment or its nearest marked ancestor. Sessions go by what
  they take, with their busiest process, and processes sort by CPU, memory or
  GPU. GPU time per process comes from the kernel's DRM file info, and
  NVIDIA cards are read through `nvidia-smi`.
- **End what was left running.** What a closed session left behind, or an
  idle one that still holds much, is ended from the board after a
  confirmation: `DELETE /machine/sessions/{id}/processes`. A session at work
  is left alone.
- **Light while watched, free when not.** `WS /machine` reads the machine
  only while somebody watches and a hidden page closes it. A reading takes
  about 20 ms over 1,200 processes, and the bars slide on the compositor, so
  the board costs a browser about 17 ms a second.

## v0.15.0 (2026-12-13)

What the agents of a deployment spent and did, drawn as a board of charts.

- **Analytics board.** A row above Scheduled jobs opens nine chapters over a
  range and a project: six headline tiles; a token city, an hour of work per
  tower; a river of the tokens each model wrote; the projects on a podium
  with their commits and pull requests; the week as a clock in relief; the
  tools as a ring whose red is the share of calls that failed; commits as a
  seismograph; turns as currents from project to outcome; the files touched;
  and every turn by how long it ran. Each chart turns into a table.
- **Only this deployment.** Tokens come from the CLI transcripts of the
  sessions the SDK started under the projects root, each reply counted once,
  so a person's own use of the same account stays out. A ledger in the data
  directory keeps what closed sessions did.
- **Light on the wire and the machine.** `GET /analytics` gathers once for
  every reader for 30 s, reads the histories of the projects side by side and
  is gzipped to about an eighth. The board redraws nothing when a reading
  brings the same numbers, and a hover costs a few milliseconds.

## v0.14.0 (2026-12-13)

A session has an address to link and come back to, and the projects go in
the order their person wants.

- **Addresses.** `/<project>/<session>` opens that session and `/<project>`
  opens a new one in that project; anything else lands on the start. Picking
  a session moves the address, so Back and Forward walk the sessions and a
  reload keeps the one open. The API serves the web for any page address with
  no file behind it, and still a 404 for a missing asset.
- **Order of the projects.** Beside New project, the projects at work go by
  last activity, by name or by hand, the pinned ones always first. By hand, a
  project is dragged onto the place of another, or moved up and down from
  its row, behind More under a finger. The choice and the places are kept in
  this browser and follow a renamed project.
- **A tray that fits.** Under a finger a button used from More puts the rest
  away, and a tray out takes the whole row of a project, so it fits a 360 px
  phone without covering anything.

## v0.13.2 (2026-12-13)

What is written is kept, what was archived can be read, and a conversation
opened again is there at once.

- **Drafts kept.** The message being written to a session waits for it in the
  browser through a switch to another session or a reload, and goes once sent
  or when the session is closed.
- **No keyboard on play.** Under a finger the message field waits to be
  touched before it takes the focus, so playing a film no longer raises the
  keyboard of a phone.
- **Read the archive.** Archived projects unfold in the sidebar with their
  sessions, and archived sessions open to read, with a bar to bring them back
  instead of a message box.
- **Loading said as loading.** A session opening says it is loading, never
  that it is empty, and holds its message until the conversation is there.
  The batch stream answers `[]` at once when there is nothing to send.
  Reconnecting shows only once a connection dropped.
- **Back at once.** The web keeps the last 8 conversations read, with their
  Markdown parsed, and asks only for what came since. A long conversation
  opened again takes 31 ms instead of 91, and the server sends 2 bytes
  instead of 180 KB.
- **The clipboard of the browser view.** Copy, cut, paste, select all, undo
  and redo use the keys of the person, Control or Command. What they copy or
  cut in the browser of the server reaches their own clipboard, and a button
  copies the selection on a phone.
- **No false sign-out.** A sign-out of the Claude extension is told only once
  it lasts 5 seconds, so the token it rotates on startup no longer flashes
  the sign-in banner when a message wakes the browser.

## v0.13.1 (2026-12-12)

The browser of the server signs in to Claude again from afar, and the
repository keeps its dependencies and branches in order by itself.

- **Sign in from the chat.** When the Claude extension of the browser of the
  server loses its sign-in, the chat of a session that holds that browser says
  so above the message, with a Sign in button. One press opens the browser as
  for a person, on the page where the extension signs in: started without
  telling pages it is driven, so claude.ai lets it through. The next turn of an
  agent starts it again as it always runs.
- **Heard, not asked.** The API hears the extension sign in or out the moment
  it does, through a listener in its worker, and tells the web on
  `WS /changes`. Nothing polls: the web reads `GET /browser/status` once when
  it connects and then only when told.
- **Patched dependencies.** `cross-spawn` 7.1.2 and `minimatch` 11.0.10 close
  the open Dependabot alerts.
- **Security fixes and CodeQL.** `tools/setup_github.sh` switches on
  Dependabot security updates and CodeQL code scanning.
- **Back-merge branches cleaned up.** A release deletes the `backmerge/*`
  branches that merged themselves, and the branch cleanup no longer fails on a
  branch already gone.

## v0.13.0 (2026-12-08)

Messages sent while the agent works, messages edited or said again, and long
sessions that open at their end at once.

- **Send while it works.** While a turn runs, Send stays beside Stop. A
  message sent then waits below the chat marked Queued, moves to where the
  agent took it in once it does, and says so when the agent stopped before
  taking it.
- **Edit and retry.** A message of yours can be edited or said again from the
  point it was said, with the conversation only or with the files the agent
  changed since put back. What came after is kept as a version: `‹ 1/2 ›`
  goes back and forth between them. The actions show on hover, on tap or on
  focus, and stay out of the way otherwise.
- **Files back across versions.** Going back before an earlier edit still
  puts every file back as it was, through each conversation that still holds
  its copy.
- **Long sessions open at their end.** The transcript arrives in one message
  and is drawn once: the longest real session, on a CPU four times slower,
  settles at its end in 1.1 s instead of 6.7 s, mounting 151 items instead of
  2685.

## v0.12.0 (2026-12-07)

Many sessions at once on a fraction of the memory, films that seek, and the
login secrets kept to the API.

- **Engines only while they work.** An idle session lets go of its engine
  after a minute instead of fifteen (`WOLF_IDLE_SECONDS`), unless a command
  or a sub-agent it left running is still at work. Six sessions waiting for a
  person hold 73 MB instead of 1102 MB, and their idle CPU drops tenfold.
- **Ready while you type.** Writing to a session starts its engine before the
  message is sent: the first prompt after a pause answers as fast as one
  sent to an engine kept warm.
- **Nothing left running.** Every process a session starts carries
  `WOLF_SESSION=<id>`. Archiving or closing the session ends whatever of them
  is still there, daemons included.
- **Transcripts on disk.** A session keeps its transcript in memory only
  while somebody reads it, archived or not.
- **Films that seek.** A film a session hands over can be taken forward, back
  to its start after it ended, or to any second, without leaving the chat.
  Media are read from disk a part at a time.
- **Secrets kept to the API.** `WOLF_PASSWORD_HASH` and `WOLF_SECRET` are read
  once and reach no engine, terminal or browser the API starts.

## v0.11.0 (2026-12-06)

Work put away without deleting it, and a sidebar that answers a finger.

- **Archive.** A project or a session is archived from its More tools: it
  leaves the main list for a folded Archived section at its end, with the
  count, and comes back from there. A search looks in it too. Writing to an
  archived session brings it, and its project, back to work.
- **Light when archived.** An archived session nobody is reading holds no
  engine and keeps its transcript on disk only: 22 archived sessions out of
  27 hold 8.7 MB instead of 24.8 MB. Archiving answers at once, where a
  project with five open sessions used to take four seconds.
- **One tap on More.** Under a finger, More brings out the rest of a row at
  the first tap and stays where it is; the pin shows to the left of the tools
  instead of pushing them.
- **Centred symbols.** The symbol of every button sits in the middle of its
  box, the send arrow among them.
- **Lines on a phone.** Under a finger, Enter starts a new line in the
  message and the send button sends it. A mouse still sends with Enter.

## v0.10.0 (2026-12-06)

Sub-agents in sight, and how much context is left.

- **Sub-agents and tasks in the panel.** The panel beside the chat lists the
  sub-agents and the background commands of a session: each card says what
  it does, on which model, for how long, and how much context it has left.
  One opens to show what it was asked and all it says and does.
- **Followed from the chat.** The call that set a sub-agent going spins while
  it works, says for how long, and opens it in the panel. What a sub-agent
  says stays out of the chat, and no longer makes its session look busy.
- **Context left.** A ring in the head of the chat shows how much of the
  context is left before the agent compacts it: yellow at a quarter, red at a
  tenth. The first one shows in under a second, asked of the CLI the session
  already runs.
- **Time at work.** "Working" says for how long the agent has been at it
  without a break, to the second.
- **One turn, one end.** A turn ends with the result of its own prompt. The
  report of a sub-agent and the end of a background task used to close a
  turn twice in a row.
- **One row on a phone.** The bar under the message keeps attach, effort,
  browser and send on one line of equal controls, with send on its centre.
  The simple effort panel offers Low, Medium and High.

## v0.9.4 (2026-12-05)

A browser that comes when called, and a chat that fits a phone.

- **No more blank tabs.** The browser of the server starts with no page, on a
  port it writes in its profile. One an earlier run left open, as a restart
  of the API does with a browser of a snap, is taken over with its tabs; every
  turn used to start another over it, which only added a blank tab to the one
  left open and showed nothing.
- **A profile in use is left alone.** While a window of the browser holds its
  profile, nothing is started over it, and the view says to close it.
- **The view says why.** No browser on this server, a profile in use, or a
  browser that did not start, each with its words and a button to try again.
  With no tab open, the address bar opens one.
- **A chat as wide as a phone.** Folded titles truncate, tables scroll inside
  themselves, long words and links break: nothing moves the chat sideways.
- **Back to the end on sending.** A message sent from higher up takes the chat
  to its end, where the answer comes.
- **Where you are.** The head of a chat names the project and then the
  session.

## v0.9.3 (2026-12-05)

Commits signed by Mr. Wolf.

- **Mr. Wolf as co-author.** Git signs every commit a session makes with a
  co-author trailer for the bot of the Mr. Wolf GitHub App, and GitHub shows
  the wolf beside the person. Git writes it, not the model, so it is there
  whatever made the commit: the agent, a script, a merge, an amend. The
  repository's own hooks still run first. `WOLF_COAUTHOR=off` turns it off,
  and a clone with `git config wolf.coauthor false` is left alone.

## v0.9.2 (2026-12-05)

The film, for good.

- **A film that stays.** The README points at a copy of the demo film that
  GitHub keeps: the first one was deleted and left a dead link.
- **Less at the top.** The film comes after the opening, and the control room
  has a section of its own after what you get.

## v0.9.1 (2026-12-05)

A front page that shows the work.

- **A title card.** The README opens with the wolf and the name in the colours
  and letters of the web, the line typed out under them.
- **The film.** A demo of 37 seconds under the title: a bug on a phone, the
  job told in the web, the fix, a job for every morning.
- **The control room and under the hood.** Two drawings that move: five
  sessions at work, and one job going from the phone through the units to the
  model and back.
- **Up to date.** The text says what the releases since v0.1 brought: files,
  jobs, a browser and a terminal for each session, the phone, the limits.

## v0.9.0 (2026-12-05)

A terminal beside the chat.

- **A terminal for each session.** A Terminal tab beside the chat, next to the
  Browser one, opens the login shell of the server in the project of the
  session, and `sudo` asks for its password there. The shell outlives the tab
  and the page, shows what it said to whoever comes back, and closes with its
  session. On a phone a row of keys gives Esc, Tab, Control C and the arrows.
  `WOLF_TERMINAL=off` turns it off.
- **A command handed over.** When a step is the person's alone, such as
  `sudo` or a password, the agent hands the command over as a card in the
  chat. Its button opens the terminal with the command written at the prompt,
  never run: the person presses Enter. With a program open in the terminal
  nothing is written, and the card says why.
- **The output back to the session.** "Send to the session" puts what is
  selected in the terminal, or what it shows, in the message as a code block,
  to read before it is sent.
- **Quick to open, light to stream.** The terminal is fetched before it is
  reached for and opens in about a tenth of a second, and a burst of output
  goes out in a few large frames instead of thousands of small ones.

## v0.8.1 (2026-12-05)

A deployment that holds when memory runs out.

- **One process ends, not the API.** The API and everything its sessions run
  share a limit of memory, `WOLF_MEMORY`, half of the machine unless set, with
  no swap. Past it the largest process is ended, a video being encoded for
  instance: its tool fails, and the API and the other sessions go on. Before,
  that process took the API with it and every session lost its turn.
- **Idle engines go first.** With four fifths of that limit taken, every idle
  session lets go of its engine within a minute instead of after
  `WOLF_IDLE_SECONDS`. Its next prompt starts another, which resumes it.
- **The memory in the status.** `./wolf status` says what the deployment
  holds, its peak since it started and its limit.
- **A shutdown that finishes.** A session being closed takes no message from
  the others, and a prompt for an agent that is gone fails as the engine
  contract says: the API closes every session when it stops.

## v0.8.0 (2026-12-05)

A sidebar that stays as it was left.

- **Projects by name.** The sidebar lists the projects by name, case aside and
  with numbers counted as numbers, instead of by their newest session: a
  project is found where it was a minute before.
- **Folds that are remembered.** Which projects are folded and which are
  unfolded is kept by the browser, and is how they stand on the next visit.
- **Pins.** A project or a session is pinned from its row and goes to the top
  of its list, with its pin in sight to undo it. The browser keeps the pins,
  and a renamed project takes its pin and its fold to the new name.
- **A name for a session.** A session is renamed from its row. The API keeps
  the name through a restart, and it is the one the other sessions see when
  they list it or get a message from it.

## v0.7.0 (2026-12-05)

A deployment that works on itself.

- **An update that goes back.** If the release it moved to does not start,
  `./wolf update` returns to the one before and starts that. The release is
  not tried again until asked with `--force`, and `./wolf status` says which
  of the two happened.
- **An update asked from a session.** `./wolf update --later` hands the move
  to a unit of its own and returns: it waits until no session is working, so
  the session that asked for it ends its turn first.
- **Two on one machine.** `WOLF_NAME` names a deployment, its units and its
  containers, so a second checkout runs beside the first on ports of its own.
  `./wolf status` names it.
- **Working on it from itself.** `CONTRIBUTING.md` says how a session in a
  clone of this repository carries the work: a trial under another name, the
  lanes, and the deploy once the release is merged.
- **A wheel turned down keeps the chat following.** Going to the end with the
  wheel while more was being said could leave the chat short of it.

## v0.6.0 (2026-11-29)

The browser of the server.

- **A browser for each session.** A session is held to one of the browsers
  the host names, picked beside the model. The one on the server is opened by
  the API when a session or a viewer needs it and closed when nobody does, on
  a profile of its own or on one given with `WOLF_BROWSER_PROFILE`.
- **Seen and driven from the chat.** A side panel on each session, closed
  until asked for, opens the browser of the server: the tab the agent is on,
  followed while it works, and a hand on it once it stops. Tabs can be
  closed, the agent closes its own, and the picture comes at full, three
  quarters or half size.
- **A picture that keeps up.** One picture at a time, the next taken when the
  last was drawn, so a slow link shows the page as it is. A press lands where
  it shows, scroll bars included, and the picture fills its room without a
  blank frame.
- **A chat that opens at its end.** A long session stays at its end while its
  pictures load; only a reader who goes up stops it following.
- **Less on screen.** A button puts the tools of the agent away and leaves
  what was said; another puts the projects and sessions away on a wide
  screen.
- **A screen lane.** `pytest -m screen` looks at the built web in a real
  browser, beside the live lanes, before each release.

## v0.5.1 (2026-11-29)

- **Told, not asked.** The API says which list changed the moment it does and
  the web reads that one again. A mark on a session, a job that just ran or a
  project made elsewhere no longer wait for a timer.
- **A schedule in words.** The list of jobs says "Monday to Friday at 09:00"
  where it showed five cron fields, in English and Spanish.
- **Binning a project takes what was only its own.** Its sessions are closed
  and its jobs deleted; its files still go to `.trash`. Renaming a project
  takes its jobs along.
- **Each selector on its own.** Whether the model and effort show as levels
  or in detail is remembered for each session and each job.

## v0.5.0 (2026-11-29)

Scheduled jobs.

- **Told to the agent.** Ask in any chat for something later or regularly
  and the agent schedules it: once at a moment, or on five cron fields in the
  time of the machine. It lists, changes and deletes jobs the same way.
- **Each run in a session of its own.** A job that is due opens a new session
  in the project it was scheduled from and tells it the prompt, held to the
  usage limits like any turn. Jobs are kept on disk; one missed while the
  service was down runs once when it is back.
- **A list in the web.** What is scheduled, when each job runs next and when
  it last ran, with a way into that session. A job is paused, resumed or
  deleted there, and given its model and effort with the selector a session
  has.
- **Marks on a session.** A dot when it holds something nobody has read, a
  question mark when it waits for an answer, a clock when a job opened it.

## v0.4.3 (2026-11-29)

- **A message between sessions is a line, not a bubble.** Sent or received,
  it folds like a tool call and opens to its whole text.
- **A live lane for the service.** Real turns against the whole API, run
  before every release: a restart, a background task that comes back, two
  sessions that message each other, a stopped turn, a file each way.

## v0.4.2 (2026-11-28)

- **Turns nobody asked for.** When a task left in the background comes back,
  the agent starts a turn of its own. It is now read as it happens and the
  chat shows it working. Before, its result waited unread and ended the next
  turn at once: a session messaged by another answered that it had said
  nothing.
- **An agent that stops is not a closed session.** If the engine ends by
  itself the turn in progress fails and the next prompt resumes the
  conversation.

## v0.4.1 (2026-11-28)

- **Sessions that talk.** A session can list the others and send one a
  message. Nobody waits: the message is read at once, or after the turn a busy
  session is in, and the answer comes back later as a message of its own. Both
  chats show the exchange, and it counts against the usage limits like any
  turn. The messaging Claude Code has of its own, which nothing here could
  see, is turned off.

## v0.4.0 (2026-11-28)

Media, both ways.

- **What the agent sees, the person sees.** An image a tool brings back, a
  screenshot above all, shows in the chat under the tool that took it. Sound
  and film play there; any other file is a link.
- **Files for the agent.** A prompt takes attachments: picked, pasted as a
  screenshot is, or dropped. The agent gets them as files of the session and
  is shown the images directly.
- **Files from the agent.** With `send_file` the agent hands over what it made
  or found: a document, an image, a sound, an archive.
- **Kept apart.** The bytes of a file never travel in the transcript: a frame
  names them by id, and they are served sandboxed to whoever is logged in.
  A file is 25 MB at most and goes when its session is closed.
- **A week that lasts.** The weekly limit is earned day by day instead of
  standing whole from the reset, and the meter shows where the line is today.

## v0.3.0 (2026-11-28)

The look, and what a day of using it asked for.

- **The film on the screen.** The colours of the poster, the name set like its
  title, and a mark of its own: a wolf, in a bow tie when there is room.
- **A phone.** The projects and sessions fold into a drawer, everything that
  hid behind a hover is there for a finger, and the page shrinks with the
  keyboard instead of sliding off the screen.
- **English and Spanish.** The screen speaks the language of the browser.
- **Projects and their sessions.** One tree: each project with its sessions
  under it, named by their first prompt, the last one touched first. A project
  is made, renamed and binned from there; a bin, so nothing is erased. Closing
  a session asks first.
- **How hard to think.** Four levels, or the model and the effort behind them,
  set inside the chat and changed between turns without losing the
  conversation.
- **Questions.** When the agent asks with choices, they are rows to pick, one
  or several, or the person's own words.

## v0.2.0 (2026-11-28)

On the server: run it on a machine at home and reach it from another one.

- **Login.** One password for one user, kept as a hash. A signed cookie that
  scripts cannot read opens every route and the stream; five wrong passwords
  close the login for a minute. `./wolf password` sets it.
- **Reaching it.** `WOLF_WEB_HOST` sets the address the web listens on, for a
  private network such as ZeroTier. It refuses to leave the machine while no
  password is set.
- **Without Docker.** `WOLF_WEB=built` builds the web on the host and lets the
  API serve it, on one port, for a user who may not run containers.
- **Sessions on disk.** A session survives a restart with its transcript, and
  its agent resumes with its memory on the next prompt. A turn the restart cut
  is ended in the transcript.
- **Updates.** `./wolf update` moves a deployment to the latest release, never
  backwards and never in the middle of a turn. `WOLF_AUTO_UPDATE=daily` does
  it every day.
- **The persona.** A session knows who it is, where it runs and how to close a
  job, and drops a line of the film when its moment comes.
- **A browser, on trial.** `WOLF_BROWSERS` names the browsers a session may
  drive through the Claude extension: the one of the server, or the one of the
  person talking to it. Each action asks for permission like any other tool.
- **Permissions.** `WOLF_PERMISSIONS=auto`, the default, lets the engine judge
  each action and ask only about the rest; `ask` puts every one in the chat.
- **Lighter and faster.** A transcript is drawn one item at a time and from
  its end, a tool result is bounded text with images named instead of carried,
  the usage is not measured on every poll, an idle session lets go of its
  engine process, and the web is a fifth of its size, compressed and cached.
- **Failures say why.** A failure of the engine reaches the web with the words
  of the CLI, and every error of the API is a `Problem`.
- **Open repository.** A security policy, issue forms, and the settings of a
  public repository applied by a script.

## v0.1.0 (2026-11-28)

The micro MVP: from a browser on the machine, talk to an agent session working
on one of its projects. It listens on localhost only and has no login.

- **Agent engine.** Claude Code sessions driven from code, on the login of the
  machine, behind a contract another engine can implement. Every tool the
  settings do not allow asks for permission first. A session speaks as
  Winston Wolfe.
- **Usage limits.** A share of the five-hour and weekly windows of the account
  that sessions may spend. It is measured before each prompt and on a timer,
  at no cost; a prompt over the limit is refused and running turns are stopped.
  Unknown usage counts as spent.
- **API.** Projects, sessions, commands and usage over HTTP, and the events of
  a session over a WebSocket that resumes where a reader left off. Every
  failure is a `Problem`, and a failure of the engine says why.
- **Web.** The sessions, a chat with each, Markdown replies, tool calls and
  permission prompts, and meters of the account beside their limits. A session
  opens on the model and effort picked, from the ones the login offers.
- **One command.** `./wolf up` starts the API as a service of the user and the
  web in a container; `down`, `status` and `logs` do the rest.
- **Conventions.** Git Flow, commit and pull request checks, one gate in CI,
  and stacked pull requests merged whole.
