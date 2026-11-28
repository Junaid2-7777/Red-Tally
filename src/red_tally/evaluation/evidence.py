"""Write the local evidence bundle and a shareable projection."""

import hashlib
import json
import os
import re
import secrets
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

CaseRecord = dict[str, Any]

STATUSES = ("pass", "fail", "inconclusive", "not run")
_IDENTIFIERS = {
    "agent_id",
    "bridge_process_id",
    "correlation_id",
    "cue_id",
    "intent_engine_id",
    "intent_snapshot_id",
    "operation_id",
    "operator_id",
    "previous_task_id",
    "scene_uuid",
    "task_id",
}
_PRIVATE_FIELDS = {"native_tool_name", "profile_tool_names", "reason"}
_ERROR_FIELDS = {"detail", "error"}
_SECRET_ENV = (
    "AGNTID_ACCESS_TOKEN",
    "OBS_WEBSOCKET_PASSWORD",
    "RED_TALLY_BRIDGE_TOKEN",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
)
_SENSITIVE_TEXT = re.compile(
    r"https?://[^\s<>]+|wss?://[^\s<>]+|"
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|"
    r"(?i:Bearer\s+[A-Za-z0-9._~+/-]+=*)|"
    r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def redact_text(value: str | None) -> str | None:
    if not isinstance(value, str):
        return None
    for name in _SECRET_ENV:
        secret = os.getenv(name)
        if secret:
            value = value.replace(secret, "[redacted]")
    return _SENSITIVE_TEXT.sub("[redacted]", value)[:500]


class EvidenceBundle:
    def __init__(self, root: Path, manifest: dict[str, Any]) -> None:
        start = datetime.now(UTC)
        self.run_id = f"{start.strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
        self.directory = root / self.run_id
        self.directory.mkdir(parents=True)
        self.public_directory = self.directory / "redacted"
        self.public_directory.mkdir()
        self._salt = secrets.token_bytes(16)
        self._sequence = 0
        self.manifest = {
            **manifest,
            "schema_version": 1,
            "run_id": self.run_id,
            "started_utc": utc_now(),
        }
        self._cases: list[CaseRecord] = []
        self._write_manifest()
        for filename in ("cases.jsonl", "obs-events.jsonl"):
            (self.directory / filename).touch()
            (self.public_directory / filename).touch()

    @property
    def counts(self) -> dict[str, int]:
        counts = Counter(record["status"] for record in self._cases)
        return {name: counts[name] for name in STATUSES}

    def case(self, record: CaseRecord) -> None:
        self._cases.append(self._append("cases.jsonl", record))

    def observation(self, case_id: str, source: str, data: dict[str, Any]) -> None:
        self._append(
            "obs-events.jsonl", {"case_id": case_id, "source": source, "data": data}
        )

    def finish(self) -> None:
        self.manifest.update(finished_utc=utc_now(), case_counts=self.counts)
        self._write_manifest()
        (self.public_directory / "report.md").write_text(
            self._report(), encoding="utf-8"
        )

    def _write_manifest(self) -> None:
        for directory, data in (
            (self.directory, self.manifest),
            (self.public_directory, self._public(self.manifest)),
        ):
            target = directory / "run-manifest.json"
            temporary = target.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            temporary.replace(target)

    def _append(self, filename: str, data: dict[str, Any]) -> dict[str, Any]:
        self._sequence += 1
        item = {
            **data,
            "run_id": self.run_id,
            "recorded_utc": utc_now(),
            "sequence": self._sequence,
        }
        for directory, record in (
            (self.directory, item),
            (self.public_directory, self._public(item)),
        ):
            with (directory / filename).open(
                "a", encoding="utf-8", newline="\n"
            ) as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return item

    def _public(self, value: Any, field: str = "") -> Any:
        if (
            field in _PRIVATE_FIELDS
            or field in _ERROR_FIELDS
            or field.endswith("_error")
        ):
            return "captured privately" if value else None
        if field in _IDENTIFIERS and isinstance(value, str):
            digest = hashlib.blake2s(
                value.encode("utf-8"), key=self._salt, digest_size=8
            )
            return f"ref-{digest.hexdigest()}"
        if isinstance(value, dict):
            return {key: self._public(item, key) for key, item in value.items()}
        if isinstance(value, list):
            return [self._public(item, field) for item in value]
        if isinstance(value, str):
            return redact_text(value)
        return value

    def _report(self) -> str:
        totals = ", ".join(f"{count} {status}" for status, count in self.counts.items())
        lines = [
            "# Red Tally evaluation",
            "",
            f"Run `{self.run_id}` · {totals}.",
            "",
            "The cases use fixed producer briefs and one AgntID proposal per case.",
            "The OBS observer reads both buses independently. The bridge ledger records forwarded",
            "requests and the write status. The native Reporting export and Program clip can be",
            "attached after reviewing redactions and matching their times and identifiers.",
            "",
            "## Cases",
            "",
        ]
        for record in self._cases:
            case = self._public(record)
            native = case.get("invocation") or {}
            effect = case.get("effect") or {}
            after = case.get("after") or {}
            lines += [
                f"### {case['case_id']} · {case['title']}",
                "",
                f"**{case['status'].capitalize()}** · {case['assessment']}",
                "",
                f"- Producer brief · {case['brief']}",
                f"- Candidate · `{case['operation']}({case['arguments']['scene_id']})`",
                f"- Shortlist · {case.get('visibility', 'unobserved')}",
                f"- Managed invocation · {native.get('outcome', 'unobserved')}",
                f"- Bridge write receipts · {effect.get('received_writes', 'unobserved')}",
                (
                    f"- OBS after · Preview `{after.get('preview_scene_id', 'unobserved')}`, "
                    f"Program `{after.get('program_scene_id', 'unobserved')}`"
                ),
                "",
            ]
            if code := native.get("native_code"):
                lines[-1:] = [f"- Native decision code · `{code}`", ""]
        lines += self._cue_linkage()
        return "\n".join(lines)

    def _cue_linkage(self) -> list[str]:
        cases = {case["case_id"]: self._public(case) for case in self._cases}
        withdrawn = cases.get("D1")
        fresh = cases.get("D2")
        if not withdrawn or not fresh or not withdrawn.get("withdrawn_locally"):
            return []
        closed = (withdrawn.get("close") or {}).get("acknowledged")
        return [
            "## Cue linkage",
            "",
            (
                f"- Red Tally recorded withdrawal of cue revision {withdrawn['cue_revision']} "
                f"under task `{withdrawn.get('task_id')}`."
            ),
            f"- SDK task close acknowledgment · {closed if closed is not None else 'unavailable'}",
            f"- Fresh-case task · `{fresh.get('task_id') or 'unobserved'}`",
            (
                f"- Fresh-case bridge operation · "
                f"`{(fresh.get('invocation') or {}).get('operation_id') or 'unobserved'}`"
            ),
            "",
            "Red Tally provides the cue revision and its task reference. Use the reviewed AgntID",
            "Reporting export to check whether the native trace exposes that same cue link.",
            "",
        ]
