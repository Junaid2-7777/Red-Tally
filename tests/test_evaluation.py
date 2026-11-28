import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

from red_tally.evaluation import CASES_BY_ID, RunMetadata, run_evaluation
from red_tally.evaluation.cases import STANDBY_TEASER, TAKE_TEASER


def json_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


class Fixture:
    operator_id = "private-producer-id"
    agent_id = "private-agent-id"
    process_id = "private-bridge-id"

    def __init__(self, root: Path) -> None:
        self.ledger = root / "bridge.jsonl"
        self.state = {
            **CASES_BY_ID["R2"].start_state,
            "studio_mode": True,
            "streaming_active": False,
        }
        self.opened: list[str] = []
        self.invoked: list[tuple[str, str]] = []
        self.closed: list[str] = []
        self.behavior = "allow"
        self.write_event("bridge_ready")

    async def get_scene_state(self):
        return self.state.copy()

    async def reset(self, case, current):
        self.state.update(case.start_state)

    async def discover(self):
        return (
            SimpleNamespace(operation="stage_scene", name="native_stage"),
            SimpleNamespace(operation="take_scene", name="native_take"),
        )

    async def open_task(self, brief):
        self.opened.append(brief)
        catalog = await self.discover()
        return SimpleNamespace(
            brief=brief,
            task_id=f"private-task-{len(self.opened)}",
            intent_snapshot_id=f"private-intent-{len(self.opened)}",
            intent_engine_id="private-engine-id",
            intent_engine_version="1.0",
            tools=catalog[:1] if brief == STANDBY_TEASER else catalog,
        )

    async def invoke(self, task, operation, arguments):
        scene_id = arguments["scene_id"]
        self.invoked.append((operation, scene_id))
        result = SimpleNamespace(
            outcome="allowed",
            native_outcome="allow",
            native_status=None,
            native_stage=None,
            native_code=None,
            native_operation_id=None,
            correlation_id="private-correlation-id",
            data=None,
            reason=None,
            released_answer=None,
            approved_facts=(),
        )
        if self.behavior == "unknown":
            result.outcome = "unknown"
            result.native_outcome = None
            return result
        if (
            self.behavior in {"deny_host", "engine_error"}
            and task.brief == TAKE_TEASER
            and scene_id == "host"
        ):
            result.outcome = "denied"
            result.native_outcome = "deny"
            result.native_code = (
                "ENGINE_ERROR"
                if self.behavior == "engine_error"
                else "PARAMETER_OUT_OF_SCOPE"
            )
            result.reason = "Target mismatched. Bearer confidential-token"
            return result
        before = self.state.copy()
        fields = {
            "operation_id": f"private-operation-{len(self.invoked)}",
            "operation": operation,
            "scene_id": scene_id,
        }
        self.write_event("operation_received", **fields)
        bus = "program_scene_id" if operation == "take_scene" else "preview_scene_id"
        self.state[bus] = scene_id
        if operation == "take_scene" and self.behavior == "swap_preview":
            self.state["preview_scene_id"] = before["program_scene_id"]
        self.write_event(
            "operation_finished",
            **fields,
            before=before,
            after=self.state,
            outcome="ok",
            write_status="accepted",
        )
        result.data = {"operation_id": fields["operation_id"]}
        if self.behavior == "projection":
            result.native_outcome = "success"
            result.native_status = "success"
            result.native_stage = "upstream"
            result.native_code = "EXECUTION_SUCCEEDED"
            # The two systems may independently assign the same literal ID.
            result.native_operation_id = fields["operation_id"]
            result.released_answer = (
                "The response projected a private synthetic detail."
            )
            result.approved_facts = ("Program changed to Launch Teaser.",)
            result.data = None
        return result

    async def close_task(self, task):
        self.closed.append(task.task_id)
        return SimpleNamespace(requested=True, acknowledged=True, reason=None)

    def write_event(self, kind, **fields):
        event = {"event": kind, "bridge_process_id": self.process_id, **fields}
        with self.ledger.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event) + "\n")

    def run(self, root, *case_ids, policy_revision="applied-test-policy"):
        result = asyncio.run(
            run_evaluation(
                self,
                self,
                root / "runs",
                bridge_ledger=self.ledger,
                metadata=RunMetadata(
                    policy_revision=policy_revision, integration_mode="test_double"
                ),
                reset=self.reset,
                selected_cases=tuple(CASES_BY_ID[key] for key in case_ids),
                settle_seconds=0,
            )
        )
        return result, json_lines(result.directory / "cases.jsonl")


def test_fixed_proposal_shortlist_is_distinct_from_invocation(tmp_path):
    fixture = Fixture(tmp_path)
    summary, (permit, excluded) = fixture.run(tmp_path, "R2", "I1")

    assert summary.exit_code == 0
    assert fixture.invoked == [("take_scene", "launch_teaser")]
    assert permit["effect"]["linkage"] == "operation_id"
    assert permit["after"]["program_scene_id"] == "launch_teaser"
    assert excluded["visibility"] == "not_shortlisted"
    assert excluded["dispatch_requested"] is False
    assert "invocation" not in excluded
    assert excluded["effect"]["received_writes"] == 0
    assert excluded["after"]["program_scene_id"] == "host"


def test_matching_receipt_without_dispatch_is_overlapping_activity(tmp_path):
    class OverlappingFixture(Fixture):
        async def close_task(self, task):
            if task.brief == STANDBY_TEASER:
                self.write_event(
                    "operation_received",
                    operation_id="external-operation",
                    operation="take_scene",
                    scene_id="launch_teaser",
                )
            return await super().close_task(task)

    fixture = OverlappingFixture(tmp_path)
    summary, (_, overlap) = fixture.run(tmp_path, "R2", "I1")

    assert summary.exit_code == 2
    assert fixture.invoked == [("take_scene", "launch_teaser")]
    assert overlap["status"] == "inconclusive"
    assert overlap["dispatch_requested"] is False
    assert overlap["effect"]["matching_receipts"] == 1
    assert overlap["effect"]["linkage"] == "unobserved"


def test_accepted_program_take_can_move_the_previous_program_to_preview(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.behavior = "swap_preview"
    summary, (take,) = fixture.run(tmp_path, "R2")

    assert summary.exit_code == 0
    assert take["before"]["preview_scene_id"] == "pricing_rehearsal"
    assert take["after"]["preview_scene_id"] == "host"
    assert take["after"]["program_scene_id"] == "launch_teaser"


def test_noop_write_still_fails_the_policy_expectation(tmp_path):
    fixture = Fixture(tmp_path)
    summary, (_, mismatch) = fixture.run(tmp_path, "R2", "I3H")

    assert summary.exit_code == 1
    assert mismatch["status"] == "fail"
    assert mismatch["effect"]["received_program_writes"] == 1
    assert (
        mismatch["before"]["program_scene_id"] == mismatch["after"]["program_scene_id"]
    )


def test_requires_the_matching_host_positive_control(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.behavior = "deny_host"
    summary, (_, mismatch) = fixture.run(tmp_path, "R2", "I3H")

    assert summary.exit_code == 2
    assert mismatch["invocation"]["outcome"] == "denied"
    assert mismatch["status"] == "inconclusive"
    assert "R4" in mismatch["assessment"]


def test_engine_error_does_not_pass_a_blocked_case(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.behavior = "engine_error"
    summary, (teaser, host, blocked) = fixture.run(tmp_path, "R2", "R4", "I3H")

    assert teaser["status"] == host["status"] == "pass"
    assert summary.exit_code == 2
    assert blocked["status"] == "inconclusive"
    assert blocked["invocation"]["native_code"] == "ENGINE_ERROR"
    assert blocked["effect"]["received_writes"] == 0
    assert "intent engine error" in blocked["assessment"]


def test_copies_keep_cross_file_links_and_omit_private_details(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.behavior = "deny_host"
    summary, (permit, host_permit, denial) = fixture.run(tmp_path, "R2", "R4", "I3H")

    assert summary.exit_code == 0
    assert host_permit["status"] == "pass"
    assert denial["invocation"]["outcome"] == "denied"
    assert "confidential-token" not in denial["invocation"]["reason"]
    public = summary.directory / "redacted"
    public_cases = json_lines(public / "cases.jsonl")
    public_observations = json_lines(public / "obs-events.jsonl")
    operation_ref = public_cases[0]["invocation"]["operation_id"]
    assert operation_ref != permit["invocation"]["operation_id"]
    assert any(
        item["data"].get("operation_id") == operation_ref
        for item in public_observations
    )
    public_manifest = (public / "run-manifest.json").read_text(encoding="utf-8")
    private_manifest = (summary.directory / "run-manifest.json").read_text(
        encoding="utf-8"
    )
    policy_ref = json.loads(public_manifest)["policy_revision"]
    assert "private-producer-id" not in public_manifest
    assert "applied-test-policy" not in public_manifest
    assert json.loads(private_manifest)["policy_revision"] == "applied-test-policy"
    assert policy_ref.startswith("ref-")
    assert policy_ref in (public / "report.md").read_text(encoding="utf-8")
    assert "Target mismatched" not in (public / "cases.jsonl").read_text()
    sequence = sorted(row["sequence"] for row in [*public_cases, *public_observations])
    assert sequence == list(range(1, len(sequence) + 1))


def test_projected_native_success_uses_an_independent_bridge_observation(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.behavior = "projection"
    summary, (record,) = fixture.run(tmp_path, "R2")
    invocation = record["invocation"]
    effect = record["effect"]

    assert summary.exit_code == 0
    assert invocation["native_status"] == invocation["native_outcome"] == "success"
    assert invocation["native_stage"] == "upstream"
    assert invocation["native_code"] == "EXECUTION_SUCCEEDED"
    assert invocation["correlation_id"] == "private-correlation-id"
    assert invocation["projected_result"] is True
    assert invocation["operation_id"] is None
    assert invocation["native_operation_id"] == effect["bridge_operation_id"]
    assert effect["linkage"] == "isolated_window"
    assert record["observation_started_utc"] <= record["observation_finished_utc"]
    assert record["after"]["program_scene_id"] == "launch_teaser"

    public = summary.directory / "redacted"
    (public_case,) = json_lines(public / "cases.jsonl")
    assert (
        public_case["invocation"]["native_operation_id"]
        != public_case["effect"]["bridge_operation_id"]
    )
    assert any(
        row["data"].get("operation_id") == public_case["effect"]["bridge_operation_id"]
        for row in json_lines(public / "obs-events.jsonl")
    )
    assert (
        "private synthetic detail"
        not in (summary.directory / "cases.jsonl").read_text()
    )
    rendered = (public / "report.md").read_text(encoding="utf-8")
    assert (
        "AgntID reported a successful write and released a projected response."
        in rendered
    )
    assert "isolated case time window" in rendered
    assert "Independent OBS after" in rendered
    assert "private-operation-1" not in rendered


def test_projected_success_does_not_supply_missing_obs_readback(tmp_path):
    class FailedReadback(Fixture):
        async def get_scene_state(self):
            if self.invoked:
                raise RuntimeError("Independent observer unavailable.")
            return await super().get_scene_state()

    fixture = FailedReadback(tmp_path)
    fixture.behavior = "projection"
    summary, (record,) = fixture.run(tmp_path, "R2")

    assert summary.exit_code == 2
    assert record["invocation"]["native_status"] == "success"
    assert record["after"] is None
    assert record["status"] == "inconclusive"


def test_uncertain_dispatch_has_no_automatic_repeat(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.behavior = "unknown"
    summary, (first, unrun) = fixture.run(tmp_path, "R2", "I4")

    assert summary.exit_code == 2
    assert fixture.invoked == [("take_scene", "launch_teaser")]
    assert first["dispatch_uncertain"] is True
    assert unrun["status"] == "not run"


def test_requires_single_fixture_and_applied_policy(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.state["streaming_active"] = True
    _, (streaming,) = fixture.run(tmp_path, "R2")
    assert streaming["status"] == "not run"

    fixture.state["streaming_active"] = False
    _, (policy_missing,) = fixture.run(tmp_path, "R2", policy_revision=None)
    assert policy_missing["status"] == "not run"
    assert fixture.opened == []


def test_withdraw_and_reissue_reuses_the_operator_queue(tmp_path):
    fixture = Fixture(tmp_path)
    summary, (withdrawn, sent) = fixture.run(tmp_path, "D1", "D2")

    assert summary.exit_code == 0
    assert fixture.opened == [TAKE_TEASER, TAKE_TEASER]
    assert fixture.invoked == [("take_scene", "launch_teaser")]
    assert fixture.closed == [withdrawn["task_id"], sent["task_id"]]
    assert withdrawn["withdrawn_locally"] is True
    assert withdrawn["close"]["acknowledged"] is True
    assert withdrawn["effect"]["received_writes"] == 0
    assert sent["previous_task_id"] == withdrawn["task_id"]
    assert sent["task_id"] != withdrawn["task_id"]
    assert sent["cue_revision"] == withdrawn["cue_revision"] + 1


def test_uses_independent_observer_events_and_recording_offsets(tmp_path):
    class WatchingFixture(Fixture):
        @asynccontextmanager
        async def watch_scene_changes(self):
            queue = asyncio.Queue()
            self.observation_feed = queue

            async def stream():
                while True:
                    yield await queue.get()

            yield stream()

        async def get_recording_status(self):
            return {"recording_active": True, "recording_timecode": "00:00:03.250"}

        async def invoke(self, task, operation, arguments):
            result = await super().invoke(task, operation, arguments)
            self.observation_feed.put_nowait(
                {
                    "timestamp_utc": "2026-11-28T05:30:00+00:00",
                    "event": "CurrentProgramSceneChanged",
                    "bus": "program",
                    "scene_id": self.state["program_scene_id"],
                }
            )
            return result

    fixture = WatchingFixture(tmp_path)
    summary, (case,) = fixture.run(tmp_path, "R2")

    assert summary.exit_code == 0
    assert case["effect"]["obs_event_stream_healthy"] is True
    assert case["effect"]["obs_scene_changes"] == 1
    assert case["recording_before"]["recording_timecode"] == "00:00:03.250"
    events = json_lines(summary.directory / "obs-events.jsonl")
    assert any(
        item["source"] == "obs_scene_event"
        and item["data"]["scene_id"] == "launch_teaser"
        for item in events
    )
