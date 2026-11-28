"""The agent's only path to OBS tools is the AgntID MCP proxy."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import os
import re
from collections.abc import AsyncIterator, Mapping
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import agntid
from agntid.client import call_tool_async
from agntid.decision import parse_decision
from agntid.display import DenialResult

from ._redaction import redact_text

OPERATIONS = ("list_scenes", "get_scene_state", "stage_scene", "take_scene")
WRITE_OPERATIONS = frozenset({"stage_scene", "take_scene"})
SCENE_IDS = frozenset({"host", "launch_teaser", "pricing_rehearsal"})
_IDENTIFIER = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")
_PLATFORM_ARGS = frozenset({"agntid_task_id", "agntid_delegation_id"})


class RuntimeUnavailable(RuntimeError):
    """The native authorization path could not be used."""


@dataclass(frozen=True)
class RuntimeSettings:
    url: str
    access_token: str | None = field(repr=False)
    agent_id: str
    operator_id: str
    tool_names: dict[str, str]

    @classmethod
    def from_env(cls) -> RuntimeSettings:
        url = os.environ.get("AGNTID_MCP_URL", "http://127.0.0.1:8082/mcp").strip()
        token = os.environ.get("AGNTID_ACCESS_TOKEN", "").strip() or None
        try:
            target = urlsplit(url)
            hostname = target.hostname or ""
            _ = target.port  # Validate a user-supplied port.
        except ValueError as error:
            raise RuntimeUnavailable("AGNTID_MCP_URL is invalid.") from error
        try:
            loopback = ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            loopback = hostname == "localhost"
        if (
            not hostname
            or target.username is not None
            or target.password is not None
            or target.query
            or target.fragment
            or target.scheme not in ({"http", "https"} if loopback else {"https"})
        ):
            raise RuntimeUnavailable(
                "Set AGNTID_MCP_URL to the local or HTTPS runtime MCP endpoint."
            )
        if token and (
            token.lower().startswith("bearer ") or any(c.isspace() for c in token)
        ):
            raise RuntimeUnavailable(
                "Set AGNTID_ACCESS_TOKEN to the raw runtime OAuth token."
            )
        if not loopback and not token:
            raise RuntimeUnavailable("A remote runtime requires AGNTID_ACCESS_TOKEN.")
        agent_id = os.environ.get("RED_TALLY_AGENT_ID", "red-tally").strip()
        operator_id = os.environ.get("RED_TALLY_OPERATOR_ID", "demo-producer").strip()
        names = {
            op: os.environ.get(
                f"RED_TALLY_TOOL_{op.upper()}", f"red_tally_{op}"
            ).strip()
            for op in OPERATIONS
        }
        if not all(
            _IDENTIFIER.fullmatch(value)
            for value in (agent_id, operator_id, *names.values())
        ):
            raise RuntimeUnavailable(
                "Agent, operator, and tool names must be opaque identifiers."
            )
        if len(set(names.values())) != len(names) or any(
            name.startswith("agntid_") for name in names.values()
        ):
            raise RuntimeUnavailable(
                "Set four distinct Red Tally tool names from AgntID discovery."
            )
        return cls(url, token, agent_id, operator_id, names)


@dataclass(frozen=True)
class RuntimeTool:
    operation: str
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class RuntimeTask:
    task_id: str
    tools: tuple[RuntimeTool, ...]
    intent_snapshot_id: str | None = None
    intent_engine_version: str | None = None
    intent_engine_id: str | None = None
    brief: str = field(default="", repr=False)


@dataclass(frozen=True)
class InvocationResult:
    outcome: str
    data: dict[str, Any] | None = None
    reason: str | None = None
    correlation_id: str | None = None
    native_outcome: str | None = None
    native_code: str | None = None


@dataclass(frozen=True)
class CloseResult:
    acknowledged: bool | None
    requested: bool = True
    reason: str | None = None


class _InvocationClient:
    """Keep the native envelope for evidence before the SDK unwraps the payload."""

    def __init__(self, client: Any) -> None:
        self.client = client
        self.response: Any = None

    async def call_tool_async(self, name: str, arguments: dict[str, Any]) -> Any:
        self.response = await call_tool_async(self.client, name, arguments)
        return self.response


class AgntRuntime:
    def __init__(
        self, client: Any, settings: RuntimeSettings, *, timeout: float = 75
    ) -> None:
        self._client = client
        self._timeout = timeout
        self._tool_names = dict(settings.tool_names)
        self._active: dict[str, RuntimeTask] = {}
        self._lock = asyncio.Lock()
        self.agent_id = settings.agent_id
        self.operator_id = settings.operator_id

    async def available_names(self) -> tuple[str, ...]:
        """Return proxy catalog names for setup without invoking an action."""
        return tuple(sorted(tool.name for tool in await self._catalog()))

    async def discover(self) -> tuple[RuntimeTool, ...]:
        return tuple(self._select_supported(await self._catalog()))

    async def _catalog(self) -> list[Any]:
        try:
            async with asyncio.timeout(self._timeout):
                return await agntid.get_tools_list(self._client)
        except Exception as error:
            raise RuntimeUnavailable(
                "AgntID tool discovery failed. Check runtime health and authentication."
            ) from error

    def _select_supported(self, catalog: list[Any]) -> list[RuntimeTool]:
        names = {name: operation for operation, name in self._tool_names.items()}
        selected: dict[str, RuntimeTool] = {}
        for tool in catalog:
            operation = names.get(tool.name)
            if operation is None:
                continue
            if operation in selected:
                raise RuntimeUnavailable(
                    f"AgntID advertised a duplicate tool for {operation}."
                )
            schema = _tool_schema(operation, tool.inputSchema)
            selected[operation] = RuntimeTool(
                operation, tool.name, tool.description or "", schema
            )
        return list(selected.values())

    async def open_task(self, brief: str) -> RuntimeTask:
        if not brief.strip() or len(brief) > 4_000:
            raise RuntimeUnavailable(
                "Enter a producer instruction between 1 and 4,000 characters."
            )
        task_id = agntid.create_task(self.agent_id, self.operator_id, brief)
        async with self._lock:
            catalog = await self._catalog()
            try:
                async with asyncio.timeout(self._timeout):
                    opened = await agntid.send_task_open_details(
                        self._client,
                        task_id,
                        self.agent_id,
                        self.operator_id,
                        brief,
                    )
                shortlisted = agntid.filter_tools_for_task(catalog, opened)
                snapshot = opened.snapshot
                if snapshot is None or (
                    snapshot.task_id and snapshot.task_id != task_id
                ):
                    raise RuntimeUnavailable(
                        "AgntID returned an unmatched task intent snapshot."
                    )
                task = RuntimeTask(
                    task_id=task_id,
                    tools=tuple(self._select_supported(shortlisted)),
                    intent_snapshot_id=snapshot.snapshot_id or None,
                    intent_engine_version=snapshot.engine_version or None,
                    intent_engine_id=snapshot.engine_id or None,
                    brief=brief,
                )
            except (Exception, asyncio.CancelledError) as error:
                await self._send_close(task_id)
                if isinstance(error, (RuntimeUnavailable, asyncio.CancelledError)):
                    raise
                raise RuntimeUnavailable(
                    "AgntID did not prepare a usable task intent snapshot."
                ) from error
            self._active[task_id] = task
            return task

    async def invoke(
        self, task: RuntimeTask, operation: str, arguments: dict[str, Any]
    ) -> InvocationResult:
        async with self._lock:
            if self._active.get(task.task_id) is not task:
                return InvocationResult(
                    "error", reason="The task is no longer active in Red Tally."
                )
            tool = next(
                (tool for tool in task.tools if tool.operation == operation), None
            )
            if tool is None:
                return InvocationResult(
                    "not_shortlisted", reason="AgntID did not shortlist this operation."
                )
            if not _valid_arguments(operation, arguments):
                return InvocationResult(
                    "error",
                    reason="Tool arguments do not match the registered fixture schema.",
                )
            capture = _InvocationClient(self._client)
            wrapped = agntid.wrap_client(capture, task.task_id)
            agntid.get_last_denial()
            try:
                async with asyncio.timeout(self._timeout):
                    result = await wrapped.call_tool_async(tool.name, arguments)
            except TimeoutError:
                return InvocationResult(
                    "unknown", reason="AgntID did not return before the deadline."
                )
            except Exception:
                return InvocationResult(
                    "unknown", reason="AgntID did not return a verifiable tool result."
                )
            if isinstance(result, DenialResult):
                denial = agntid.get_last_denial() or {}
                native = denial.get("outcome")
                if native not in {"deny", "review_required"}:
                    return InvocationResult(
                        "unknown",
                        reason="The runtime returned an unclassified tool error.",
                    )
                return InvocationResult(
                    "denied" if native == "deny" else "challenged",
                    reason=_reason(denial.get("reason")),
                    correlation_id=_identifier(denial.get("correlation_id")),
                    native_outcome=native,
                    native_code=_identifier(denial.get("verdict_code")),
                )
            return _invocation_result(operation, result, capture.response)

    async def close_task(self, task: RuntimeTask) -> CloseResult:
        async with self._lock:
            if self._active.get(task.task_id) is not task:
                return CloseResult(None, False, "No active local task to close.")
            self._active.pop(task.task_id)
            return await self._send_close(task.task_id)

    async def _send_close(self, task_id: str) -> CloseResult:
        try:
            async with asyncio.timeout(min(self._timeout, 10)):
                response = await agntid.send_task_close(self._client, task_id)
        except Exception:
            return CloseResult(
                None, reason="No task closure acknowledgment was received."
            )
        payload = _mapping(response)
        ok = payload.get("ok")
        if not isinstance(ok, bool):
            return CloseResult(
                None, reason="AgntID did not expose a closure acknowledgment."
            )
        return CloseResult(ok, reason=_reason(payload.get("reason")))


@asynccontextmanager
async def connect_runtime(settings: RuntimeSettings) -> AsyncIterator[AgntRuntime]:
    client = agntid.AgntidMCPClient(settings.url, access_token=settings.access_token)
    async with AsyncExitStack() as stack:
        try:
            async with asyncio.timeout(15):
                connected = await stack.enter_async_context(client)
        except Exception as error:
            raise RuntimeUnavailable(
                "Cannot connect to the AgntID MCP proxy. Check endpoint and OAuth settings."
            ) from error
        yield AgntRuntime(connected, settings)


def _tool_schema(operation: str, schema: Mapping[str, Any]) -> dict[str, Any]:
    raw_properties = schema.get("properties", {})
    raw_required = schema.get("required", ())
    if (
        not isinstance(raw_properties, Mapping)
        or not isinstance(raw_required, (list, tuple))
        or not all(isinstance(key, str) for key in raw_required)
    ):
        raise RuntimeUnavailable(
            f"AgntID registered an unreadable argument schema for {operation}."
        )
    properties = {
        key: value for key, value in raw_properties.items() if key not in _PLATFORM_ARGS
    }
    required = set(raw_required) - _PLATFORM_ARGS
    expected = {"scene_id"} if operation in WRITE_OPERATIONS else set()
    if set(properties) != expected or required != expected:
        raise RuntimeUnavailable(
            f"AgntID registered an unexpected argument schema for {operation}."
        )
    if expected:
        scene = properties["scene_id"]
        values = scene.get("enum", ()) if isinstance(scene, dict) else ()
        if (
            not isinstance(values, list)
            or not all(_fixture_id(value) for value in values)
            or set(values) != SCENE_IDS
        ):
            raise RuntimeUnavailable(
                f"AgntID did not preserve the exact fixture scene IDs for {operation}."
            )
        properties["scene_id"] = {"type": "string", "enum": values}
    return {
        "type": "object",
        "properties": properties,
        "required": sorted(required),
        "additionalProperties": False,
    }


def _valid_arguments(operation: str, arguments: dict[str, Any]) -> bool:
    if operation not in WRITE_OPERATIONS:
        return not arguments
    scene_id = arguments.get("scene_id")
    return (
        set(arguments) == {"scene_id"}
        and isinstance(scene_id, str)
        and scene_id in SCENE_IDS
    )


def _mapping(value: Any, *, unwrap: bool = True) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        structured = getattr(value, "structured_content", None)
        if not isinstance(structured, Mapping):
            blocks = getattr(value, "content", None) or ()
            if len(blocks) != 1 or not isinstance(
                getattr(blocks[0], "text", None), str
            ):
                return {}
            try:
                structured = json.loads(blocks[0].text)
            except ValueError:
                return {}
        if not isinstance(structured, Mapping):
            return {}
        value = structured
    nested = value.get("result")
    if unwrap and len(value) == 1 and isinstance(nested, Mapping):
        return dict(nested)
    return dict(value)


def _invocation_result(
    operation: str, result: Any, raw_response: Any
) -> InvocationResult:
    native_envelope = _mapping(raw_response)
    native = None
    if isinstance(native_envelope.get("__agntid_policy_decision"), Mapping):
        native = parse_decision(native_envelope)
    if native and native.outcome.value in {"deny", "review_required"}:
        return InvocationResult(
            "denied" if native.outcome.value == "deny" else "challenged",
            reason=_reason(native.reason),
            correlation_id=_identifier(native.correlation_id),
            native_outcome=native.outcome.value,
            native_code=_identifier(native.code),
        )
    native_allow = (
        native is not None and native.allowed and native.outcome.value == "allow"
    )
    payload = _mapping(result)
    if isinstance(payload.get("structuredContent"), dict):
        payload = _mapping(payload["structuredContent"])
    details = {
        "native_outcome": "allow" if native_allow else None,
        "correlation_id": _identifier(native.correlation_id) if native else None,
        "native_code": _identifier(native.code) if native else None,
    }
    if (
        getattr(raw_response, "is_error", False)
        or payload.get("isError") is True
        or "error" in payload
        or payload.get("ok") is False
    ):
        return InvocationResult(
            "unknown", reason="No verified OBS tool result was returned.", **details
        )
    obs = _obs_reply(operation, payload)
    if obs is None:
        return InvocationResult(
            "unknown", reason="No verified OBS tool result was returned.", **details
        )
    return InvocationResult("allowed", data=obs, **details)


def _obs_reply(operation: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    operation_id = _identifier(payload.get("operation_id"))
    if operation_id is None:
        return None
    result: dict[str, Any] = {"operation_id": operation_id}
    if operation == "list_scenes":
        scenes = payload.get("scenes")
        if not isinstance(scenes, list):
            return None
        result["scenes"] = [
            {
                "scene_id": scene["scene_id"],
                "display_name": redact_text(scene.get("display_name")),
                "preview_eligible": scene.get("preview_eligible") is True,
                "program_eligible": scene.get("program_eligible") is True,
            }
            for scene in scenes
            if isinstance(scene, dict) and _fixture_id(scene.get("scene_id"))
        ]
        return result
    for key in ("preview_scene_id", "program_scene_id"):
        if key not in payload:
            return None
        value = payload[key]
        if value is not None and not _fixture_id(value):
            return None
        result[key] = value
    if _fixture_id(payload.get("requested_scene_id")):
        result["requested_scene_id"] = payload["requested_scene_id"]
    for key in ("studio_mode", "streaming_active", "recording_active"):
        if isinstance(payload.get(key), bool):
            result[key] = payload[key]
    return result


def _fixture_id(value: Any) -> bool:
    return isinstance(value, str) and value in SCENE_IDS


def _identifier(value: Any) -> str | None:
    return value if isinstance(value, str) and _IDENTIFIER.fullmatch(value) else None


def _reason(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return redact_text(re.sub(r"[\r\n\t]+", " ", value).strip())
