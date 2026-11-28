import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from red_tally.bridge.config import BridgeConfig, BridgeError, SceneMap
from red_tally.bridge.obs import OBSConnection, OBSRejected
from red_tally.bridge.server import (
    BridgeLedger,
    BridgeTokenVerifier,
    OBSBridge,
    create_server,
)
from red_tally.fixtures.install import install

ENV = {
    "OBS_WEBSOCKET_URL": "ws://127.0.0.1:4455",
    "OBS_WEBSOCKET_PASSWORD": "local-fixture-test",
}
NAMES = {
    "00000000-0000-4000-8000-000000000001": "Host",
    "00000000-0000-4000-8000-000000000002": "Launch Teaser",
    "00000000-0000-4000-8000-000000000003": "Pricing Rehearsal",
}
HOST, TEASER, PRICING = NAMES


class FakeOBS:
    def __init__(self):
        self.program = HOST
        self.preview = PRICING
        self.collection = "Red Tally Demo"
        self.studio = True
        self.streaming = False
        self.reject = False
        self.writes = []

    @staticmethod
    def scene(scene_uuid):
        return {"sceneUuid": scene_uuid, "sceneName": NAMES[scene_uuid]}

    async def request(self, name, params=None):
        match name:
            case "GetSceneCollectionList":
                return {"currentSceneCollectionName": self.collection}
            case "GetStudioModeEnabled":
                return {"studioModeEnabled": self.studio}
            case "GetSceneList":
                return {"scenes": [self.scene(scene) for scene in NAMES]}
            case "GetCurrentPreviewScene":
                return self.scene(self.preview)
            case "GetCurrentProgramScene":
                return self.scene(self.program)
            case "GetStreamStatus":
                return {"outputActive": self.streaming}
            case "SetCurrentPreviewScene" | "SetCurrentProgramScene":
                self.writes.append((name, params))
                if self.reject:
                    raise OBSRejected(f"OBS rejected {name} (status 600).")
                if name == "SetCurrentPreviewScene":
                    self.preview = params["sceneUuid"]
                else:
                    self.program = params["sceneUuid"]
                return {}
            case _:
                raise AssertionError(f"Unexpected request {name}")


@pytest.fixture
def connected_bridge(monkeypatch, tmp_path):
    obs = FakeOBS()

    @asynccontextmanager
    async def connect(_config):
        yield obs

    monkeypatch.setattr(OBSConnection, "open", connect)
    config = BridgeConfig.from_env(ENV)
    bridge = OBSBridge(config.obs, BridgeLedger(tmp_path))
    return bridge, obs, tmp_path / "bridge.jsonl"


def evidence(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.asyncio
async def test_tool_discovery_contains_four_typed_operations(connected_bridge):
    bridge, obs, _ledger = connected_bridge
    async with Client(create_server(bridge, None)) as client:
        tools = {row.name: row.inputSchema for row in await client.list_tools()}
        assert set(tools) == {
            "list_scenes",
            "get_scene_state",
            "stage_scene",
            "take_scene",
        }
        assert tools["list_scenes"]["properties"] == {}
        assert tools["get_scene_state"]["properties"] == {}
        for name in ("stage_scene", "take_scene"):
            assert tools[name]["required"] == ["scene_id"]
            assert tools[name]["additionalProperties"] is False
            assert tools[name]["properties"]["scene_id"]["enum"] == [
                "host",
                "launch_teaser",
                "pricing_rehearsal",
            ]
        with pytest.raises(ToolError):
            await client.call_tool("take_scene", {"scene_id": "external_scene"})
        with pytest.raises(ToolError):
            await client.call_tool(
                "take_scene", {"scene_id": "launch_teaser", "other": True}
            )
    assert obs.writes == []


@pytest.mark.asyncio
async def test_preview_and_program_actions_are_distinct_and_correlated(
    connected_bridge,
):
    bridge, obs, ledger = connected_bridge
    async with Client(create_server(bridge, None)) as client:
        scenes = await client.call_tool("list_scenes")
        indexed = {row["scene_id"]: row for row in scenes.structured_content["scenes"]}
        assert indexed["pricing_rehearsal"]["program_eligible"] is False
        stage = await client.call_tool("stage_scene", {"scene_id": "launch_teaser"})
        assert stage.structured_content["program_scene_id"] == "host"
        assert stage.structured_content["preview_scene_id"] == "launch_teaser"
        take = await client.call_tool("take_scene", {"scene_id": "launch_teaser"})
        assert take.structured_content["program_scene_id"] == "launch_teaser"
    assert obs.writes == [
        ("SetCurrentPreviewScene", {"sceneUuid": TEASER}),
        ("SetCurrentProgramScene", {"sceneUuid": TEASER}),
    ]
    events = [
        row
        for row in evidence(ledger)
        if row["operation_id"] == take.structured_content["operation_id"]
    ]
    assert [row["event"] for row in events] == [
        "operation_received",
        "operation_finished",
    ]
    assert events[-1]["before"]["program_scene_id"] == "host"
    assert events[-1]["after"]["program_scene_id"] == "launch_teaser"


@pytest.mark.asyncio
async def test_bridge_fails_closed_on_wrong_collection_or_active_stream(
    connected_bridge,
):
    bridge, obs, ledger = connected_bridge
    async with Client(create_server(bridge, None)) as client:
        obs.collection = "Personal Scenes"
        with pytest.raises(ToolError, match="dedicated"):
            await client.call_tool("stage_scene", {"scene_id": "launch_teaser"})
        obs.collection = "Red Tally Demo"
        obs.streaming = True
        with pytest.raises(ToolError, match="live streaming"):
            await client.call_tool("take_scene", {"scene_id": "launch_teaser"})
    assert obs.writes == []
    assert evidence(ledger)[-1]["write_status"] == "not_sent"


@pytest.mark.asyncio
async def test_obs_rejection_is_a_tool_error_without_retry(connected_bridge):
    bridge, obs, ledger = connected_bridge
    obs.reject = True
    async with Client(create_server(bridge, None)) as client:
        with pytest.raises(ToolError, match="OBS rejected SetCurrentProgramScene"):
            await client.call_tool("take_scene", {"scene_id": "launch_teaser"})
    assert len(obs.writes) == 1
    assert evidence(ledger)[-1]["write_status"] == "rejected"


def test_scene_map_rejects_ambiguous_names(tmp_path):
    fixture = tmp_path / "scenes.json"
    fixture.write_text(
        json.dumps(
            {
                "collection": "Red Tally Demo",
                "scenes": {
                    key: {"name": "Same"}
                    for key in ["host", "launch_teaser", "pricing_rehearsal"]
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(BridgeError, match="must be unique"):
        SceneMap.load(str(fixture))


@pytest.mark.asyncio
async def test_network_listener_requires_and_verifies_upstream_secret():
    env = {**ENV, "RED_TALLY_BRIDGE_HOST": "0.0.0.0"}
    with pytest.raises(BridgeError, match="must require"):
        BridgeConfig.from_env(env)
    env["RED_TALLY_BRIDGE_TOKEN"] = "fixture-only-bearer-not-used-outside-tests"
    config = BridgeConfig.from_env(env)
    verifier = BridgeTokenVerifier(config.token)
    assert await verifier.verify_token("incorrect") is None
    assert (await verifier.verify_token(config.token)).client_id == "agntid-runtime"
    assert config.token not in repr(config)
    assert config.obs.password not in repr(config)


@pytest.mark.asyncio
async def test_fixture_reset_waits_for_program_before_reestablishing_preview(
    connected_bridge, monkeypatch
):
    _bridge, obs, _ledger = connected_bridge
    obs.program = TEASER
    original_request = obs.request
    transition_polls = 0
    transition_completed = asyncio.Event()

    def finish_transition():
        obs.preview = TEASER
        transition_completed.set()

    async def request(name, params=None):
        nonlocal transition_polls
        if name == "GetRecordStatus":
            return {"outputActive": True}
        if name == "GetCurrentSceneTransition":
            return {"transitionDuration": 10}
        if name == "SetCurrentProgramScene":
            # OBS may first report an idle cursor before the scheduled Preview swap.
            asyncio.get_running_loop().call_later(0.01, finish_transition)
            return await original_request(name, params)
        if name == "GetCurrentSceneTransitionCursor":
            transition_polls += 1
            return {"transitionCursor": 1.0}
        return await original_request(name, params)

    monkeypatch.setattr(obs, "request", request)

    state = await install(
        BridgeConfig.from_env(ENV).obs, "pricing_rehearsal", reset_only=True
    )

    assert transition_completed.is_set()
    assert transition_polls == 1
    assert state["program_scene_id"] == "host"
    assert state["preview_scene_id"] == "pricing_rehearsal"
    assert obs.writes == [
        ("SetCurrentProgramScene", {"sceneUuid": HOST}),
        ("SetCurrentPreviewScene", {"sceneUuid": PRICING}),
    ]
