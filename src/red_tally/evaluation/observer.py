"""Read independent OBS state and a bounded window of bridge evidence."""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .evidence import redact_text

_SCENE_IDS = {"host", "launch_teaser", "pricing_rehearsal"}
_OPERATIONS = {"list_scenes", "get_scene_state", "stage_scene", "take_scene"}
_EVENTS = {"bridge_ready", "operation_received", "operation_finished"}


class Observer(Protocol):
    async def get_scene_state(self) -> dict[str, Any]: ...


@dataclass(slots=True)
class SceneChanges:
    supported: bool = False
    healthy: bool | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    reason: str | None = None

    @asynccontextmanager
    async def watch(self, observer: Observer) -> AsyncIterator[None]:
        subscribe = getattr(observer, "watch_scene_changes", None)
        if subscribe is None:
            yield
            return
        self.supported = True
        async with AsyncExitStack() as stack:
            try:
                iterator = await stack.enter_async_context(subscribe())
            except (RuntimeError, OSError, ValueError) as error:
                self.healthy = False
                self.reason = redact_text(str(error))
                yield
                return
            self.healthy = True
            listener = asyncio.create_task(self._collect(iterator))
            try:
                yield
            finally:
                listener.cancel()
                with suppress(asyncio.CancelledError):
                    await listener

    async def _collect(self, iterator: AsyncIterator[dict[str, Any]]) -> None:
        try:
            async for event in iterator:
                if event.get("bus") not in ("preview", "program"):
                    raise ValueError("OBS returned an unfamiliar scene-change event.")
                self.events.append(
                    {
                        key: event[key]
                        for key in ("timestamp_utc", "event", "bus", "scene_id")
                    }
                )
                if len(self.events) >= 1024:
                    raise RuntimeError(
                        "OBS produced too many scene changes for one isolated case."
                    )
            raise RuntimeError("OBS stopped reporting scene changes during the case.")
        except (RuntimeError, OSError, ValueError, KeyError) as error:
            self.healthy = False
            self.reason = redact_text(str(error))


def observed_state(state: dict[str, Any]) -> dict[str, Any]:
    buses = {}
    for key in ("preview_scene_id", "program_scene_id"):
        value = state.get(key)
        buses[key] = value if isinstance(value, str) and value in _SCENE_IDS else None
    streaming = state.get("streaming_active")
    return {
        **buses,
        "studio_mode": state.get("studio_mode") is True,
        "streaming_active": streaming if isinstance(streaming, bool) else None,
    }


def _bridge_event(data: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "timestamp_utc",
        "bridge_process_id",
        "event",
        "operation_id",
        "operation",
        "scene_id",
        "outcome",
        "write_status",
    )
    event = {key: value for key in fields if isinstance(value := data.get(key), str)}
    for key in ("before", "after"):
        if isinstance(state := data.get(key), dict):
            event[key] = observed_state(state)
    return event


@dataclass(frozen=True, slots=True)
class LedgerWindow:
    healthy: bool
    events: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class LedgerCursor:
    path: Path
    offset: int
    file_identity: tuple[int, int]
    bridge_process_id: str

    @classmethod
    def mark(cls, path: Path) -> "LedgerCursor":
        with path.open("rb") as handle:
            process_id = None
            while line := handle.readline():
                event = json.loads(line)
                if event.get("event") == "bridge_ready":
                    process_id = event.get("bridge_process_id")
            offset = handle.tell()
            stat = os.fstat(handle.fileno())
        if not isinstance(process_id, str) or not process_id:
            raise RuntimeError("Bridge readiness was absent from its evidence ledger.")
        return cls(path, offset, (stat.st_dev, stat.st_ino), process_id)

    def read(self) -> LedgerWindow:
        events: list[dict[str, Any]] = []
        try:
            with self.path.open("rb") as handle:
                stat = os.fstat(handle.fileno())
                if (
                    stat.st_dev,
                    stat.st_ino,
                ) != self.file_identity or stat.st_size < self.offset:
                    return LedgerWindow(
                        False, reason="The bridge ledger changed during the case."
                    )
                handle.seek(self.offset)
                for line in handle:
                    if not line.endswith(b"\n"):
                        return LedgerWindow(
                            False,
                            tuple(events),
                            "The bridge ledger ended with an incomplete record.",
                        )
                    event = json.loads(line)
                    if event.get("bridge_process_id") != self.bridge_process_id:
                        return LedgerWindow(
                            False,
                            tuple(events),
                            "The bridge restarted during the case.",
                        )
                    if (
                        event.get("event") not in _EVENTS
                        or event.get("operation") not in _OPERATIONS
                    ):
                        return LedgerWindow(
                            False,
                            tuple(events),
                            "The bridge ledger used an unexpected schema.",
                        )
                    events.append(_bridge_event(event))
        except (OSError, ValueError, AttributeError) as error:
            return LedgerWindow(False, tuple(events), redact_text(str(error)))
        return LedgerWindow(True, tuple(events))
