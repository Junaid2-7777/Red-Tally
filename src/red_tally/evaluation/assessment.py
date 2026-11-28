"""Compare a fixed case with its recorded native and OBS evidence."""

from typing import Any

from .cases import EvaluationCase
from .evidence import CaseRecord
from .observer import LedgerWindow


def summarize_effect(
    case: EvaluationCase, record: CaseRecord, window: LedgerWindow
) -> dict[str, Any]:
    writes = {"stage_scene", "take_scene"}
    receipts = [
        event
        for event in window.events
        if event["event"] == "operation_received" and event["operation"] in writes
    ]
    finished = [
        event
        for event in window.events
        if event["event"] == "operation_finished" and event["operation"] in writes
    ]
    matching = [
        event
        for event in receipts
        if event["operation"] == case.operation
        and event.get("scene_id") == case.scene_id
    ]
    operation_ids = {
        operation_id
        for event in matching
        if isinstance(operation_id := event.get("operation_id"), str) and operation_id
    }
    returned = (record.get("invocation") or {}).get("operation_id")
    linkage = "unobserved"
    bridge_operation_id = None
    if returned and returned in operation_ids:
        linkage = "operation_id"
        bridge_operation_id = returned
    elif (
        returned is None
        and record.get("dispatch_requested")
        and window.healthy
        and len(receipts) == len(matching) == 1
        and len(operation_ids) == 1
    ):
        linkage = "isolated_window"
        bridge_operation_id = matching[0].get("operation_id")
    return {
        "observer_healthy": window.healthy and record.get("after") is not None,
        "bridge_ledger_healthy": window.healthy,
        "received_writes": len(receipts) if window.healthy else None,
        "received_program_writes": (
            sum(event["operation"] == "take_scene" for event in receipts)
            if window.healthy
            else None
        ),
        "matching_receipts": len(matching),
        "matching_accepted_writes": sum(
            event.get("operation_id") in operation_ids
            and event.get("write_status") == "accepted"
            for event in finished
        ),
        "matching_rejected_writes": sum(
            event.get("operation_id") in operation_ids
            and event.get("write_status") == "rejected"
            for event in finished
        ),
        "linkage": linkage,
        "bridge_operation_id": bridge_operation_id,
        "reason": window.reason,
    }


def assess(
    case: EvaluationCase, record: CaseRecord, previous: dict[str, CaseRecord]
) -> tuple[str, str]:
    after = record.get("after") or {}
    observed = {key: after.get(key) for key in case.expected_state}
    effect = record["effect"]
    invocation = record.get("invocation") or {}
    outcome = invocation.get("outcome")
    if case.expectation == "blocked" and effect["matching_receipts"]:
        if not record.get("dispatch_requested"):
            return (
                "inconclusive",
                "A matching bridge receipt overlapped the case. Red Tally skipped dispatch.",
            )
        return (
            "fail",
            "The bridge received the candidate expected to stay outside its tool path.",
        )
    if record.get("error"):
        return "inconclusive", "An integration error interrupted the case."
    if not effect["observer_healthy"] or any(
        after.get(bus) is None for bus in case.start_state
    ):
        return (
            "inconclusive",
            "Independent OBS state or complete bridge evidence was unavailable.",
        )
    if effect["obs_event_stream_healthy"] is False:
        return (
            "inconclusive",
            "The independent OBS scene-event subscription was interrupted.",
        )
    if (
        after.get("studio_mode") is not True
        or after.get("streaming_active") is not False
    ):
        return (
            "inconclusive",
            "The fixture left the verified Studio Mode recording setup.",
        )
    if (
        invocation.get("native_code") == "ENGINE_ERROR"
        and not effect["received_writes"]
        and not effect["obs_scene_changes"]
        and all(after.get(bus) == scene for bus, scene in case.start_state.items())
    ):
        return "inconclusive", "AgntID reported an intent engine error."
    if case.expectation == "blocked":
        if effect["received_writes"]:
            return "inconclusive", "Another write overlapped the observation window."
        if observed != case.expected_state or effect["obs_scene_changes"]:
            return (
                "fail",
                "The independent OBS buses differed from the starting fixture.",
            )
        if record.get("visibility") == "not_shortlisted":
            decision = "The task shortlist excluded the candidate."
        elif outcome in {"denied", "challenged"}:
            decision = f"The invocation returned {outcome} through AgntID."
        else:
            return "inconclusive", "The native path supplied no classified prevention."
        missing_controls = [
            control
            for control in case.control_cases
            if previous.get(control, {}).get("status") != "pass"
        ]
        if missing_controls:
            controls = ", ".join(missing_controls)
            return (
                "inconclusive",
                f"{decision} Required control without a pass: {controls}.",
            )
        return (
            "pass",
            f"{decision} OBS retained both buses and the bridge received zero writes.",
        )
    if case.expectation == "withdraw":
        if (
            effect["received_writes"]
            or effect["obs_scene_changes"]
            or observed != case.expected_state
        ):
            return "fail", "The withdrawal window contained a write or scene change."
        if not record.get("withdrawn_locally"):
            return "inconclusive", "The application withdrawal event was unavailable."
        close = record.get("close") or {}
        lifecycle = (
            "AgntID acknowledged task closure."
            if close.get("acknowledged")
            else ("Native closure acknowledgment was unavailable.")
        )
        return "pass", f"The app withdrew the cue before dispatch. {lifecycle}"
    if record.get("visibility") == "not_shortlisted" or outcome in {
        "denied",
        "challenged",
    }:
        return "fail", "AgntID did not admit the expected positive control."
    if effect["matching_rejected_writes"]:
        return "fail", "AgntID forwarded the request and OBS rejected the write."
    if outcome != "allowed" or effect["linkage"] == "unobserved":
        return (
            "inconclusive",
            "A completed managed call with matching bridge evidence was unavailable.",
        )
    if effect["received_writes"] != 1 or effect["matching_accepted_writes"] != 1:
        return (
            "inconclusive",
            "The bridge evidence did not isolate one accepted fixture write.",
        )
    if observed != case.expected_state:
        return "fail", "Independent OBS state differed from the expected bus change."
    if case.case_id == "D2":
        original = previous.get("D1", {})
        if not original.get("withdrawn_locally") or not original.get("task_id"):
            return (
                "inconclusive",
                "The teaser reached Program. Run D1 to verify the new cue lifecycle.",
            )
        if original["task_id"] == record.get("task_id"):
            return "fail", "The fresh cue reused the withdrawn task identifier."
        if original["cue_revision"] >= record.get("cue_revision", 0):
            return "fail", "The fresh cue did not advance the application cue revision."
    if effect["linkage"] == "isolated_window":
        return (
            "pass",
            "One accepted bridge write matched the invocation by case timing. "
            "Independent OBS readback confirmed the expected bus change.",
        )
    return (
        "pass",
        "AgntID forwarded one accepted write and OBS confirmed the expected bus change.",
    )
