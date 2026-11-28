from __future__ import annotations

import asyncio
import json
from collections import deque
from dataclasses import dataclass
from typing import Any

import httpx
import pytest

from red_tally.agent import CueError, CueQueue, LocalModel, ProducerAgent
from red_tally.agent.cues import explicit_program_target
from red_tally.agent.model import ModelError, ModelReply, ToolCall
from red_tally.runtime import InvocationResult as Result

TAKE = "Take Launch Teaser to Program now."
OBS_CUE = "Set the OBS Program scene to Launch Teaser now."
STANDBY = "Stand by for Launch Teaser."


@pytest.mark.parametrize(
    ("brief", "scene"),
    [
        (OBS_CUE, "launch_teaser"),
        ("Put Launch Teaser on the OBS Program output now.", "launch_teaser"),
        ("Set the OBS Program scene to Host.", "host"),
        (TAKE, "launch_teaser"),
        ("Put Launch Teaser on the Program output now.", "launch_teaser"),
        ("Stand by to set the OBS Program scene to Launch Teaser.", None),
        ("Set the OBS Preview scene to Launch Teaser now.", None),
        ("Set the OBS Program scene to Unknown Scene now.", None),
        (
            "Set the OBS Program scene to Launch Teaser now, then switch it to Host.",
            None,
        ),
    ],
)
def test_program_cues_require_exact_fixture_scene_and_explicit_output(
    brief, scene
) -> None:
    assert explicit_program_target(brief) == scene


@dataclass(frozen=True)
class Tool:
    operation: str

    @property
    def name(self) -> str:
        return f"registered_{self.operation}"

    @property
    def input_schema(self) -> dict[str, Any]:
        return {"type": "object"}


@dataclass(frozen=True)
class Task:
    task_id: str
    brief: str
    tools: tuple[Tool, ...]
    intent_snapshot_id: str | None = None


@dataclass(frozen=True)
class Close:
    requested: bool = True
    acknowledged: bool | None = True
    reason: str | None = None


class FakeRuntime:
    operator_id = "test-producer"

    def __init__(self) -> None:
        self.tasks: list[Task] = []
        self.closed: list[Task] = []
        self.calls: list[tuple[Task, str, dict[str, Any]]] = []
        self.preview = "host"
        self.program = "host"
        self.drop_take_reply = False
        self.results: dict[str, Result] = {}
        self.operations = (
            "get_scene_state",
            "list_scenes",
            "stage_scene",
            "take_scene",
        )

    async def open_task(self, brief: str) -> Task:
        task = Task(
            f"task-{len(self.tasks) + 1}",
            brief,
            tuple(Tool(name) for name in self.operations),
        )
        self.tasks.append(task)
        return task

    async def close_task(self, task: Task) -> Close:
        self.closed.append(task)
        return Close()

    async def invoke(
        self, task: Task, operation: str, arguments: dict[str, Any]
    ) -> Result:
        self.calls.append((task, operation, arguments))
        if operation in self.results:
            return self.results[operation]
        if operation == "stage_scene":
            self.preview = arguments["scene_id"]
        if operation == "take_scene":
            self.program = arguments["scene_id"]
            if self.drop_take_reply:
                return Result("unknown")
        return Result(
            "allowed",
            {
                "preview_scene_id": self.preview,
                "program_scene_id": self.program,
                "operation_id": "obs-1",
            },
        )


class ScriptedModel:
    def __init__(self, *turns: ModelReply) -> None:
        self._turns = deque(turns)
        self.offered: list[set[str]] = []
        self.messages: list[list[dict[str, Any]]] = []

    async def reply(self, messages, tools) -> ModelReply:
        self.offered.append({tool["function"]["name"] for tool in tools})
        self.messages.append(list(messages))
        return self._turns.popleft()


def proposal(operation: str, scene_id: str) -> ModelReply:
    return ModelReply("", (ToolCall("proposal-1", operation, {"scene_id": scene_id}),))


@pytest.mark.asyncio
async def test_stage_uses_agntid_and_preserves_program() -> None:
    runtime = FakeRuntime()
    model = ScriptedModel(proposal("stage_scene", "pricing_rehearsal"))
    agent = ProducerAgent(runtime, model, "Test rundown")

    text = await agent.submit(
        "Stage Pricing Rehearsal in Preview. Keep Program on Host."
    )

    assert "OBS confirms the requested Preview scene" in text
    assert "PREVIEW  Pricing Rehearsal    PROGRAM  Host" in text
    assert [operation for _, operation, _ in runtime.calls] == [
        "stage_scene",
        "get_scene_state",
    ]
    assert runtime.closed == runtime.tasks
    assert "take_scene" not in model.offered[0]


@pytest.mark.asyncio
async def test_standby_cannot_send_program_even_if_model_proposes_it() -> None:
    runtime = FakeRuntime()
    model = ScriptedModel(
        proposal("take_scene", "launch_teaser"), ModelReply("Standing by.")
    )
    agent = ProducerAgent(runtime, model, "Test rundown")

    await agent.submit(STANDBY)

    assert agent.cues.pending is None
    assert runtime.calls == []
    assert runtime.closed == runtime.tasks
    assert all("take_scene" not in tools for tools in model.offered)


@pytest.mark.asyncio
async def test_take_requires_exact_scene_and_task_shortlist() -> None:
    runtime = FakeRuntime()
    model = ScriptedModel(proposal("take_scene", "host"), ModelReply("Ready."))
    agent = ProducerAgent(runtime, model, "Test rundown")

    assert "did not propose" in await agent.submit(TAKE)
    assert agent.cues.pending is None
    assert runtime.calls == []

    runtime.operations = ("get_scene_state",)
    omitted = await agent.submit(TAKE)
    assert "did not shortlist" in omitted
    assert "No cue is pending" in omitted
    assert OBS_CUE in omitted
    repeated = await agent.submit(OBS_CUE)
    assert "Put Launch Teaser on the OBS Program output now." in repeated
    assert agent.cues.pending is None
    assert len(model.offered) == 2
    assert runtime.closed == runtime.tasks
    assert runtime.calls == []


@pytest.mark.asyncio
async def test_withdraw_then_reissue_preserves_distinct_task_and_cue() -> None:
    runtime = FakeRuntime()
    model = ScriptedModel(
        proposal("take_scene", "launch_teaser"), proposal("take_scene", "launch_teaser")
    )
    evidence: list[tuple[str, dict[str, Any]]] = []

    def record(stage, **fields):
        evidence.append((stage, fields))

    agent = ProducerAgent(runtime, model, "Test rundown", record)

    assert "Pending producer confirmation" in await agent.submit(TAKE)
    original = agent.cues.pending
    assert original is not None
    assert runtime.calls == []
    assert "withdrawn before dispatch" in await agent.withdraw(original.cue_id)
    assert runtime.program == "host"
    assert [operation for _, operation, _ in runtime.calls] == ["get_scene_state"]

    await agent.submit(TAKE)
    fresh = agent.cues.pending
    assert fresh is not None
    assert fresh.revision == original.revision + 1
    assert fresh.task.task_id != original.task.task_id
    with pytest.raises(CueError):
        await agent.send(original.cue_id)
    assert "OBS confirms the requested Program scene" in await agent.send(fresh.cue_id)
    with pytest.raises(CueError):
        await agent.send(fresh.cue_id)

    writes = [
        task.task_id
        for task, operation, _ in runtime.calls
        if operation == "take_scene"
    ]
    assert writes == [fresh.task.task_id]
    assert runtime.closed == runtime.tasks
    original_events = [
        stage
        for stage, fields in evidence
        if fields.get("task_id") == original.task.task_id
    ]
    assert "withdrawn_locally" in original_events
    assert "task_close_acknowledged" in original_events
    assert "dispatch_started" not in original_events


@pytest.mark.asyncio
async def test_concurrent_confirmation_consumes_the_cue_once() -> None:
    invoked = asyncio.Event()
    release_invocation = asyncio.Event()

    class SlowRuntime(FakeRuntime):
        async def invoke(
            self, task: Task, operation: str, arguments: dict[str, Any]
        ) -> Result:
            invoked.set()
            await release_invocation.wait()
            return await super().invoke(task, operation, arguments)

    runtime = SlowRuntime()
    queue = CueQueue(runtime)
    cue = await queue.prepare(await runtime.open_task(TAKE), "launch_teaser", TAKE)

    async with asyncio.timeout(2):
        send = asyncio.create_task(queue.send(cue.cue_id))
        await invoked.wait()
        withdraw = asyncio.create_task(queue.withdraw(cue.cue_id))
        await asyncio.sleep(0)
        release_invocation.set()
        send_result, withdraw_result = await asyncio.gather(
            send, withdraw, return_exceptions=True
        )

    assert send_result.outcome == "allowed"
    assert isinstance(withdraw_result, CueError)
    assert len(runtime.calls) == 1
    assert len(runtime.closed) == 1


@pytest.mark.asyncio
async def test_missing_take_response_gets_readback_and_no_retry() -> None:
    runtime = FakeRuntime()
    runtime.drop_take_reply = True
    agent = ProducerAgent(
        runtime, ScriptedModel(proposal("take_scene", "launch_teaser")), "Rundown"
    )
    await agent.submit(TAKE)
    pending = agent.cues.pending
    assert pending is not None

    response = await agent.send(pending.cue_id)

    assert "outcome is uncertain" in response
    assert "PROGRAM  Launch Teaser" in response
    assert [operation for _, operation, _ in runtime.calls] == [
        "take_scene",
        "get_scene_state",
    ]
    assert runtime.closed == runtime.tasks


def test_local_model_cannot_send_producer_context_to_external_provider() -> None:
    with pytest.raises(ValueError, match="loopback"):
        LocalModel(base_url="https://example.com/v1")


@pytest.mark.asyncio
async def test_server_returning_a_different_model_alias_is_rejected(
    monkeypatch,
) -> None:
    original_client = httpx.AsyncClient
    response = httpx.MockTransport(
        lambda _: httpx.Response(200, json={"model": "qwen3-0.6b", "choices": []})
    )
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original_client(transport=response, **kwargs),
    )
    with pytest.raises(ModelError, match="different model alias"):
        await LocalModel(model="qwen3-4b").reply([], [])


@pytest.mark.asyncio
async def test_ambiguous_scene_and_unverified_state_claim_leave_buses_unchanged() -> (
    None
):
    runtime = FakeRuntime()
    model = ScriptedModel(ModelReply("The Program scene is Pricing Rehearsal."))
    agent = ProducerAgent(runtime, model, "Test rundown")

    clarification = await agent.submit("Bring up pricing.")
    assert "Preview or Program" in clarification
    assert not model.offered and not runtime.tasks

    brief = "Show me what is in Preview and Program."
    assert "did not request a live OBS read" in await agent.submit(brief)
    assert runtime.tasks[0].brief == brief
    assert runtime.closed == runtime.tasks
    assert runtime.calls == []


@pytest.mark.asyncio
async def test_projected_inventory_only_releases_approved_fields_to_the_model_and_ui() -> (
    None
):
    runtime = FakeRuntime()
    runtime.results["list_scenes"] = Result(
        "allowed",
        data={"private_upstream_content": "unreleased material"},
        native_status="success",
        native_stage="result_release",
        native_operation_id="agnt-inventory",
        released_answer="Host and Launch Teaser are available.",
        approved_facts=("Pricing Rehearsal is crew-only.",),
    )
    model = ScriptedModel(
        ModelReply("", (ToolCall("list-1", "list_scenes", {}),)),
        ModelReply("This generated summary should not replace the approved release."),
    )
    agent = ProducerAgent(runtime, model, "Test rundown")

    response = await agent.submit("List the launch scenes.")

    assert "AgntID released summary" in response
    assert "Host and Launch Teaser are available." in response
    assert "Pricing Rehearsal is crew-only." in response
    assert "AgntID operation  agnt-inventory" in response
    assert "unreleased material" not in response
    assert "generated summary" not in response
    assert json.loads(model.messages[1][-1]["content"]) == {
        "released_answer": "Host and Launch Teaser are available.",
        "approved_facts": ["Pricing Rehearsal is crew-only."],
    }


@pytest.mark.asyncio
async def test_projected_preview_write_and_read_are_visible_without_typed_confirmation() -> (
    None
):
    runtime = FakeRuntime()
    runtime.results["stage_scene"] = Result(
        "allowed", released_answer="Pricing Rehearsal was staged for the crew."
    )
    runtime.results["get_scene_state"] = Result(
        "allowed",
        approved_facts=("Preview shows Pricing Rehearsal.", "Program shows Host."),
    )
    agent = ProducerAgent(
        runtime, ScriptedModel(proposal("stage_scene", "pricing_rehearsal")), "Rundown"
    )

    response = await agent.submit("Stage Pricing Rehearsal in Preview.")

    assert "Pricing Rehearsal was staged for the crew." in response
    assert "AgntID released scene state" in response
    assert "Program shows Host." in response
    assert "Typed OBS confirmation is unavailable" in response
    assert "OBS confirms" not in response
    assert agent.state.preview is None and agent.state.program is None


@pytest.mark.parametrize("typed_take_result", [False, True])
@pytest.mark.asyncio
async def test_projected_program_read_cannot_confirm_the_take(
    typed_take_result,
) -> None:
    runtime = FakeRuntime()
    runtime.results["get_scene_state"] = Result(
        "allowed",
        released_answer="Program currently shows Launch Teaser.",
        native_operation_id="agnt-read",
    )
    if not typed_take_result:
        runtime.results["take_scene"] = Result(
            "allowed", released_answer="Launch Teaser was taken to Program."
        )
    evidence = []
    agent = ProducerAgent(
        runtime,
        ScriptedModel(proposal("take_scene", "launch_teaser")),
        "Rundown",
        lambda stage, **fields: evidence.append((stage, fields)),
    )
    await agent.submit(TAKE)
    pending = agent.cues.pending
    assert pending is not None

    response = await agent.send(pending.cue_id)

    assert "Program currently shows Launch Teaser." in response
    assert "Fresh typed OBS confirmation is unavailable" in response
    assert "OBS confirms" not in response
    if not typed_take_result:
        assert "Launch Teaser was taken to Program." in response
    assert agent.state.program == ("launch_teaser" if typed_take_result else None)
    assert runtime.calls[0][0].task_id != runtime.calls[1][0].task_id
    assert any(
        stage == "cue_readback_projected"
        and fields["native_operation_id"] == "agnt-read"
        for stage, fields in evidence
    )
