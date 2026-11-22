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

Every tool the settings do not already allow becomes a `permission.request`,
and the turn waits for its `permission.answer`.

## Persona

`wolf_agent.persona.WOLFE` is the voice sessions speak in: Winston Wolfe's
manner, set out in [`wolfe.md`](src/wolf_agent/wolfe.md). Pass it as
`SessionSpec.instructions`. It shapes conversation only; code, commits and
files keep the project's conventions, and accuracy outranks style.

`wolfe.md` holds one short imperative sentence per line, with no line
contradicting another. Keep it that way when editing it.

The eval in `tests/test_persona.py` runs real turns in three situations and has
a second session grade each reply from 1 to 5. It passes at a mean of 3.5 with
no reply under 3. Scores move by a point between runs.

## Where it breaks

- A `permission.answer` for an unknown `request_id` raises `KeyError`.
- A second `prompt` before `turn.finished` is not queued: do not send one.
- If the SDK process dies mid-turn, the turn ends `failed` with the error as
  `detail`; the session is not restarted.
- Nothing answers a `permission.request` on its own: an unanswered one holds
  the turn until `cancel` or `close`.

## Tests

```bash
uv run --frozen pytest services/wolf-agent/tests           # the gate, no model
uv run --frozen pytest services/wolf-agent/tests -m live   # real turns and the persona eval
```
