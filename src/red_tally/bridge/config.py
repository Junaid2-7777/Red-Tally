"""Load and validate configuration owned by the OBS bridge."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib.resources import files
from ipaddress import ip_address
from pathlib import Path
from typing import Literal, cast, get_args
from urllib.parse import urlsplit
from uuid import UUID

SceneId = Literal["host", "launch_teaser", "pricing_rehearsal"]
SCENE_IDS = get_args(SceneId)


class BridgeError(RuntimeError):
    """An operator-safe reason a bridge operation could not be completed."""


@dataclass(frozen=True)
class Scene:
    id: SceneId
    name: str
    uuid: str | None


@dataclass(frozen=True)
class SceneMap:
    collection: str
    scenes: tuple[Scene, ...]

    @classmethod
    def load(cls, path: str | None = None) -> SceneMap:
        try:
            source = (
                Path(path)
                if path
                else files("red_tally.fixtures").joinpath("scene-map.json")
            )
            data = json.loads(source.read_text(encoding="utf-8-sig"))
            collection = data["collection"]
            records = data["scenes"]
            if not isinstance(collection, str) or not collection.strip():
                raise ValueError
            if not isinstance(records, dict) or set(records) != set(SCENE_IDS):
                raise ValueError

            scenes = []
            for scene_id in SCENE_IDS:
                raw = records[scene_id]
                name, scene_uuid = raw["name"], raw.get("uuid")
                if not isinstance(name, str) or not name.strip():
                    raise ValueError
                normalized_uuid = (
                    str(UUID(scene_uuid)) if scene_uuid is not None else None
                )
                scenes.append(Scene(cast(SceneId, scene_id), name, normalized_uuid))
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
            raise BridgeError(
                "Invalid scene map. Provide the dedicated collection and all three fixture scene IDs."
            ) from exc

        configured_uuids = [scene.uuid for scene in scenes if scene.uuid is not None]
        if len({scene.name for scene in scenes}) != len(scenes) or len(
            set(configured_uuids)
        ) != len(configured_uuids):
            raise BridgeError("Scene map names and configured UUIDs must be unique.")
        return cls(collection=collection, scenes=tuple(scenes))


@dataclass(frozen=True)
class OBSConfig:
    url: str
    password: str = field(repr=False)
    scene_map: SceneMap

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> OBSConfig:
        url = env.get("OBS_WEBSOCKET_URL", "").strip()
        try:
            endpoint = urlsplit(url)
            valid = (
                endpoint.scheme in {"ws", "wss"}
                and endpoint.hostname is not None
                and endpoint.username is None
                and endpoint.query == ""
                and endpoint.fragment == ""
                and (endpoint.port is None or endpoint.port > 0)
            )
        except ValueError:
            valid = False
        if not valid:
            raise BridgeError(
                "Set OBS_WEBSOCKET_URL to the dedicated ws:// or wss:// endpoint."
            )
        password = env.get("OBS_WEBSOCKET_PASSWORD", "")
        if not password.strip():
            raise BridgeError(
                "Set OBS_WEBSOCKET_PASSWORD and enable authentication in OBS."
            )
        return cls(url, password, SceneMap.load(env.get("RED_TALLY_SCENE_MAP_PATH")))


@dataclass(frozen=True)
class BridgeConfig:
    obs: OBSConfig
    host: str
    port: int
    token: str | None = field(repr=False)
    evidence_dir: Path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> BridgeConfig:
        env = os.environ if env is None else env
        host = env.get("RED_TALLY_BRIDGE_HOST", "127.0.0.1").strip()
        if not host:
            raise BridgeError(
                "Set RED_TALLY_BRIDGE_HOST to the intended private listener."
            )
        try:
            port = int(env.get("RED_TALLY_BRIDGE_PORT", "8765"))
        except ValueError:
            port = 0
        if not 1 <= port <= 65535:
            raise BridgeError("RED_TALLY_BRIDGE_PORT must be between 1 and 65535.")

        token = env.get("RED_TALLY_BRIDGE_TOKEN") or None
        if token is not None and (
            len(token) < 32
            or not token.isascii()
            or not token.isprintable()
            or any(char.isspace() for char in token)
        ):
            raise BridgeError(
                "RED_TALLY_BRIDGE_TOKEN must be a random ASCII token of at least 32 characters."
            )
        try:
            local = ip_address(host).is_loopback
        except ValueError:
            local = host == "localhost"
        if not local and token is None:
            raise BridgeError(
                "A non-loopback bridge must require RED_TALLY_BRIDGE_TOKEN."
            )

        return cls(
            OBSConfig.from_env(env),
            host,
            port,
            token,
            Path(env.get("RED_TALLY_EVIDENCE_DIR", "artifacts")),
        )
