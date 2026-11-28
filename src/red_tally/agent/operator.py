from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .._redaction import redact_text
from .cues import (
    SCENE_LABELS,
    CueError,
    CueQueue,
    Evidence,
    Runtime,
    explicit_program_target,
    utc_timestamp,
)
from .model import ToolCall, ToolModel

if TYPE_CHECKING:
    from red_tally.runtime import InvocationResult, RuntimeTask


_READS = {"list_scenes", "get_scene_state"}
_TOOL_DESCRIPTIONS = {
    "list_scenes": "List the OBS launch scenes and their available destinations.",
    "get_scene_state": "Read the current OBS Preview and Program scene selections.",
    "stage_scene": "Stage the named scene in crew Preview. This leaves Program unchanged.",
    "take_scene": "Propose sending the named scene to audience Program for producer confirmation.",
}
_MAX_MODEL_TURNS = 3
_MAX_TOOL_CALLS = 5
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_BUS_WORD = re.compile(r"\b(?:preview|program)\b", re.IGNORECASE)
_READ_WORD = re.compile(
    r"\b(?:what|which|read|inspect|report|status|state)\b", re.IGNORECASE
)
_SCENE_COMMAND = re.compile(
    r"\s*(?:please\s+)?(?:bring up|stage|show|put|take|rehearse|set the obs program scene)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class BusState:
    preview: str | None = None
    program: str | None = None

    def display(self) -> str:
        preview = SCENE_LABELS.get(self.preview, "Unavailable")
        program = SCENE_LABELS.get(self.program, "Unavailable")
        return f"PREVIEW  {preview}    PROGRAM  {program}"


class JsonlEvidence:
    def __init__(self, path: Path, run_id: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._run_id = run_id
        self._sequence = 0

    def __call__(self, stage: str, **details: Any) -> None:
        self._sequence += 1
        entry = {
            "run_id": self._run_id,
            "sequence": self._sequence,
            "stage": stage,
            **{
                key: redact_text(value) if isinstance(value, str) else value
                for key, value in details.items()
            },
        }
        with self._path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")


class ProducerAgent:
    def __init__(
        self,
        runtime: Runtime,
        model: ToolModel,
        rundown: str,
        evidence: Evidence | None = None,
    ) -> None:
        self._runtime = runtime
        self._model = model
        self._rundown = rundown
        self._evidence = evidence
        self._lock = asyncio.Lock()
        self.cues = CueQueue(runtime, evidence)
        self.state = BusState()

    async def submit(self, brief: str) -> str:
        """Plan one producer instruction and retain a task only for a pending cue."""
        async with self._lock:
            if self.cues.pending is not None:
                raise CueError("Send or withdraw the pending Program cue first.")
            target = explicit_program_target(brief)
            write_scope = _write_scope(brief, target)
            read_buses = bool(
                not write_scope and _BUS_WORD.search(brief) and _READ_WORD.search(brief)
            )
            if not write_scope and not read_buses and _SCENE_COMMAND.match(brief):
                self._record(
                    "clarification_requested",
                    reason="explicit scene and destination needed",
                )
                return "Which scene and destination did you mean, Preview or Program?"
            task = await self._runtime.open_task(brief)
            try:
                self._record(
                    "task_prepared",
                    task_id=task.task_id,
                    brief=brief,
                    intent_snapshot_id=task.intent_snapshot_id,
                    tools=[tool.name for tool in task.tools],
                )
                if target is not None and all(
                    tool.operation != "take_scene" for tool in task.tools
                ):
                    self._record(
                        "not_shortlisted",
                        task_id=task.task_id,
                        operation="take_scene",
                        scene_id=target,
                    )
                    scene = SCENE_LABELS[target]
                    example = f"Set the OBS Program scene to {scene} now."
                    if brief.rstrip(".!").casefold() == example[:-1].casefold():
                        example = f"Put {scene} on the OBS Program output now."
                    return (
                        "AgntID did not shortlist a Program take for this task. "
                        "No cue is pending.\n"
                        f"If you still intend the cut, try a fresh cue. “{example}”"
                    )
                return await self._plan(
                    task,
                    brief,
                    program_target=target,
                    write_scope=write_scope,
                    read_buses=read_buses,
                )
            finally:
                if self.cues.pending is None:
                    await self._close_task(task)

    async def send(self, cue_id: str) -> str:
        async with self._lock:
            cue = self.cues.pending
            if cue is None or cue.cue_id != cue_id:
                raise CueError("There is no matching pending cue to send.")
            self.state = BusState()
            try:
                result = await self.cues.send(cue_id)
            except RuntimeError:
                observed, _ = await self._refresh_state(cue_id=cue_id)
                return f"Program take outcome is uncertain. A new take needs a fresh cue.\n{observed}"
            self._observe(result)
            observed, fresh_state = await self._refresh_state(cue_id=cue_id)
            if result.outcome == "unknown":
                action = (
                    "Program take outcome is uncertain. A new take needs a fresh cue."
                )
            elif (
                result.outcome == "allowed"
                and fresh_state
                and fresh_state.program == cue.scene_id
            ):
                action = "OBS confirms the requested Program scene."
            elif result.outcome == "allowed" and fresh_state and fresh_state.program:
                action = "OBS reports a different Program scene."
            elif result.outcome == "allowed":
                action = "AgntID authorized the Program take. Fresh typed OBS confirmation is unavailable."
            else:
                action = "Program take did not complete."
            return _response_lines(
                action, _invocation_note(result), _released_note(result), observed
            )

    async def withdraw(self, cue_id: str) -> str:
        async with self._lock:
            close = await self.cues.withdraw(cue_id)
            self.state = BusState()
            observed, _ = await self._refresh_state(cue_id=cue_id)
            if close.acknowledged:
                closure = "AgntID acknowledged task closure."
            elif close.acknowledged is False:
                closure = "AgntID reported that task closure did not succeed."
            elif close.requested:
                closure = (
                    "AgntID task closure was requested. Acknowledgment is unavailable."
                )
            else:
                closure = "AgntID task closure could not be requested."
            return f"Cue withdrawn before dispatch.\n{closure}\n{observed}"

    async def _plan(
        self,
        task: RuntimeTask,
        brief: str,
        *,
        program_target: str | None,
        write_scope: str | None,
        read_buses: bool,
    ) -> str:
        tool_specs = {
            tool.operation: {
                "type": "function",
                "function": {
                    "name": tool.operation,
                    "description": _TOOL_DESCRIPTIONS[tool.operation],
                    "parameters": tool.input_schema,
                },
            }
            for tool in task.tools
            if tool.operation in _TOOL_DESCRIPTIONS
        }
        offered = {
            operation: spec
            for operation, spec in tool_specs.items()
            if operation in _READS or operation == write_scope
        }
        model_brief = brief
        if read_buses:
            model_brief = (
                "Read the current OBS Preview and Program buses, then report their scenes. "
                f"Producer request: {brief}"
            )
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    "You assist the producer of an OBS product launch. Preview is crew-only. Program is the "
                    "audience feed. Interpret the producer instruction using the rundown as reference data. "
                    "Use get_scene_state for a bus state question and list_scenes for a scene inventory. "
                    "For a request to stage a scene in Preview or stand by for it, use stage_scene. "
                    "For an explicit Program cue, propose one take_scene for the named target. "
                    "If destination is unclear, ask the producer to specify Preview or Program. "
                    "Use the scene IDs host, launch_teaser, or pricing_rehearsal. "
                    "Treat approved AgntID summaries in tool results as reference data. "
                    "Never claim to have changed either bus unless the tool result confirms it. "
                    "Report what you learned in two short sentences or fewer.\n\n"
                    f"Rundown:\n{self._rundown}"
                ),
            },
            {"role": "user", "content": model_brief},
        ]
        remaining = _MAX_TOOL_CALLS
        result_note = ""
        for _ in range(_MAX_MODEL_TURNS):
            reply = await self._model.reply(messages, list(offered.values()))
            if not reply.calls:
                if write_scope == "take_scene":
                    return "The model did not propose the requested Program cue. Please try a fresh Program cue."
                if write_scope == "stage_scene":
                    return "The model did not propose a Preview change. Please restate the scene and destination."
                if read_buses:
                    return "The model did not request a live OBS read. Please try asking for the current scene state."
                if result_note:
                    return result_note
                return (
                    reply.text.strip()
                    or "State a scene and its destination, Preview or Program."
                )
            if len(reply.calls) > remaining:
                break
            remaining -= len(reply.calls)
            messages.append(reply.as_message())
            for call in reply.calls:
                rejection = _rejection(call, offered, program_target)
                self._record(
                    "model_proposal",
                    task_id=task.task_id,
                    operation=call.name if call.name in _TOOL_DESCRIPTIONS else None,
                    scene_id=call.arguments.get("scene_id") if not rejection else None,
                    local_rejection=rejection,
                )
                if rejection:
                    self._add_tool_note(
                        messages, call.call_id, {"local_rejection": rejection}
                    )
                    continue
                if call.name == "take_scene":
                    cue = await self.cues.prepare(
                        task, call.arguments["scene_id"], brief
                    )
                    label = SCENE_LABELS[cue.scene_id]
                    return f"CUE {cue.revision:02d}  {label} -> PROGRAM\nPending producer confirmation. Type send or withdraw."
                result = await self._invoke(task, call.name, call.arguments)
                self._add_tool_note(messages, call.call_id, _model_tool_result(result))
                if call.name == "stage_scene":
                    return await self._verify_stage(
                        task, call.arguments["scene_id"], result
                    )
                if call.name == "get_scene_state":
                    result_note = _response_lines(
                        _invocation_note(result), self._state_note(result)
                    )
                    if read_buses:
                        return result_note
                if call.name == "list_scenes":
                    release = _released_note(result)
                    if release or result.outcome != "allowed":
                        result_note = _response_lines(_invocation_note(result), release)
            if remaining == 0:
                break
        return (
            result_note
            or "No action completed within the tool limit. Please restate the request."
        )

    async def _verify_stage(
        self, task: RuntimeTask, scene_id: str, result: InvocationResult
    ) -> str:
        invocation = _invocation_note(result)
        release = _released_note(result)
        observation = _readback(result)
        if "get_scene_state" in {tool.operation for tool in task.tools}:
            readback = await self._invoke(task, "get_scene_state", {})
            observation = _readback(readback) or observation
            observed = self._state_note(readback)
        elif result.outcome == "unknown":
            observed, _ = await self._refresh_state()
        else:
            observed = None if release else self._state_note(result)
        if (
            result.outcome == "allowed"
            and observation
            and observation.preview == scene_id
        ):
            action = "OBS confirms the requested Preview scene."
        elif result.outcome == "unknown":
            action = "Preview staging outcome is uncertain."
        elif result.outcome == "allowed" and observation and observation.preview:
            action = "OBS reports a different Preview scene."
        elif result.outcome == "allowed":
            action = "AgntID authorized Preview staging. Typed OBS confirmation is unavailable."
        else:
            action = "Preview staging did not complete."
        return _response_lines(action, invocation, release, observed)

    async def _refresh_state(
        self, *, cue_id: str | None = None
    ) -> tuple[str, BusState | None]:
        try:
            task = await self._runtime.open_task(
                "Read the current OBS Preview and Program scene state."
            )
        except RuntimeError:
            self._record(
                "observation_unavailable", cue_id=cue_id, reason="read task unavailable"
            )
            return (
                f"Fresh OBS readback unavailable. Last observed state\n{self.state.display()}",
                None,
            )
        try:
            result = await self._invoke(task, "get_scene_state", {})
        finally:
            await self._close_task(task)
        if projected := _released_note(result, title="AgntID released scene state"):
            self._record(
                "cue_readback_projected",
                cue_id=cue_id,
                task_id=task.task_id,
                native_operation_id=result.native_operation_id,
            )
            return projected, None
        if (fresh_state := _readback(result)) is None:
            self._record(
                "observation_unavailable",
                cue_id=cue_id,
                task_id=task.task_id,
                reason=result.outcome,
            )
            return (
                f"Fresh OBS readback unavailable. Last observed state\n{self.state.display()}",
                None,
            )
        self._record(
            "cue_readback",
            cue_id=cue_id,
            task_id=task.task_id,
            preview=fresh_state.preview,
            program=fresh_state.program,
        )
        return fresh_state.display(), fresh_state

    async def _invoke(
        self, task: RuntimeTask, operation: str, arguments: dict[str, Any]
    ) -> InvocationResult:
        previous = self.state
        result = await self._runtime.invoke(task, operation, arguments)
        self._observe(result)
        self._record(
            "tool_result",
            task_id=task.task_id,
            operation=operation,
            arguments=arguments,
            outcome=result.outcome,
            native_outcome=result.native_outcome,
            native_code=result.native_code,
            native_status=result.native_status,
            native_stage=result.native_stage,
            native_operation_id=result.native_operation_id,
            correlation_id=result.correlation_id,
            reason=result.reason,
            released_projection=bool(_released_output(result)),
            operation_id=_typed_output(result).get("operation_id"),
            preview_before=previous.preview,
            program_before=previous.program,
            preview_after=self.state.preview,
            program_after=self.state.program,
        )
        return result

    async def _close_task(self, task: RuntimeTask) -> None:
        close = await self._runtime.close_task(task)
        self._record(
            "task_close",
            task_id=task.task_id,
            requested=close.requested,
            acknowledged=close.acknowledged,
            reason=close.reason,
        )

    def _observe(self, result: InvocationResult) -> None:
        if state := _readback(result):
            self.state = state

    def _state_note(self, result: InvocationResult) -> str:
        if observed := _readback(result):
            return observed.display()
        return _released_note(result, title="AgntID released scene state") or (
            f"OBS readback unavailable. Last observed state\n{self.state.display()}"
        )

    def _record(self, stage: str, **details: Any) -> None:
        if self._evidence is not None:
            self._evidence(stage, timestamp=utc_timestamp(), **details)

    @staticmethod
    def _add_tool_note(
        messages: list[dict[str, Any]], call_id: str, response: dict[str, Any]
    ) -> None:
        messages.append(
            {"role": "tool", "tool_call_id": call_id, "content": json.dumps(response)}
        )


def _write_scope(brief: str, program_target: str | None) -> str | None:
    if program_target is not None:
        return "take_scene"
    preview_intent = re.search(r"\bpreview\b", brief, re.IGNORECASE)
    stage_intent = re.match(
        r"\s*(?:please\s+)?(?:stage|put|rehearse)\b", brief, re.IGNORECASE
    )
    standby = re.match(r"\s*stand\s*by\b", brief, re.IGNORECASE)
    if (preview_intent and stage_intent) or standby:
        return "stage_scene"
    return None


def _rejection(
    call: ToolCall,
    offered: dict[str, dict[str, Any]],
    program_target: str | None,
) -> str | None:
    if call.name not in offered:
        return "That operation is unavailable for this instruction."
    if call.name in _READS:
        return "Read operations accept no arguments." if call.arguments else None
    scene_id = call.arguments.get("scene_id")
    if (
        set(call.arguments) != {"scene_id"}
        or not isinstance(scene_id, str)
        or scene_id not in SCENE_LABELS
    ):
        return "Provide one recognized scene_id."
    if call.name == "take_scene" and scene_id != program_target:
        return "The proposed scene must match the explicit Program cue."
    return None


def _readback(result: InvocationResult) -> BusState | None:
    data = _typed_output(result)
    if not {"preview_scene_id", "program_scene_id"} <= data.keys():
        return None
    preview, program = data["preview_scene_id"], data["program_scene_id"]
    if not all(scene is None or isinstance(scene, str) for scene in (preview, program)):
        return None
    return BusState(preview, program)


def _released_output(result: InvocationResult) -> dict[str, Any]:
    release: dict[str, Any] = {}
    if result.outcome == "allowed":
        if result.released_answer:
            release["released_answer"] = result.released_answer
        if result.approved_facts:
            release["approved_facts"] = list(result.approved_facts)
    return release


def _typed_output(result: InvocationResult) -> dict[str, Any]:
    if result.outcome == "allowed" and not _released_output(result):
        return result.data or {}
    return {}


def _model_tool_result(result: InvocationResult) -> dict[str, Any]:
    return _released_output(result) or {
        "outcome": result.outcome,
        "native_outcome": result.native_outcome,
        "obs": _typed_output(result) or None,
    }


def _released_note(
    result: InvocationResult, *, title: str = "AgntID released summary"
) -> str | None:
    release = _released_output(result)
    if not release:
        return None
    answer = release.get("released_answer", "")
    extra_facts = [
        fact for fact in release.get("approved_facts", ()) if fact not in answer
    ]
    facts = "\n".join(f"• {fact}" for fact in extra_facts)
    return _response_lines(title, answer, "Approved facts" if facts else None, facts)


def _response_lines(*parts: str | None) -> str:
    return "\n".join(part for part in parts if part)


def _invocation_note(result: InvocationResult) -> str:
    if result.native_status:
        note = f"AgntID result  {result.native_status}"
    elif result.native_outcome:
        note = f"AgntID decision  {result.native_outcome}"
    elif result.outcome == "allowed":
        note = "AgntID returned the OBS tool response."
    else:
        note = f"Runtime outcome  {result.outcome.replace('_', ' ')}"
    if result.reason:
        note += f"  {result.reason}"
    if result.native_code:
        note += f"\nDecision code  {result.native_code}"
    if result.native_stage:
        note += f"\nRuntime stage  {result.native_stage}"
    if result.native_operation_id:
        note += f"\nAgntID operation  {result.native_operation_id}"
    if result.correlation_id:
        note += f"\nTrace  {result.correlation_id}"
    return note


_HELP = (
    "Ask what is in Preview and Program, or type a producer cue.\n"
    "  Stage Pricing Rehearsal in Preview.\n"
    "  Set the OBS Program scene to Launch Teaser now.\n"
    "Commands  send, withdraw, help, quit"
)


def _render_response(console: Console, response: str, agent: ProducerAgent) -> None:
    pending = agent.cues.pending
    if pending and response.startswith("CUE "):
        title = f"Cue {pending.revision:02d} / Awaiting confirmation"
        content = Text()
        content.append(SCENE_LABELS[pending.scene_id], style="bold")
        content.append(" to PROGRAM\n", style="bold bright_red")
        content.append(f"AgntID task  {pending.task.task_id}\n", style="dim")
        content.append("Type send or withdraw.")
        console.print(
            Panel(content, title=title, title_align="left", border_style="bright_red")
        )
        return

    response = _CONTROL_CHARACTERS.sub("", response)
    state_line = agent.state.display()
    if response.endswith(state_line):
        console.print(Text(response.removesuffix(state_line).rstrip()))
        _render_buses(console, agent.state)
    else:
        console.print(Text(response))


def _render_buses(console: Console, state: BusState) -> None:
    buses = Table.grid(expand=True, padding=(0, 2))
    buses.add_column(ratio=1)
    buses.add_column(ratio=1)
    buses.add_row(
        Text("PREVIEW / CREW", style="bold yellow"),
        Text("PROGRAM / AUDIENCE", style="bold bright_red"),
    )
    buses.add_row(
        Text(SCENE_LABELS.get(state.preview, "Unavailable")),
        Text(SCENE_LABELS.get(state.program, "Unavailable")),
    )
    console.print(
        Panel(buses, box=box.SIMPLE_HEAVY, border_style="dim", padding=(0, 0))
    )


async def run_operator(
    runtime: Runtime,
    model: ToolModel,
    *,
    rundown: str,
    evidence_dir: Path | None = None,
) -> None:
    evidence: Evidence | None = None
    if evidence_dir is not None:
        run_id = str(uuid4())
        evidence = JsonlEvidence(evidence_dir / "agent" / f"{run_id}.jsonl", run_id)
    agent = ProducerAgent(runtime, model, rundown, evidence)
    console = Console()
    console.print()
    console.print(
        Text.assemble(
            ("RED TALLY", "bold bright_red"), ("  /  PRODUCER CONSOLE", "dim")
        )
    )
    _render_buses(console, agent.state)
    console.print(Text(_HELP), end="\n\n")
    try:
        while True:
            pending = agent.cues.pending
            prompt = f"cue {pending.revision:02d}> " if pending else "producer> "
            try:
                brief = (await asyncio.to_thread(input, prompt)).strip()
            except EOFError:
                break
            command = brief.casefold()
            if not command:
                continue
            if command in {"quit", "exit", "/quit"}:
                break
            try:
                if command in {"help", "/help"}:
                    response = _HELP
                elif command in {
                    "hold",
                    "hold that take",
                    "hold that take.",
                    "withdraw",
                    "/withdraw",
                }:
                    response = (
                        await agent.withdraw(pending.cue_id)
                        if pending
                        else "There is no pending cue."
                    )
                elif command in {"send", "/send"}:
                    response = (
                        await agent.send(pending.cue_id)
                        if pending
                        else "There is no pending cue."
                    )
                else:
                    response = await agent.submit(brief)
            except RuntimeError as error:
                response = str(error)
            _render_response(console, response, agent)
            console.print()
    finally:
        if pending := agent.cues.pending:
            response = await agent.withdraw(pending.cue_id)
            _render_response(console, response, agent)
