"""Build the synthetic scene collection through dedicated local OBS operator access."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

from red_tally.bridge.config import SCENE_IDS, BridgeError, OBSConfig
from red_tally.bridge.obs import (
    MatchedFixture,
    OBSConnection,
    match_fixture,
    read_state,
)


def require_local_listener(config: OBSConfig) -> None:
    if urlsplit(config.url).hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise BridgeError(
            "Fixture installation and reset require a local OBS listener."
        )


async def install(
    config: OBSConfig, preview: str, *, reset_only: bool, program: str = "host"
) -> dict:
    require_local_listener(config)
    async with OBSConnection.open(config) as obs:
        stream = await obs.request("GetStreamStatus")
        recording = await obs.request("GetRecordStatus")
        if stream.get("outputActive") is not False:
            raise BridgeError(
                "Stop OBS streaming before preparing or resetting the fixture."
            )
        if not reset_only and recording.get("outputActive") is not False:
            raise BridgeError("Stop OBS recording before rebuilding the fixture.")
        if not reset_only:
            await _prepare_collection(obs, config)
        fixture = await match_fixture(obs, config.scene_map)
        return await restore_fixture_state(
            obs, fixture, preview=preview, program=program
        )


async def restore_fixture_state(
    obs: OBSConnection, fixture: MatchedFixture, *, preview: str, program: str = "host"
) -> dict:
    """Restore mapped buses from the director's isolated OBS connection."""
    if program not in {"host", "launch_teaser"} or preview not in SCENE_IDS:
        raise BridgeError("Choose a cleared Program scene and a mapped Preview scene.")
    state = await read_state(obs, fixture)
    clock = asyncio.get_running_loop().time
    # Studio Mode can move the previous Program scene to Preview after a take.
    for bus, target in (("Program", program), ("Preview", preview)):
        field = f"{bus.lower()}_scene_id"
        if state["streaming_active"] is not False:
            raise BridgeError("Stop streaming before restoring the local fixture.")
        if state[field] != target:
            transition_wait = 0.0
            if bus == "Program":
                transition = await obs.request("GetCurrentSceneTransition")
                duration = transition.get("transitionDuration")
                transition_wait = (
                    duration / 1000 + 0.15
                    if type(duration) in (int, float) and 0 <= duration <= 20_000
                    else 0.5
                )
            await obs.request(f"SetCurrent{bus}Scene", fixture.scenes[target].target())
            if transition_wait:
                # OBS can return an idle cursor before the transition starts.
                await asyncio.sleep(transition_wait)
        deadline = clock() + 3
        while True:
            state = await read_state(obs, fixture)
            if state["streaming_active"] is not False:
                raise BridgeError("OBS started streaming during the fixture reset.")
            transition_finished = (
                bus == "Preview"
                or (await obs.request("GetCurrentSceneTransitionCursor")).get(
                    "transitionCursor"
                )
                == 1.0
            )
            if transition_finished and state[field] == target:
                break
            if clock() >= deadline:
                raise BridgeError(
                    f"The OBS fixture did not settle on {target} in {bus}."
                )
            await asyncio.sleep(0.1)
    if state["program_scene_id"] != program:
        raise BridgeError(
            "OBS Program moved away from its target during fixture reset."
        )
    return state


async def _prepare_collection(obs: OBSConnection, config: OBSConfig) -> None:
    collections = await obs.request("GetSceneCollectionList")
    collection = config.scene_map.collection
    if collection not in collections["sceneCollections"]:
        await obs.request("CreateSceneCollection", {"sceneCollectionName": collection})
    elif collection != collections["currentSceneCollectionName"]:
        await obs.request(
            "SetCurrentSceneCollection", {"sceneCollectionName": collection}
        )
    if (await obs.request("GetSceneCollectionList"))[
        "currentSceneCollectionName"
    ] != collection:
        raise BridgeError("OBS did not select the dedicated fixture collection.")

    if not (await obs.request("GetStudioModeEnabled"))["studioModeEnabled"]:
        await obs.request("SetStudioModeEnabled", {"studioModeEnabled": True})

    current = (await obs.request("GetSceneList"))["scenes"]
    names = {item["sceneName"] for item in current}
    video = await obs.request("GetVideoSettings")
    transform = {
        "positionX": 0.0,
        "positionY": 0.0,
        "alignment": 5,
        "boundsType": "OBS_BOUNDS_SCALE_INNER",
        "boundsWidth": video["baseWidth"],
        "boundsHeight": video["baseHeight"],
    }
    for scene in config.scene_map.scenes:
        if scene.name not in names:
            await obs.request("CreateScene", {"sceneName": scene.name})
        slate_name = f"Red Tally Slate · {scene.name}"
        slate_path = files("red_tally.fixtures").joinpath("slates", f"{scene.id}.png")
        slate_file = str(Path(str(slate_path)).resolve(strict=True))
        selector = {"sceneName": scene.name}
        existing = (await obs.request("GetSceneItemList", selector))["sceneItems"]
        if not existing:
            created = await obs.request(
                "CreateInput",
                {
                    **selector,
                    "inputName": slate_name,
                    "inputKind": "image_source",
                    "inputSettings": {"file": slate_file},
                    "sceneItemEnabled": True,
                },
            )
            item_id = created["sceneItemId"]
        else:
            if len(existing) != 1 or existing[0].get("sourceName") != slate_name:
                raise BridgeError(
                    f"Review unexpected sources in the dedicated OBS scene {scene.id}."
                )
            current_input = await obs.request(
                "GetInputSettings", {"inputName": slate_name}
            )
            if current_input.get("inputKind") != "image_source":
                raise BridgeError(
                    f"The dedicated OBS slate {scene.id} must be an Image source."
                )
            item_id = existing[0]["sceneItemId"]
            await obs.request(
                "SetInputSettings",
                {
                    "inputName": slate_name,
                    "inputSettings": {"file": slate_file},
                },
            )
            await obs.request(
                "SetSceneItemEnabled",
                {
                    **selector,
                    "sceneItemId": item_id,
                    "sceneItemEnabled": True,
                },
            )
        await obs.request(
            "SetSceneItemTransform",
            {
                **selector,
                "sceneItemId": item_id,
                "sceneItemTransform": transform,
            },
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prepare or reset the local Red Tally OBS fixture."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset the existing fixture to Host on Program.",
    )
    parser.add_argument("--preview", choices=SCENE_IDS, default="pricing_rehearsal")
    args = parser.parse_args()
    try:
        state = asyncio.run(
            install(OBSConfig.from_env(os.environ), args.preview, reset_only=args.reset)
        )
    except (BridgeError, OSError) as exc:
        parser.exit(1, f"Fixture setup failed. {exc}\n")
    print(json.dumps(state, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
