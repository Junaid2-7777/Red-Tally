"""Check the authorization adapter against the public SDK response shapes."""

from __future__ import annotations

import json

import pytest
from fastmcp.client.client import CallToolResult
from fastmcp.exceptions import ToolError
from mcp.types import TextContent, Tool

from red_tally.runtime import (
    OPERATIONS,
    SCENE_IDS,
    AgntRuntime,
    RuntimeSettings,
    RuntimeUnavailable,
)

TAKE = "Take Launch Teaser to Program now."
TOOL_NAME = "red_tally_take_scene"


class RuntimeClient:
    def __init__(self):
        self.prepared = True
        self.preparation_reason = ""
        self.relevant = [TOOL_NAME]
        self.calls = []
        self.decision_error = None
        self.raw_error_text = None
        self.execution_flow = None
        self.execution_error = False
        self.payload = {
            "operation_id": "obs-op-1",
            "preview_scene_id": "pricing_rehearsal",
            "program_scene_id": "launch_teaser",
        }

    async def list_tools(self):
        return [
            Tool(
                name=TOOL_NAME,
                inputSchema={
                    "type": "object",
                    "properties": {
                        "scene_id": {"type": "string", "enum": sorted(SCENE_IDS)},
                        "agntid_task_id": {"type": "string"},
                        "agntid_approval": {"type": "object"},
                    },
                    "required": ["scene_id", "agntid_task_id"],
                },
            )
        ]

    async def call_tool_async(self, name, arguments):
        self.calls.append((name, dict(arguments)))
        if name == "agntid_task_open":
            return {
                "ok": True,
                "intent": {
                    "prepared": self.prepared,
                    "reason": self.preparation_reason,
                    "snapshot": {
                        "id": "intent-1",
                        "task_id": arguments["task_id"],
                        "relevant_tool_names": self.relevant,
                    },
                },
            }
        if name == "agntid_task_close":
            return {"ok": True}
        if self.decision_error:
            raise ToolError(self.decision_error)
        if self.raw_error_text:
            return CallToolResult(
                data=None,
                content=[TextContent(type="text", text=self.raw_error_text)],
                meta=None,
                structured_content=None,
                is_error=True,
            )
        if self.execution_flow is None:
            native = {
                "__agntid_policy_decision": {
                    "allowed": True,
                    "correlation_id": "native-1",
                }
            }
        else:
            native = {"__agntid_execution_flow": self.execution_flow}
        return CallToolResult(
            data=None,
            content=[],
            meta=None,
            structured_content={
                "result": {
                    "__agntid_result": self.payload,
                    **native,
                }
            },
            is_error=self.execution_error,
        )


@pytest.fixture
def adapter():
    client = RuntimeClient()
    settings = RuntimeSettings(
        "http://127.0.0.1:8082/mcp",
        None,
        "agent",
        "operator",
        {operation: f"red_tally_{operation}" for operation in OPERATIONS},
    )
    return AgntRuntime(client, settings), client


@pytest.mark.asyncio
async def test_task_context_and_explicit_native_decision_survive_sdk_unwrapping(
    adapter,
):
    runtime, client = adapter
    task = await runtime.open_task(TAKE)
    result = await runtime.invoke(task, "take_scene", {"scene_id": "launch_teaser"})
    closed = await runtime.close_task(task)

    assert task.brief == TAKE
    assert task.intent_snapshot_id == "intent-1"
    assert task.tools[0].input_schema["required"] == ["scene_id"]
    assert set(task.tools[0].input_schema["properties"]) == {"scene_id"}
    assert client.calls[0][1]["user_id"] == "operator"
    assert client.calls[1] == (
        TOOL_NAME,
        {"scene_id": "launch_teaser", "agntid_task_id": task.task_id},
    )
    assert result.outcome == "allowed"
    assert result.native_outcome == "allow"
    assert result.correlation_id == "native-1"
    assert result.data == client.payload
    assert closed.acknowledged is True


@pytest.mark.asyncio
async def test_shortlist_exclusion_is_visible_without_dispatch(adapter):
    runtime, client = adapter
    client.relevant = []
    task = await runtime.open_task(TAKE)
    result = await runtime.invoke(task, "take_scene", {"scene_id": "launch_teaser"})
    await runtime.close_task(task)

    assert result.outcome == "not_shortlisted"
    assert result.native_outcome is None
    assert [name for name, _ in client.calls] == [
        "agntid_task_open",
        "agntid_task_close",
    ]


@pytest.mark.asyncio
async def test_intent_preparation_failure_closes_task_before_returning(adapter):
    runtime, client = adapter
    client.prepared = False
    client.preparation_reason = "engine unavailable at https://internal.example/mcp"

    with pytest.raises(
        RuntimeUnavailable, match="usable task intent snapshot"
    ) as failure:
        await runtime.open_task(TAKE)

    assert "engine unavailable at [redacted]" in str(failure.value)
    assert "internal.example" not in str(failure.value)
    assert [name for name, _ in client.calls] == [
        "agntid_task_open",
        "agntid_task_close",
    ]
    assert client.calls[0][1]["task_id"] == client.calls[1][1]["task_id"]


@pytest.mark.asyncio
async def test_only_report_a_denial_for_a_structured_native_error(adapter):
    runtime, client = adapter
    task = await runtime.open_task(TAKE)
    arguments = {"scene_id": "launch_teaser"}
    client.decision_error = "OBS policy observer connection closed unexpectedly"
    unknown = await runtime.invoke(task, "take_scene", arguments)
    client.decision_error = (
        "Policy evaluation denied the request [POLICY_DENIED; correlation_id=native-2]"
    )
    denied = await runtime.invoke(task, "take_scene", arguments)

    assert unknown.outcome == "unknown"
    assert unknown.native_outcome is None
    assert denied.outcome == "denied"
    assert denied.native_outcome == "deny"
    assert denied.correlation_id == "native-2"


@pytest.mark.asyncio
async def test_native_allow_without_bridge_result_stays_uncertain(adapter):
    runtime, client = adapter
    client.payload = {"unrelated": "success"}
    task = await runtime.open_task(TAKE)
    result = await runtime.invoke(task, "take_scene", {"scene_id": "launch_teaser"})

    assert result.outcome == "unknown"
    assert result.native_outcome == "allow"


@pytest.mark.asyncio
async def test_policy_denial_in_fastmcp_text_error_keeps_native_flow(adapter):
    runtime, client = adapter
    task = await runtime.open_task(TAKE)
    envelope = {
        "__agntid_error": {"message": "Policy denied the request."},
        "__agntid_execution_flow": {
            "status": "denied",
            "final_outcome": "denied",
            "terminal_stage": "policy",
            "error_code": "POLICY_DENIED",
            "correlation_id": "corr-policy-1",
            "operation_id": "native-policy-1",
        },
    }
    arguments = {"scene_id": "pricing_rehearsal"}
    client.raw_error_text = f"Error executing tool {TOOL_NAME}: {json.dumps(envelope)}"
    denied = await runtime.invoke(task, "take_scene", arguments)
    assert denied.outcome == denied.native_status == denied.native_outcome == "denied"
    assert (denied.native_stage, denied.native_code) == ("policy", "POLICY_DENIED")
    assert denied.correlation_id == "corr-policy-1"
    assert denied.native_operation_id == "native-policy-1"
    assert denied.data is None

    client.raw_error_text = (
        f"Error executing tool different_tool: {json.dumps(envelope)}"
    )
    mismatched = await runtime.invoke(task, "take_scene", arguments)
    assert mismatched.outcome == "unknown"


@pytest.mark.asyncio
async def test_tool_reply_omits_extra_upstream_data_and_redacts_native_reason(
    adapter, monkeypatch
):
    runtime, client = adapter
    monkeypatch.setenv("AGNTID_ACCESS_TOKEN", "example-private-token")
    client.payload["extra"] = "example-private-token"
    task = await runtime.open_task(TAKE)
    arguments = {"scene_id": "launch_teaser"}
    reply = await runtime.invoke(task, "take_scene", arguments)
    bootstrap = "achr_bt_" + "f" * 64
    client.decision_error = (
        f"Policy denied at https://internal.example/mcp for example-private-token and {bootstrap} "
        "[POLICY_DENIED; correlation_id=native-3]"
    )
    denied = await runtime.invoke(task, "take_scene", arguments)

    assert "extra" not in reply.data
    assert denied.outcome == "denied"
    assert denied.reason == "Policy denied at [redacted] for [redacted] and [redacted]"


@pytest.mark.asyncio
async def test_verified_projection_keeps_release_separate_from_obs_evidence(
    adapter, monkeypatch
):
    runtime, client = adapter
    monkeypatch.setenv("AGNTID_ACCESS_TOKEN", "opaque-test-token")
    client.execution_flow = {
        "status": "success",
        "final_outcome": "success",
        "terminal_stage": "upstream",
        "error_code": "EXECUTION_SUCCEEDED",
        "correlation_id": "corr-1",
        "operation_id": "native-op-1",
    }
    client.payload.update(
        answer="Launch Teaser went to Program.",
        approved_facts=["Launch Teaser is on Program", "opaque-test-token"],
        completed_task_ids=["t1"],
        pending_task_ids=[],
    )
    task = await runtime.open_task(TAKE)
    invocation = await runtime.invoke(task, "take_scene", {"scene_id": "launch_teaser"})

    assert invocation.outcome == "allowed"
    assert invocation.native_outcome == invocation.native_status == "success"
    assert invocation.native_stage == "upstream"
    assert invocation.native_code == "EXECUTION_SUCCEEDED"
    assert invocation.correlation_id == "corr-1"
    assert invocation.native_operation_id == "native-op-1"
    assert invocation.data is None
    assert invocation.released_answer == "Launch Teaser went to Program."
    assert invocation.approved_facts == ("Launch Teaser is on Program", "[redacted]")


@pytest.mark.asyncio
async def test_unverified_execution_flow_fails_closed_with_native_details(adapter):
    runtime, client = adapter
    client.execution_flow = {
        "status": "error",
        "final_outcome": "failed",
        "terminal_stage": "upstream",
        "error_code": "UPSTREAM_ERROR",
        "correlation_id": "corr-2",
    }
    client.payload = {"answer": "The requested scene is in Program."}
    client.execution_error = True
    task = await runtime.open_task(TAKE)
    invocation = await runtime.invoke(task, "take_scene", {"scene_id": "launch_teaser"})

    assert invocation.outcome == "unknown"
    assert invocation.native_outcome == "failed"
    assert invocation.native_code == "UPSTREAM_ERROR"
    assert invocation.correlation_id == "corr-2"
    assert invocation.data is invocation.released_answer is None


@pytest.mark.asyncio
async def test_sdk_exception_does_not_turn_execution_error_into_policy_denial(adapter):
    runtime, client = adapter
    client.decision_error = (
        "Execution reverted after policy passed [UPSTREAM_ERROR; correlation_id=corr-3]"
    )
    task = await runtime.open_task(TAKE)
    invocation = await runtime.invoke(task, "take_scene", {"scene_id": "launch_teaser"})

    assert invocation.outcome == "unknown"
    assert invocation.native_outcome is None
    assert invocation.native_code == "UPSTREAM_ERROR"
    assert invocation.correlation_id == "corr-3"


@pytest.mark.asyncio
async def test_raw_native_tool_error_retains_policy_decision(adapter):
    runtime, client = adapter
    client.raw_error_text = (
        "Policy evaluation denied the request [POLICY_DENIED; correlation_id=corr-4]"
    )
    task = await runtime.open_task(TAKE)
    invocation = await runtime.invoke(task, "take_scene", {"scene_id": "launch_teaser"})

    assert invocation.outcome == "denied"
    assert invocation.native_outcome == "deny"
    assert invocation.native_code == "POLICY_DENIED"
    assert invocation.correlation_id == "corr-4"
