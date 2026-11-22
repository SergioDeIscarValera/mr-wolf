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

## Layout

| Path | Holds |
| --- | --- |
| `src/contracts.gen.ts` | The contract types. Generated: `pnpm contracts`, never by hand |
| `src/lib/api.ts` | Every call to the API; a failure is an `ApiError` with the problem's code |
| `src/lib/transcript.ts` | Frames into what a reader sees. Pure, so it is where the rules live |
| `src/hooks/useSession.ts` | The stream of one session, resumed after the last frame when it drops |
| `src/hooks/useWorkspace.ts` | Projects, sessions and usage, refreshed on a timer and after a turn |
| `src/components/` | The screen: `Sidebar`, `Chat`, `Composer`, `TranscriptItem`, `UsageBar` |
| `src/components/ui/` | [shadcn/ui](https://ui.shadcn.com) components, owned here: `pnpm dlx shadcn add <name>` |

## Look

One palette in `src/index.css`, under the role names shadcn/ui uses
(`primary`, `muted`, `destructive`...). Components name a role, never a colour.
Icons are [Material Symbols](https://fonts.google.com/icons) through `Icon`;
text is Inter and code is JetBrains Mono. Fonts and icons ship with the app:
nothing is fetched from another host.

## Where it breaks

- A permission answered in one tab still shows its buttons in another until
  the turn ends: the stream carries no event for the answer.
- The whole transcript is drawn. A session with thousands of events gets slow.
- The Material Symbols font is the full set, about 4 MB.
- The session list refreshes every 30 seconds and when a turn starts or ends
  in the open chat; a session busy in the background can look idle for a while.

## Checks

```bash
pnpm check        # types, lint and tests
pnpm contracts    # regenerate the contract types; CI fails when they are stale
```
