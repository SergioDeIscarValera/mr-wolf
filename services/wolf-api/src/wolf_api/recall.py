"""What a session brought back needs to know of its transcript, without holding it."""

from collections.abc import Iterable

from wolf_api.saying import gist
from wolf_contracts.api import Frame, Rewound, SaidKind
from wolf_contracts.engine import (
    MediaShared,
    Prompt,
    PromptTaken,
    SessionStarted,
    TaskFinished,
    TaskStarted,
    ToolResult,
    TurnFinished,
)


class Recalled:
    """Taken from its frames in one pass, each let go as soon as it is looked at."""

    def __init__(self, frames: Iterable[Frame]) -> None:
        self.count = 0
        # What each media is as its JSON, which takes less than the object, by its id.
        self.media: dict[str, str] = {}
        self.first_prompt: str | None = None
        self.last: tuple[SaidKind, str] | None = None
        # The engine session the conversation goes on in: the last one started, or the one of a
        # version brought back after it.
        self.resumes: str | None = None
        self.rewound: list[Rewound] = []
        # Whether a turn never ended, and the prompts that waited behind it.
        self.running = False
        self.queued: set[str] = set()
        # What its last engine left running, each as it was described, by its id.
        self.tasks: dict[str, str] = {}
        # When it was last told that a restart cut its work, in seconds since 1970.
        self.told_at = 0.0
        for frame in frames:
            self.count += 1
            self._add(frame)

    def _add(self, frame: Frame) -> None:
        event = frame.event
        self.last = gist(event) or self.last
        if isinstance(event, Prompt | ToolResult | MediaShared):
            self.media |= {media.id: media.model_dump_json() for media in event.media if media.id}
        match event:
            case Prompt(text=text, queued=queued, id=prompt, restart=restart):
                if restart:
                    self.told_at = frame.at or 0.0
                if self.first_prompt is None:
                    self.first_prompt = text
                if queued:
                    self.queued.add(prompt)
                else:
                    self.running = True
            case PromptTaken(prompt_id=taken):
                self.running = True
                self.queued.discard(taken)
            case TurnFinished(dropped=dropped):
                self.running = False
                self.queued.difference_update(dropped)
            case SessionStarted(session_id=started):
                self.resumes = started
                # Tasks end with the engine that ran them, and this is another one.
                self.tasks.clear()
            case TaskStarted(task_id=task, description=description):
                self.tasks[task] = description
            case TaskFinished(task_id=task):
                self.tasks.pop(task, None)
            case Rewound(restored=restored, resumes=resumes):
                self.rewound.append(event)
                if restored is not None and resumes is not None:
                    self.resumes = resumes
