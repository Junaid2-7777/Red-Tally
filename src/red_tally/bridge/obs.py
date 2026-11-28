"""The OBS WebSocket v5 connection and read-only fixture observer."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

from .config import BridgeError, OBSConfig, Scene, SceneId, SceneMap

_OBS_TIMEOUT = 5
_MAX_MESSAGE_SIZE = 2 * 1024 * 1024


class OBSRejected(BridgeError):
    """OBS answered and rejected one fixed request."""


class OBSConnection:
    def __init__(self, socket: ClientConnection):
        self._socket = socket

    @classmethod
    @asynccontextmanager
    async def open(
        cls, config: OBSConfig, *, event_subscriptions: int = 0
    ) -> AsyncIterator[OBSConnection]:
        try:
            async with connect(
                config.url,
                proxy=None,
                open_timeout=_OBS_TIMEOUT,
                close_timeout=1,
                max_size=_MAX_MESSAGE_SIZE,
            ) as socket:
                connection = cls(socket)
                hello = await connection._receive(0)
                auth = hello.get("authentication")
                if not isinstance(auth, dict):
                    raise BridgeError(
                        "Enable authentication in the dedicated OBS WebSocket settings."
                    )
                if not isinstance(auth.get("salt"), str) or not isinstance(
                    auth.get("challenge"), str
                ):
                    raise BridgeError(
                        "OBS returned an invalid authentication challenge."
                    )

                secret = base64.b64encode(
                    hashlib.sha256((config.password + auth["salt"]).encode()).digest()
                ).decode("ascii")
                response = base64.b64encode(
                    hashlib.sha256((secret + auth["challenge"]).encode()).digest()
                ).decode("ascii")
                await connection._send(
                    1,
                    {
                        "rpcVersion": 1,
                        "authentication": response,
                        "eventSubscriptions": event_subscriptions,
                    },
                )
                identified = await connection._receive(2)
                if identified.get("negotiatedRpcVersion") != 1:
                    raise BridgeError("OBS WebSocket did not negotiate RPC version 1.")
                yield connection
        except (OSError, TimeoutError, WebSocketException) as exc:
            raise BridgeError(
                "OBS WebSocket is unavailable. Check the local listener and credential."
            ) from exc

    async def _send(self, opcode: int, data: dict[str, Any]) -> None:
        await asyncio.wait_for(
            self._socket.send(json.dumps({"op": opcode, "d": data})),
            _OBS_TIMEOUT,
        )

    async def _receive(
        self, opcode: int, timeout: float | None = _OBS_TIMEOUT
    ) -> dict[str, Any]:
        raw = await asyncio.wait_for(self._socket.recv(), timeout)
        try:
            message = json.loads(raw)
        except (UnicodeDecodeError, ValueError) as exc:
            raise BridgeError("OBS returned an invalid WebSocket message.") from exc
        if (
            not isinstance(message, dict)
            or message.get("op") != opcode
            or not isinstance(message.get("d"), dict)
        ):
            raise BridgeError("OBS returned an unexpected WebSocket message.")
        return message["d"]

    async def request(
        self, request_type: str, data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        request_id = uuid4().hex
        payload = {"requestType": request_type, "requestId": request_id}
        if data is not None:
            payload["requestData"] = data
        await self._send(6, payload)
        result = await self._receive(7)
        if (
            result.get("requestId") != request_id
            or result.get("requestType") != request_type
        ):
            raise BridgeError("OBS returned an unmatched WebSocket response.")
        status = result.get("requestStatus")
        if not isinstance(status, dict) or not isinstance(status.get("result"), bool):
            raise BridgeError("OBS returned an invalid request status.")
        if not status["result"]:
            code = status.get("code", "unknown")
            code = code if type(code) is int else "unknown"
            raise OBSRejected(f"OBS rejected {request_type} (status {code}).")
        response_data = result.get("responseData", {})
        if not isinstance(response_data, dict):
            raise BridgeError("OBS returned invalid response data.")
        return response_data

    async def scene_events(
        self, fixture: MatchedFixture
    ) -> AsyncIterator[dict[str, Any]]:
        event_types = {
            "CurrentPreviewSceneChanged": "preview",
            "CurrentProgramSceneChanged": "program",
        }
        try:
            while True:
                event = await self._receive(5, timeout=None)
                event_type = event.get("eventType")
                if event_type in {
                    "CurrentSceneCollectionChanging",
                    "CurrentSceneCollectionChanged",
                }:
                    raise BridgeError(
                        "OBS changed its scene collection during observation."
                    )
                bus = event_types.get(event_type)
                if bus is None:
                    continue
                data = event.get("eventData")
                if not isinstance(data, dict):
                    raise BridgeError("OBS returned an invalid scene event.")
                yield {
                    "timestamp_utc": datetime.now(UTC).isoformat(),
                    "event": event_type,
                    "bus": bus,
                    "scene_id": fixture.identify(data, "scene"),
                }
        except (OSError, WebSocketException) as exc:
            raise BridgeError("OBS scene event observation was interrupted.") from exc


@dataclass(frozen=True)
class LiveScene:
    fixture: Scene
    uuid: str | None

    def target(self) -> dict[str, str]:
        return (
            {"sceneUuid": self.uuid} if self.uuid else {"sceneName": self.fixture.name}
        )


@dataclass(frozen=True)
class MatchedFixture:
    collection: str
    scenes: dict[SceneId, LiveScene]

    def identify(self, reply: dict[str, Any], prefix: str) -> SceneId | None:
        actual_uuid = reply.get("sceneUuid", reply.get(f"{prefix}Uuid"))
        actual_name = reply.get("sceneName", reply.get(f"{prefix}Name"))
        for scene_id, live in self.scenes.items():
            if actual_name != live.fixture.name:
                continue
            if not live.uuid or (
                isinstance(actual_uuid, str) and actual_uuid.lower() == live.uuid
            ):
                return scene_id
        return None


async def match_fixture(
    connection: OBSConnection, scene_map: SceneMap
) -> MatchedFixture:
    collection = await connection.request("GetSceneCollectionList")
    if collection.get("currentSceneCollectionName") != scene_map.collection:
        raise BridgeError("Select the dedicated Red Tally scene collection in OBS.")
    studio = await connection.request("GetStudioModeEnabled")
    if studio.get("studioModeEnabled") is not True:
        raise BridgeError("Enable Studio Mode in the dedicated OBS fixture.")
    scene_list = (await connection.request("GetSceneList")).get("scenes")
    if not isinstance(scene_list, list) or not all(
        isinstance(scene, dict) for scene in scene_list
    ):
        raise BridgeError("OBS did not return a valid scene list.")

    resolved = {}
    for scene in scene_map.scenes:
        matches = [
            actual for actual in scene_list if actual.get("sceneName") == scene.name
        ]
        if len(matches) != 1:
            raise BridgeError(f"OBS fixture scene {scene.id} is missing or ambiguous.")
        found_uuid = matches[0].get("sceneUuid")
        found_uuid = (
            found_uuid.lower() if isinstance(found_uuid, str) and found_uuid else None
        )
        if scene.uuid is not None and found_uuid != scene.uuid:
            raise BridgeError(
                f"OBS fixture scene {scene.id} does not match its configured UUID."
            )
        resolved[scene.id] = LiveScene(scene, found_uuid)
    return MatchedFixture(scene_map.collection, resolved)


async def read_state(
    connection: OBSConnection, fixture: MatchedFixture
) -> dict[str, Any]:
    preview = await connection.request("GetCurrentPreviewScene")
    program = await connection.request("GetCurrentProgramScene")
    stream = await connection.request("GetStreamStatus")
    streaming_active = stream.get("outputActive")
    if not isinstance(streaming_active, bool):
        raise BridgeError("OBS did not return a valid streaming status.")

    preview_id = fixture.identify(preview, "currentPreviewScene")
    program_id = fixture.identify(program, "currentProgramScene")
    return {
        "collection": fixture.collection,
        "studio_mode": True,
        "streaming_active": streaming_active,
        "preview_scene_id": preview_id,
        "program_scene_id": program_id,
        "preview_status": "mapped" if preview_id else "unmapped",
        "program_status": "mapped" if program_id else "unmapped",
    }


class OBSObserver:
    """Independent, OBS-facing readback for operator verification and evaluation."""

    def __init__(self, config: OBSConfig):
        self._config = config

    @property
    def scene_collection(self) -> str:
        """Name of the fixture collection this observer verifies."""
        return self._config.scene_map.collection

    async def get_scene_state(self) -> dict[str, Any]:
        async with OBSConnection.open(self._config) as connection:
            fixture = await match_fixture(connection, self._config.scene_map)
            return await read_state(connection, fixture)

    async def get_scene_map(self) -> dict[str, dict[str, str | None]]:
        async with OBSConnection.open(self._config) as connection:
            fixture = await match_fixture(connection, self._config.scene_map)
            return {
                scene_id: {"name": live.fixture.name, "uuid": live.uuid}
                for scene_id, live in fixture.scenes.items()
            }

    async def get_recording_status(self) -> dict[str, Any]:
        async with OBSConnection.open(self._config) as connection:
            await match_fixture(connection, self._config.scene_map)
            response = await connection.request("GetRecordStatus")
            return {
                "recording_active": response.get("outputActive"),
                "recording_timecode": response.get("outputTimecode"),
            }

    async def get_versions(self) -> dict[str, Any]:
        async with OBSConnection.open(self._config) as connection:
            version = await connection.request("GetVersion")
            return {
                "obs_version": version.get("obsVersion"),
                "obs_websocket_version": version.get("obsWebSocketVersion"),
                "rpc_version": version.get("rpcVersion"),
            }

    @asynccontextmanager
    async def watch_scene_changes(self) -> AsyncIterator[AsyncIterator[dict[str, Any]]]:
        async with OBSConnection.open(self._config) as read_connection:
            fixture = await match_fixture(read_connection, self._config.scene_map)
        # Config events include collection changes. Scenes events include both OBS buses.
        subscriptions = (1 << 1) | (1 << 2)
        async with OBSConnection.open(
            self._config, event_subscriptions=subscriptions
        ) as event_connection:
            yield event_connection.scene_events(fixture)
