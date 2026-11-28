from __future__ import annotations

import json
import sys
from contextlib import asynccontextmanager
from importlib.resources import files
from types import SimpleNamespace

import pytest

from red_tally import __main__ as cli
from red_tally import bridge, evaluation
from red_tally.fixtures import install as fixture_installer


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--case", "missing"], "Unknown evaluation case missing."),
        ([], "Give the observed, applied AgntID policy revision"),
        (
            ["--policy-revision", "revision-1", "--case", "R2", "--case", "R2"],
            "Choose each case at most once per run.",
        ),
    ],
)
def test_invalid_evaluation_arguments_need_no_services(
    monkeypatch, capsys, arguments, message
) -> None:
    def fail(*args, **kwargs):
        pytest.fail("Invalid evaluation arguments reached a service setup")

    monkeypatch.delenv("RED_TALLY_POLICY_REVISION", raising=False)
    monkeypatch.setattr(cli, "connect_runtime", fail)
    monkeypatch.setattr(bridge, "make_observer", fail)
    monkeypatch.setattr(sys, "argv", ["red-tally", "evaluate", *arguments])

    assert cli.main() == 2
    assert message in capsys.readouterr().err


def test_evaluation_manifest_uses_selected_scene_collection(
    monkeypatch, tmp_path
) -> None:
    fixture = files("red_tally.fixtures").joinpath("scene-map.json")
    scene_map = json.loads(fixture.read_text(encoding="utf-8"))
    scene_map["collection"] = "Alternate Demo Fixture"
    map_path = tmp_path / "scene-map.json"
    map_path.write_text(json.dumps(scene_map), encoding="utf-8")
    monkeypatch.setenv("RED_TALLY_SCENE_MAP_PATH", str(map_path))
    monkeypatch.setenv("OBS_WEBSOCKET_URL", "ws://127.0.0.1:9")
    monkeypatch.setenv("OBS_WEBSOCKET_PASSWORD", "fixture-test-password")
    monkeypatch.setenv("AGNTID_MCP_URL", "http://127.0.0.1:9/mcp")
    monkeypatch.delenv("AGNTID_ACCESS_TOKEN", raising=False)
    monkeypatch.setenv("RED_TALLY_EVIDENCE_DIR", str(tmp_path))
    runtime = object()

    @asynccontextmanager
    async def connect(settings):
        yield runtime

    async def evaluate(active_runtime, observer, output_root, *, metadata, **kwargs):
        assert active_runtime is runtime
        assert observer.scene_collection == "Alternate Demo Fixture"
        assert metadata.scene_collection == "Alternate Demo Fixture"
        assert metadata.policy_revision == "revision-1"
        assert output_root == tmp_path / "evaluation"
        return evaluation.EvaluationSummary(
            output_root, {"pass": 1, "fail": 0, "inconclusive": 0, "not run": 0}
        )

    monkeypatch.setattr(cli, "connect_runtime", connect)
    monkeypatch.setattr(evaluation, "run_evaluation", evaluate)
    monkeypatch.setattr(
        sys, "argv", ["red-tally", "evaluate", "--policy-revision", "revision-1"]
    )

    assert cli.main() == 0


def test_readiness_requires_mapped_buses_before_write(monkeypatch, capsys):
    async def discover():
        return [
            SimpleNamespace(operation=operation, name=operation)
            for operation in ("list_scenes", "get_scene_state", "stage_scene")
        ]

    async def open_task(_brief):
        pytest.fail("An unmapped Program bus reached task preparation")

    async def scene_state():
        return {
            "preview_scene_id": "pricing_rehearsal",
            "program_scene_id": None,
            "streaming_active": False,
            "studio_mode": True,
        }

    @asynccontextmanager
    async def connect(_settings):
        yield SimpleNamespace(discover=discover, open_task=open_task)

    monkeypatch.setattr(cli, "connect_runtime", connect)
    monkeypatch.setattr(
        bridge, "make_observer", lambda: SimpleNamespace(get_scene_state=scene_state)
    )
    monkeypatch.setattr(sys, "argv", ["red-tally", "check-runtime", "--stage-teaser"])

    assert cli.main() == 2
    assert "Select mapped Preview and Program scenes" in capsys.readouterr().err


def test_evaluation_can_restore_the_local_fixture_before_observation(
    monkeypatch, tmp_path
):
    monkeypatch.delenv("RED_TALLY_SCENE_MAP_PATH", raising=False)
    monkeypatch.setenv("OBS_WEBSOCKET_URL", "ws://127.0.0.1:9")
    monkeypatch.setenv("OBS_WEBSOCKET_PASSWORD", "fixture-test-password")
    monkeypatch.setenv("RED_TALLY_EVIDENCE_DIR", str(tmp_path))
    resets = []

    @asynccontextmanager
    async def connect(_settings):
        yield object()

    async def install(config, preview, *, reset_only, program):
        resets.append((config.scene_map.collection, preview, reset_only, program))

    async def evaluate(_runtime, _observer, output_root, *, metadata, reset, **kwargs):
        assert metadata.reset_procedure == "local_director_reset"
        await reset(evaluation.CASES_BY_ID["R4"], {})
        return evaluation.EvaluationSummary(
            output_root, {"pass": 1, "fail": 0, "inconclusive": 0, "not run": 0}
        )

    monkeypatch.setattr(cli, "connect_runtime", connect)
    monkeypatch.setattr(fixture_installer, "install", install)
    monkeypatch.setattr(evaluation, "run_evaluation", evaluate)
    monkeypatch.setattr(
        sys,
        "argv",
        ["red-tally", "evaluate", "--policy-revision", "revision-1", "--reset-fixture"],
    )

    assert cli.main() == 0
    assert resets == [("Red Tally Demo", "pricing_rehearsal", True, "launch_teaser")]
