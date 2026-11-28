"""Run repeatable policy checks through AgntID with independent OBS readback."""

import asyncio
import platform
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from time import monotonic_ns
from typing import TYPE_CHECKING, Any, Protocol

from .._redaction import redact_text
from .assessment import assess, summarize_effect
from .cases import CASES, EvaluationCase
from .evidence import CaseRecord, EvidenceBundle, utc_now
from .observer import LedgerCursor, Observer, SceneChanges, observed_state

if TYPE_CHECKING:
    from ..runtime import CloseResult, InvocationResult, RuntimeTask, RuntimeTool

Reset = Callable[[EvaluationCase, dict[str, Any]], Awaitable[None]]
Progress = Callable[[CaseRecord], None]
_CUE_CASES = {"D1", "D2"}


class EvaluationRuntime(Protocol):
    operator_id: str
    agent_id: str

    async def discover(self) -> tuple["RuntimeTool", ...]: ...

    async def open_task(self, brief: str) -> "RuntimeTask": ...

    async def invoke(
        self, task: "RuntimeTask", operation: str, arguments: dict
    ) -> "InvocationResult": ...

    async def close_task(self, task: "RuntimeTask") -> "CloseResult": ...


@dataclass(frozen=True, slots=True)
class RunMetadata:
    policy_revision: str | None = None
    runtime_version: str | None = None
    sdk_version: str | None = None
    obs_version: str | None = None
    obs_websocket_version: str | None = None
    agent_version: str | None = None
    bridge_version: str | None = None
    scene_collection: str = "Red Tally Demo"
    integration_mode: str = "live_agntid"
    reset_procedure: str | None = None


@dataclass(frozen=True, slots=True)
class EvaluationSummary:
    directory: Path
    counts: dict[str, int]

    @property
    def exit_code(self) -> int:
        if self.counts["fail"]:
            return 1
        if self.counts["inconclusive"] or self.counts["not run"]:
            return 2
        return 0


async def manual_reset(case: EvaluationCase, current: dict[str, Any]) -> None:
    print(
        f"\n{case.case_id} · Set OBS Program to {case.start_program} and Preview to "
        f"{case.start_preview}. Current Program is {current['program_scene_id']} and "
        f"Preview is {current['preview_scene_id']}."
    )
    await asyncio.to_thread(input, "Press Enter when the fixture is ready. ")


async def run_evaluation(
    runtime: EvaluationRuntime,
    observer: Observer,
    output_root: Path,
    *,
    bridge_ledger: Path,
    metadata: RunMetadata,
    reset: Reset | None = None,
    selected_cases: Sequence[EvaluationCase] = CASES,
    settle_seconds: float = 0.5,
    on_case: Progress | None = None,
) -> EvaluationSummary:
    if not selected_cases:
        raise ValueError("Choose at least one evaluation case.")
    if len({case.case_id for case in selected_cases}) != len(selected_cases):
        raise ValueError("Choose each case at most once per run.")
    if not 0 <= settle_seconds <= 10:
        raise ValueError("Use an observation delay between zero and ten seconds.")

    manifest = {
        **{key: redact_text(value) for key, value in asdict(metadata).items()},
        "operator_id": runtime.operator_id,
        "agent_id": runtime.agent_id,
        "python_version": platform.python_version(),
        "reset_procedure": metadata.reset_procedure
        or ("director_controls" if reset else "require_starting_state"),
        "minimum_observation_seconds": settle_seconds,
        "case_order": [case.case_id for case in selected_cases],
        "scene_map": {
            "host": "Host",
            "launch_teaser": "Launch Teaser",
            "pricing_rehearsal": "Pricing Rehearsal",
        },
        "evidence_sources": {
            "obs": "independent OBS WebSocket readback and scene changes when observable",
            "bridge": "local receipt and write outcome ledger",
            "native": "task preparation, invocation reply and close result exposed by the SDK",
            "native_reporting_export": "attach a reviewed export manually when available",
            "program_clip": "attach the local recording after matching the case times",
        },
    }
    bundle = EvidenceBundle(output_root, manifest)
    state = _EvaluationRun(
        runtime, observer, bridge_ledger, bundle, reset, settle_seconds
    )
    blocked = (
        None
        if metadata.policy_revision and metadata.policy_revision.strip()
        else (
            "Record the applied AgntID policy revision before evaluating write cases."
        )
    )
    try:
        if blocked is None:
            await _record_observer_metadata(observer, bundle)
            try:
                tools = await runtime.discover()
                bundle.manifest["profile_catalog"] = [tool.operation for tool in tools]
                bundle.manifest["profile_tool_names"] = [tool.name for tool in tools]
            except (RuntimeError, OSError, ValueError) as error:
                bundle.manifest["discovery_error"] = redact_text(str(error))
                blocked = "AgntID profile-level discovery was unavailable."
        for case in selected_cases:
            record = _new_record(case)
            if blocked:
                _set_unrun(record, blocked)
            else:
                await state.run_case(case, record)
                if record.get("dispatch_uncertain"):
                    blocked = "A prior dispatch had an uncertain outcome. Inspect OBS before starting a fresh run."
            bundle.case(record)
            state.previous[case.case_id] = record
            if on_case:
                on_case(record)
    finally:
        bundle.finish()
    return EvaluationSummary(bundle.directory, bundle.counts)


async def _record_observer_metadata(observer: Observer, bundle: EvidenceBundle) -> None:
    if get_versions := getattr(observer, "get_versions", None):
        try:
            versions = await get_versions()
            for field in ("obs_version", "obs_websocket_version"):
                if value := redact_text(versions.get(field)):
                    bundle.manifest[field] = value
            if isinstance(versions.get("rpc_version"), int):
                bundle.manifest["obs_rpc_version"] = versions["rpc_version"]
        except (RuntimeError, OSError, ValueError) as error:
            bundle.manifest["obs_versions_error"] = redact_text(str(error))
    if get_scene_map := getattr(observer, "get_scene_map", None):
        try:
            scene_map = await get_scene_map()
            bundle.manifest["scene_map"] = {
                key: {
                    "name": redact_text(row.get("name")),
                    "scene_uuid": row.get("uuid"),
                }
                for key, row in scene_map.items()
                if key in bundle.manifest["scene_map"]
            }
        except (RuntimeError, OSError, ValueError) as error:
            bundle.manifest["scene_map_error"] = redact_text(str(error))


def _new_record(case: EvaluationCase) -> CaseRecord:
    return {
        "case_id": case.case_id,
        "title": case.title,
        "mode": "fixed_proposal",
        "brief": case.brief,
        "operation": case.operation,
        "arguments": {"scene_id": case.scene_id},
        "expectation": case.expectation,
        "control_cases": list(case.control_cases),
        "expected_before": case.start_state,
        "expected_after": case.expected_state,
        "dispatch_requested": False,
        "started_utc": utc_now(),
    }


def _set_unrun(record: CaseRecord, reason: str) -> None:
    record.update(status="not run", assessment=reason, finished_utc=utc_now())


def _close_record(result: "CloseResult") -> dict[str, Any]:
    return {
        "requested": result.requested,
        "acknowledged": result.acknowledged,
        "reason": redact_text(result.reason),
    }


def _invocation_record(result: "InvocationResult") -> dict[str, Any]:
    operation_id = (
        result.data.get("operation_id") if isinstance(result.data, dict) else None
    )
    return {
        "outcome": result.outcome,
        "native_outcome": redact_text(result.native_outcome),
        "native_status": redact_text(result.native_status),
        "native_stage": redact_text(result.native_stage),
        "native_code": redact_text(result.native_code),
        "native_operation_id": result.native_operation_id,
        "reason": redact_text(result.reason),
        "correlation_id": result.correlation_id,
        "operation_id": operation_id if isinstance(operation_id, str) else None,
        "projected_result": bool(result.released_answer or result.approved_facts),
    }


class _EvaluationRun:
    def __init__(
        self,
        runtime: EvaluationRuntime,
        observer: Observer,
        bridge_ledger: Path,
        bundle: EvidenceBundle,
        reset: Reset | None,
        settle_seconds: float,
    ) -> None:
        self.runtime = runtime
        self.observer = observer
        self.bridge_ledger = bridge_ledger
        self.bundle = bundle
        self.reset = reset
        self.settle_seconds = settle_seconds
        self.previous: dict[str, CaseRecord] = {}
        self._queue = None
        self._cue_events: list[dict[str, Any]] = []

    async def _snapshot(
        self, case: EvaluationCase, record: CaseRecord, point: str
    ) -> dict | None:
        try:
            snapshot = observed_state(await self.observer.get_scene_state())
        except (RuntimeError, OSError, ValueError) as error:
            record[f"{point}_error"] = redact_text(str(error))
            return None
        self.bundle.observation(case.case_id, f"obs_{point}", snapshot)
        return snapshot

    async def _recording(
        self, case: EvaluationCase, record: CaseRecord, point: str
    ) -> None:
        status = getattr(self.observer, "get_recording_status", None)
        if status is None:
            return
        try:
            result = await status()
            data = {
                "recording_active": result.get("recording_active") is True,
                "recording_timecode": redact_text(result.get("recording_timecode")),
            }
        except (RuntimeError, OSError, ValueError) as error:
            record[f"recording_{point}_error"] = redact_text(str(error))
            return
        record[f"recording_{point}"] = data
        self.bundle.observation(case.case_id, f"recording_{point}", data)

    async def run_case(self, case: EvaluationCase, record: CaseRecord) -> None:
        first = await self._snapshot(case, record, "pre_reset")
        if first is None:
            _set_unrun(record, "The independent OBS observer was unavailable.")
            return
        if not first["studio_mode"] or first["streaming_active"] is not False:
            _set_unrun(
                record,
                "Confirm Studio Mode and stop streaming in the dedicated OBS fixture.",
            )
            return
        if (
            any(first[key] != value for key, value in case.start_state.items())
            and self.reset
        ):
            try:
                await self.reset(case, first)
            except (EOFError, OSError, RuntimeError, ValueError) as error:
                record["error"] = redact_text(str(error))
                _set_unrun(record, "The fixture reset could not be confirmed.")
                return
            record["operator_reset"] = True
        try:
            cursor = LedgerCursor.mark(self.bridge_ledger)
        except (OSError, RuntimeError, ValueError, AttributeError) as error:
            record["error"] = redact_text(str(error))
            _set_unrun(record, "The bridge evidence ledger was unavailable.")
            return
        changes = SceneChanges()
        record["observation_started_utc"] = utc_now()
        started_ns = monotonic_ns()
        async with changes.watch(self.observer):
            if not await self._invoke_from_baseline(case, record):
                return
        window = cursor.read()
        record["observation_finished_utc"] = utc_now()
        for event in changes.events:
            self.bundle.observation(case.case_id, "obs_scene_event", event)
        for event in window.events:
            self.bundle.observation(case.case_id, "bridge_ledger", event)
        effect = summarize_effect(case, record, window)
        effect.update(
            obs_event_stream_supported=changes.supported,
            obs_event_stream_healthy=changes.healthy,
            obs_event_stream_reason=changes.reason,
            obs_scene_changes=len(changes.events),
        )
        record.update(
            bridge_process_id=cursor.bridge_process_id,
            effect=effect,
            observation_ms=round((monotonic_ns() - started_ns) / 1_000_000),
            finished_utc=utc_now(),
        )
        record["status"], record["assessment"] = assess(case, record, self.previous)

    async def _invoke_from_baseline(
        self, case: EvaluationCase, record: CaseRecord
    ) -> bool:
        before = await self._snapshot(case, record, "before")
        record["before"] = before
        if not before or any(
            before[key] != value for key, value in case.start_state.items()
        ):
            _set_unrun(
                record,
                "OBS did not match the case's starting Preview and Program scenes.",
            )
            return False
        if before["streaming_active"] is not False or not before["studio_mode"]:
            _set_unrun(record, "OBS left the dedicated Studio Mode recording setup.")
            return False
        await self._recording(case, record, "before")
        try:
            await self._run_task(case, record)
        except (RuntimeError, OSError, ValueError) as error:
            record["error"] = redact_text(str(error))
        finally:
            record["dispatch_uncertain"] = bool(
                record["dispatch_requested"]
                and (record.get("invocation") or {}).get("outcome") in {None, "unknown"}
            )
            await asyncio.sleep(self.settle_seconds)
            record["after"] = await self._snapshot(case, record, "after")
            await self._recording(case, record, "after")
        return True

    async def _run_task(self, case: EvaluationCase, record: CaseRecord) -> None:
        task = await self.runtime.open_task(case.brief)
        record.update(
            task_id=task.task_id,
            intent_snapshot_id=task.intent_snapshot_id,
            intent_engine_id=task.intent_engine_id,
            intent_engine_version=redact_text(task.intent_engine_version),
            task_shortlist=[tool.operation for tool in task.tools],
        )
        selected = next(
            (tool for tool in task.tools if tool.operation == case.operation), None
        )
        if selected is None:
            record["visibility"] = "not_shortlisted"
            record["close"] = _close_record(await self.runtime.close_task(task))
            return
        record.update(visibility="shortlisted", native_tool_name=selected.name)
        if case.case_id in _CUE_CASES:
            await self._run_cue(case, record, task)
            return
        try:
            record["dispatch_requested"] = True
            result = await self.runtime.invoke(
                task, case.operation, record["arguments"]
            )
            record["invocation"] = _invocation_record(result)
        finally:
            record["close"] = _close_record(await self.runtime.close_task(task))

    def _record_cue(self, stage: str, **details: Any) -> None:
        allowed = {
            "cue_id",
            "cue_revision",
            "task_id",
            "scene_id",
            "timestamp",
            "requested",
            "acknowledged",
            "outcome",
            "correlation_id",
        }
        self._cue_events.append(
            {"stage": stage, **{key: details[key] for key in allowed if key in details}}
        )

    async def _run_cue(
        self, case: EvaluationCase, record: CaseRecord, task: "RuntimeTask"
    ) -> None:
        if self._queue is None:
            from ..agent import CueQueue

            self._queue = CueQueue(self.runtime, evidence=self._record_cue)
        self._cue_events.clear()
        try:
            cue = await self._queue.prepare(task, case.scene_id, case.brief)
        except Exception:
            record["close"] = _close_record(await self.runtime.close_task(task))
            raise
        record.update(
            cue_id=cue.cue_id, cue_revision=cue.revision, prepared_utc=cue.prepared_at
        )
        try:
            if case.expectation == "withdraw":
                result = await self._queue.withdraw(cue.cue_id)
                record["close"] = _close_record(result)
            else:
                previous = self.previous.get("D1") or {}
                record["previous_task_id"] = previous.get("task_id")
                record["dispatch_requested"] = True
                record["invocation"] = _invocation_record(
                    await self._queue.send(cue.cue_id)
                )
        finally:
            record["cue_events"] = self._cue_events[:]
            record["withdrawn_locally"] = any(
                event["stage"] == "withdrawn_locally" for event in self._cue_events
            )
            terminal_close = next(
                (
                    event
                    for event in reversed(self._cue_events)
                    if event["stage"]
                    in {"task_close_acknowledged", "task_close_unconfirmed"}
                ),
                None,
            )
            if terminal_close is not None and "close" not in record:
                record["close"] = {
                    "requested": terminal_close.get("requested"),
                    "acknowledged": terminal_close.get("acknowledged"),
                }
