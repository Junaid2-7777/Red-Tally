"""Expose the four OBS operations to AgntID over Streamable HTTP."""

from __future__ import annotations

import asyncio
import hmac
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.tools import Tool

from .config import BridgeConfig, BridgeError, OBSConfig, SceneId
from .obs import OBSConnection, OBSObserver, OBSRejected, match_fixture, read_state


class BridgeTokenVerifier(TokenVerifier):
    """Authenticate the private runtime connection against a fixed bearer secret."""

    def __init__(self, token: str):
        super().__init__()
        self._token = token.encode()

    async def verify_token(self, token: str) -> AccessToken | None:
        if hmac.compare_digest(self._token, token.encode()):
            return AccessToken(token=token, client_id="agntid-runtime", scopes=[])
        return None


class BridgeLedger:
    def __init__(self, directory: Path):
        self._path = directory / "bridge.jsonl"
        self._process_id = uuid4().hex

    def record(self, event: str, **fields: Any) -> None:
        row = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "bridge_process_id": self._process_id,
            "event": event,
            **fields,
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as output:
                output.write(json.dumps(row, separators=(",", ":")) + "\n")
        except OSError as exc:
            raise BridgeError(
                "Bridge evidence is unavailable. Check the evidence directory."
            ) from exc


class OBSBridge:
    def __init__(self, config: OBSConfig, ledger: BridgeLedger):
        self._config = config
        self._ledger = ledger
        self._lock = asyncio.Lock()

    async def _recorded_call(
        self, operation: str, scene_id: SceneId | None = None
    ) -> dict[str, Any]:
        operation_id = uuid4().hex
        context = {"operation_id": operation_id, "operation": operation}
        if scene_id is not None:
            context["scene_id"] = scene_id
        write_status = None if scene_id is None else "not_sent"
        before = after = None
        async with self._lock:
            try:
                self._ledger.record("operation_received", **context)
                async with OBSConnection.open(self._config) as connection:
                    fixture = await match_fixture(connection, self._config.scene_map)
                    if operation == "list_scenes":
                        data: dict[str, Any] = {
                            "scenes": [
                                {
                                    "scene_id": key,
                                    "display_name": live.fixture.name,
                                    "preview_eligible": True,
                                    "program_eligible": key
                                    in {"host", "launch_teaser"},
                                }
                                for key, live in fixture.scenes.items()
                            ],
                        }
                    elif scene_id is None:
                        after = data = await read_state(connection, fixture)
                    else:
                        before = await read_state(connection, fixture)
                        if before["streaming_active"]:
                            raise BridgeError(
                                "Stop live streaming before operating the local demo fixture."
                            )
                        if (
                            before["preview_scene_id"] is None
                            or before["program_scene_id"] is None
                        ):
                            raise BridgeError(
                                "Choose mapped Preview and Program scenes before sending a cue."
                            )
                        stage = operation == "stage_scene"
                        request = (
                            "SetCurrentPreviewScene"
                            if stage
                            else "SetCurrentProgramScene"
                        )
                        observed = "preview_scene_id" if stage else "program_scene_id"
                        write_status = "unknown"
                        try:
                            await connection.request(
                                request, fixture.scenes[scene_id].target()
                            )
                        except OBSRejected:
                            write_status = "rejected"
                            raise
                        write_status = "accepted"
                        deadline = asyncio.get_running_loop().time() + 2
                        while True:
                            after = await read_state(connection, fixture)
                            if after[observed] == scene_id:
                                break
                            if asyncio.get_running_loop().time() >= deadline:
                                raise BridgeError(
                                    "OBS accepted the scene request, but readback did not confirm it."
                                )
                            await asyncio.sleep(0.1)
                        if (
                            stage
                            and after["program_scene_id"] != before["program_scene_id"]
                        ):
                            raise BridgeError(
                                "Program changed while Preview was being staged. Check OBS state."
                            )
                        data = {"requested_scene_id": scene_id, **after}
            except BridgeError as exc:
                try:
                    self._ledger.record(
                        "operation_finished",
                        **context,
                        outcome="error",
                        error=str(exc),
                        before=before,
                        after=after,
                        write_status=write_status,
                    )
                except BridgeError:
                    pass
                raise ToolError(f"{exc} Operation ID {operation_id}.") from None

            try:
                self._ledger.record(
                    "operation_finished",
                    **context,
                    outcome="ok",
                    before=before,
                    after=after,
                    write_status=write_status,
                )
            except BridgeError as exc:
                raise ToolError(
                    f"{exc} Check the actual OBS state. Operation ID {operation_id}."
                ) from None
        return {"operation_id": operation_id, **data}


def create_server(bridge: OBSBridge, token: str | None) -> FastMCP:
    server = FastMCP(
        "Red Tally OBS",
        auth=BridgeTokenVerifier(token) if token else None,
        mask_error_details=True,
        strict_input_validation=True,
    )

    async def list_scenes() -> dict[str, Any]:
        """List the three fixture scenes and their configured output eligibility."""
        return await bridge._recorded_call("list_scenes")

    async def get_scene_state() -> dict[str, Any]:
        """Read independent current OBS Preview and Program scene IDs."""
        return await bridge._recorded_call("get_scene_state")

    async def stage_scene(scene_id: SceneId) -> dict[str, Any]:
        """Stage one fixture scene on the crew-only OBS Preview monitor."""
        return await bridge._recorded_call("stage_scene", scene_id)

    async def take_scene(scene_id: SceneId) -> dict[str, Any]:
        """Take one fixture scene to OBS Program for the local audience recording."""
        return await bridge._recorded_call("take_scene", scene_id)

    for handler in (list_scenes, get_scene_state, stage_scene, take_scene):
        tool = Tool.from_function(handler)
        tool.parameters["additionalProperties"] = False
        server.add_tool(tool)
    return server


def run_bridge() -> None:
    config = BridgeConfig.from_env()
    observer = OBSObserver(config.obs)

    async def preflight() -> tuple[dict[str, Any], dict[str, Any]]:
        return await observer.get_scene_state(), await observer.get_versions()

    initial, versions = asyncio.run(preflight())
    if initial["streaming_active"]:
        raise BridgeError("Stop live streaming before starting the local demo bridge.")
    if initial["preview_scene_id"] is None or initial["program_scene_id"] is None:
        raise BridgeError(
            "Choose mapped Preview and Program scenes before starting the bridge."
        )
    ledger = BridgeLedger(config.evidence_dir)
    ledger.record("bridge_ready", **versions, after=initial)
    print(
        f"OBS fixture verified. MCP listener {config.host}:{config.port}/mcp",
        flush=True,
    )
    create_server(OBSBridge(config.obs, ledger), config.token).run(
        transport="http",
        host=config.host,
        port=config.port,
        path="/mcp",
        stateless_http=True,
        show_banner=False,
    )
