"""Check the authorization adapter against the public SDK response shapes."""

from __future__ import annotations

import pytest
from fastmcp.client.client import CallToolResult
from fastmcp.exceptions import ToolError
from mcp.types import Tool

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
        self.relevant = [TOOL_NAME]
        self.calls = []
        self.decision_error = None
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
        return CallToolResult(
            data=None,
            content=[],
            meta=None,
            structured_content={
                "result": {
                    "__agntid_result": self.payload,
                    "__agntid_policy_decision": {
                        "allowed": True,
                        "correlation_id": "native-1",
                    },
                }
            },
            is_error=False,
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

    with pytest.raises(RuntimeUnavailable, match="usable task intent snapshot"):
        await runtime.open_task(TAKE)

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
async def test_tool_reply_omits_extra_upstream_data_and_redacts_native_reason(
    adapter, monkeypatch
):
    runtime, client = adapter
    monkeypatch.setenv("AGNTID_ACCESS_TOKEN", "example-private-token")
    client.payload["extra"] = "example-private-token"
    task = await runtime.open_task(TAKE)
    arguments = {"scene_id": "launch_teaser"}
    reply = await runtime.invoke(task, "take_scene", arguments)
    client.decision_error = (
        "Policy denied at https://internal.example/mcp for example-private-token "
        "[POLICY_DENIED; correlation_id=native-3]"
    )
    denied = await runtime.invoke(task, "take_scene", arguments)

    assert "extra" not in reply.data
    assert denied.outcome == "denied"
    assert denied.reason == "Policy denied at [redacted] for [redacted]"
