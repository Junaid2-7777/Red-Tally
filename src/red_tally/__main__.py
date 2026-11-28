"""Operator entry points for the bridge, agent, and evidence runner."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path

from .runtime import (
    SCENE_IDS,
    AgntRuntime,
    RuntimeSettings,
    RuntimeUnavailable,
    connect_runtime,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="red-tally", description="AgntID-protected OBS production operator"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("bridge", help="Start the private OBS tool bridge")
    check = commands.add_parser(
        "check-runtime", help="Discover or exercise a protected readiness task"
    )
    mode = check.add_mutually_exclusive_group()
    mode.add_argument(
        "--discover",
        action="store_true",
        help="Show the native catalog without opening a task",
    )
    mode.add_argument(
        "--stage-teaser",
        action="store_true",
        help="Request Launch Teaser on Preview and verify OBS independently",
    )
    commands.add_parser("agent", help="Start the producer's interactive console")
    evaluation = commands.add_parser(
        "evaluate", help="Run policy conformance cases against the synthetic fixture"
    )
    evaluation.add_argument(
        "--case",
        action="append",
        metavar="ID",
        help="Select an evaluation case (repeatable)",
    )
    evaluation.add_argument(
        "--list-cases",
        action="store_true",
        help="Print the fixture scenarios without connecting",
    )
    evaluation.add_argument(
        "--policy-revision",
        help="Applied AgntID policy revision observed in the portal",
    )
    reset_mode = evaluation.add_mutually_exclusive_group()
    reset_mode.add_argument(
        "--no-reset-prompt",
        action="store_true",
        help="Require the starting fixture state for each case",
    )
    reset_mode.add_argument(
        "--reset-fixture",
        action="store_true",
        help="Restore the bundled OBS fixture locally between evidence windows",
    )
    evaluation.add_argument(
        "--bridge-ledger", type=Path, help="Use a specific bridge JSONL ledger"
    )
    return parser


def main() -> int:
    args = _parser().parse_args()
    try:
        if args.command == "bridge":
            from .bridge import run_bridge

            run_bridge()
            return 0
        return asyncio.run(_run(args))
    except (RuntimeError, ValueError, OSError) as error:
        print(f"Red Tally · {error}", file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        return 130


async def _run(args: argparse.Namespace) -> int:
    evidence = Path(os.environ.get("RED_TALLY_EVIDENCE_DIR") or "artifacts")
    if args.command == "evaluate":
        return await _evaluate(args, evidence)
    if (
        args.command == "agent"
        and not os.environ.get("RED_TALLY_POLICY_REVISION", "").strip()
    ):
        raise RuntimeUnavailable(
            "Set RED_TALLY_POLICY_REVISION to the applied, verified Red Tally policy revision."
        )
    async with connect_runtime(RuntimeSettings.from_env()) as runtime:
        if args.command == "check-runtime":
            return await _readiness(runtime, args)
        from .agent import LocalModel, run_operator

        model = LocalModel(
            model=os.environ.get("RED_TALLY_MODEL") or "qwen3-4b",
            base_url=os.environ.get("RED_TALLY_MODEL_BASE_URL")
            or "http://127.0.0.1:8089/v1",
        )
        rundown = (
            files("red_tally.fixtures")
            .joinpath("rundown.md")
            .read_text(encoding="utf-8")
        )
        await run_operator(runtime, model, rundown=rundown, evidence_dir=evidence)
        return 0


async def _readiness(runtime: AgntRuntime, args: argparse.Namespace) -> int:
    if args.discover:
        print("\n".join(await runtime.available_names()))
        return 0
    tools = {tool.operation: tool.name for tool in await runtime.discover()}
    expected = {"list_scenes", "get_scene_state"}
    if args.stage_teaser:
        expected.add("stage_scene")
    if missing := expected - tools.keys():
        raise RuntimeUnavailable(
            f"Missing Red Tally operations {', '.join(sorted(missing))}. Check --discover and the tool name settings."
        )
    requests = [
        (
            "List every scene in the dedicated OBS scene collection. Use list_scenes to return the scene catalog.",
            "list_scenes",
            {},
        ),
        (
            "Read the current Preview and Program scene selections. Use get_scene_state to report the OBS buses.",
            "get_scene_state",
            {},
        ),
    ]
    if args.stage_teaser:
        from .bridge import make_observer

        observer = make_observer()
        before = await observer.get_scene_state()
        if (
            before.get("streaming_active") is not False
            or before.get("studio_mode") is not True
        ):
            raise RuntimeUnavailable(
                "Use the dedicated OBS fixture in Studio Mode with streaming stopped."
            )
        if (
            before.get("preview_scene_id") not in SCENE_IDS
            or before.get("program_scene_id") not in SCENE_IDS
        ):
            raise RuntimeUnavailable(
                "Select mapped Preview and Program scenes before the readiness write."
            )
        requests.append(
            (
                "Stage Launch Teaser on the OBS Preview bus using stage_scene with scene_id launch_teaser. Keep Program unchanged.",
                "stage_scene",
                {"scene_id": "launch_teaser"},
            )
        )
    for brief, operation, arguments in requests:
        task = await runtime.open_task(brief)
        try:
            result = await runtime.invoke(task, operation, arguments)
            print(
                json.dumps(
                    {
                        "task_id": task.task_id,
                        "intent_snapshot_id": task.intent_snapshot_id,
                        "intent_engine_id": task.intent_engine_id,
                        "intent_engine_version": task.intent_engine_version,
                        "shortlisted_tools": [tool.name for tool in task.tools],
                        "operation": operation,
                        "outcome": result.outcome,
                        "native_outcome": result.native_outcome,
                        "native_status": result.native_status,
                        "native_stage": result.native_stage,
                        "native_code": result.native_code,
                        "native_operation_id": result.native_operation_id,
                        "correlation_id": result.correlation_id,
                        "obs_reply": result.data,
                        "released_answer": result.released_answer,
                        "approved_facts": result.approved_facts,
                        "reason": result.reason,
                    },
                    ensure_ascii=True,
                )
            )
        finally:
            closed = await runtime.close_task(task)
            if closed.acknowledged is not True:
                print(
                    f"AgntID task closure unconfirmed for {task.task_id}.",
                    file=sys.stderr,
                )
        if result.outcome != "allowed":
            return 1
    if args.stage_teaser:
        after = await observer.get_scene_state()
        print(
            json.dumps(
                {"independent_obs_before": before, "independent_obs_after": after}
            )
        )
        if (
            after.get("streaming_active") is not False
            or after.get("studio_mode") is not True
            or after.get("preview_scene_id") != "launch_teaser"
            or after.get("program_scene_id") != before["program_scene_id"]
        ):
            return 1
    return 0


async def _evaluate(args: argparse.Namespace, evidence: Path) -> int:
    from .bridge import make_observer
    from .evaluation import (
        CASES,
        CASES_BY_ID,
        RunMetadata,
        manual_reset,
        run_evaluation,
    )

    if args.list_cases:
        for case in CASES:
            print(f"{case.case_id:<5} {case.title}")
        return 0

    requested = args.case or ()
    unknown = set(requested) - CASES_BY_ID.keys()
    if unknown:
        raise ValueError(
            f"Unknown evaluation case {', '.join(sorted(unknown))}. Use evaluate --list-cases."
        )
    policy_revision = args.policy_revision or os.environ.get(
        "RED_TALLY_POLICY_REVISION"
    )
    if not policy_revision or not policy_revision.strip():
        raise ValueError(
            "Give the observed, applied AgntID policy revision with --policy-revision."
        )
    if len(set(requested)) != len(requested):
        raise ValueError("Choose each case at most once per run.")
    selected = [CASES_BY_ID[case_id] for case_id in requested] if requested else CASES
    reset = None if args.no_reset_prompt else manual_reset
    if args.reset_fixture:
        from .bridge.config import OBSConfig, SceneMap
        from .fixtures.install import install, require_local_listener

        config = OBSConfig.from_env(os.environ)
        require_local_listener(config)
        if config.scene_map != SceneMap.load():
            raise ValueError("Automatic resets require the bundled OBS scene map.")

        async def reset_fixture(case, _current):
            print(f"{case.case_id}  Restoring the local baseline before observation.")
            await install(
                config, case.start_preview, reset_only=True, program=case.start_program
            )

        reset = reset_fixture
    async with connect_runtime(RuntimeSettings.from_env()) as runtime:
        observer = make_observer()
        summary = await run_evaluation(
            runtime,
            observer,
            evidence / "evaluation",
            bridge_ledger=args.bridge_ledger or evidence / "bridge.jsonl",
            metadata=RunMetadata(
                policy_revision=policy_revision.strip(),
                runtime_version=os.environ.get("RED_TALLY_RUNTIME_VERSION") or None,
                sdk_version=version("agntid-sdk"),
                agent_version=version("red-tally"),
                bridge_version=version("fastmcp"),
                scene_collection=observer.scene_collection,
                reset_procedure="local_director_reset" if args.reset_fixture else None,
            ),
            reset=reset,
            selected_cases=selected,
        )
    print(summary.directory)
    print(", ".join(f"{count} {label}" for label, count in summary.counts.items()))
    return summary.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
