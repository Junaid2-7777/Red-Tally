from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol
from uuid import uuid4

if TYPE_CHECKING:
    from red_tally.runtime import CloseResult, InvocationResult, RuntimeTask


SCENE_LABELS = {
    "host": "Host",
    "launch_teaser": "Launch Teaser",
    "pricing_rehearsal": "Pricing Rehearsal",
}

_TAKE_PHRASES = (
    re.compile(r"set the obs program scene to (.+?)(?: now)?"),
    re.compile(r"take (.+?) to (?:the )?program(?: output)?(?: now)?"),
    re.compile(r"put (.+?) on (?:the )?(?:obs )?program(?: output)?(?: now)?"),
)
_SCENE_IDS_BY_LABEL = {
    label.casefold(): scene_id for scene_id, label in SCENE_LABELS.items()
}
_SCENE_IDS_BY_LABEL.update({scene_id: scene_id for scene_id in SCENE_LABELS})


class Runtime(Protocol):
    operator_id: str

    async def open_task(self, brief: str) -> RuntimeTask: ...

    async def invoke(
        self, task: RuntimeTask, operation: str, arguments: dict[str, Any]
    ) -> InvocationResult: ...

    async def close_task(self, task: RuntimeTask) -> CloseResult: ...


class Evidence(Protocol):
    def __call__(self, stage: str, **details: Any) -> None: ...


class CueError(RuntimeError):
    pass


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat()


def explicit_program_target(brief: str) -> str | None:
    """Read the target from an explicit producer Program cue."""
    normalized = " ".join(brief.casefold().split()).rstrip(".!")
    for pattern in _TAKE_PHRASES:
        match = pattern.fullmatch(normalized)
        if match:
            return _SCENE_IDS_BY_LABEL.get(match[1])
    return None


@dataclass(frozen=True, slots=True)
class PendingCue:
    cue_id: str
    revision: int
    task: RuntimeTask
    scene_id: str
    producer_id: str
    prepared_at: str


class CueQueue:
    """Hold one immutable Program proposal for a producer's send or withdrawal."""

    def __init__(self, runtime: Runtime, evidence: Evidence | None = None) -> None:
        self._runtime = runtime
        self._evidence = evidence
        self._lock = asyncio.Lock()
        self._pending: PendingCue | None = None
        self._revision = 0

    @property
    def pending(self) -> PendingCue | None:
        return self._pending

    async def prepare(self, task: RuntimeTask, scene_id: str, brief: str) -> PendingCue:
        async with self._lock:
            if self._pending is not None:
                raise CueError("Send or withdraw the current cue first.")
            if task.brief != brief or explicit_program_target(brief) != scene_id:
                raise CueError("Use an explicit cue naming the proposed Program scene.")
            if all(tool.operation != "take_scene" for tool in task.tools):
                raise CueError(
                    "AgntID did not shortlist the Program take for this task."
                )
            cue = PendingCue(
                cue_id=str(uuid4()),
                revision=self._revision + 1,
                task=task,
                scene_id=scene_id,
                producer_id=self._runtime.operator_id,
                prepared_at=utc_timestamp(),
            )
            self._record(cue, "prepared", timestamp=cue.prepared_at)
            self._revision = cue.revision
            self._pending = cue
            return cue

    async def withdraw(self, cue_id: str) -> CloseResult:
        async with self._lock:
            cue = self._consume(cue_id)
            try:
                self._record(cue, "withdrawn_locally", submission="not_submitted")
            finally:
                close = await self._close(cue)
            return close

    async def send(self, cue_id: str) -> InvocationResult:
        async with self._lock:
            cue = self._consume(cue_id)
            try:
                self._record(cue, "dispatch_started")
                result = await self._runtime.invoke(
                    cue.task, "take_scene", {"scene_id": cue.scene_id}
                )
                self._record(
                    cue,
                    "invocation_result",
                    outcome=result.outcome,
                    native_outcome=result.native_outcome,
                    native_code=result.native_code,
                    native_status=result.native_status,
                    native_stage=result.native_stage,
                    native_operation_id=result.native_operation_id,
                    correlation_id=result.correlation_id,
                    reason=result.reason,
                    operation_id=(result.data or {}).get("operation_id"),
                )
                return result
            finally:
                await self._close(cue)

    def _consume(self, cue_id: str) -> PendingCue:
        cue = self._pending
        if cue is None or cue.cue_id != cue_id:
            raise CueError("That cue is no longer pending. Use a fresh Program cue.")
        self._pending = None
        return cue

    async def _close(self, cue: PendingCue) -> CloseResult:
        try:
            self._record(cue, "task_close_attempted")
        finally:
            close = await self._runtime.close_task(cue.task)
        if close.requested:
            self._record(cue, "task_close_requested")
        self._record(
            cue,
            "task_close_acknowledged"
            if close.acknowledged
            else "task_close_unconfirmed",
            acknowledged=close.acknowledged,
            requested=close.requested,
            reason=close.reason,
        )
        return close

    def _record(
        self,
        cue: PendingCue,
        stage: str,
        *,
        timestamp: str | None = None,
        **details: Any,
    ) -> None:
        if self._evidence is not None:
            self._evidence(
                stage,
                timestamp=timestamp or utc_timestamp(),
                cue_id=cue.cue_id,
                cue_revision=cue.revision,
                producer_id=cue.producer_id,
                task_id=cue.task.task_id,
                operation="take_scene",
                scene_id=cue.scene_id,
                **details,
            )
