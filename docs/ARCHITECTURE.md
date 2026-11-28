# Architecture

This document specifies the proposed implementation. The repository starts with the handoff only. Confirm vendor versions, deployment details, and policy behavior during the integration milestones in [BUILD-ROADMAP.md](BUILD-ROADMAP.md).

## System and trust boundaries

```mermaid
flowchart LR
    producer["Producer"] --> runner["Python agent runner"]
    runner --> model["Tool-capable model"]
    model --> runner
    runner -->|"Task context and typed tool calls"| runtime["AgntID runtime"]
    runtime -->|"Authorized MCP execution"| bridge["Private FastMCP bridge"]
    bridge -->|"OBS WebSocket"| obs["OBS Studio"]
    obs --> preview["Crew Preview"]
    obs --> program["Program and local recording"]
    runner --> evidence["Redacted run evidence"]
    bridge --> evidence
```

- The **agent runner** takes producer input through a trusted local operator session, opens a task with AgntID, gets the task's tool catalog, offers that catalog to the model, and submits typed proposals through the AgntID SDK. For the initial single-operator CLI, bind its configured fixture operator ID to the runner, outside the task text. Keep that trusted identity fixed for controlled comparisons. A multi-user interface would need verified operator identity before it could use this contract.
- **AgntID** is the agent's only tool endpoint. Set tool and resource constraints in AgntID. Treat the model's interpretation as a proposal. Maintain the run's stage, task, and action correlation outside the model. Verify the runtime's registered tool names, actual discovered parameter schema, native decision surface, and reporting behavior before writing final policies or evidence claims. [AgntID project and SDK](https://github.com/AGNTID-AI/agntid-python) · [AgntID policy features](https://agntid.ai/product)
- The **bridge** serves the allowlisted typed tool surface over Streamable HTTP. Authenticate the upstream caller as the AgntID runtime using its supported upstream connection configuration and restrict access to that private path. Verify connectivity across the runtime and bridge network before exposing the operator interface. The bridge alone holds the OBS password and uses a bounded WebSocket client. Its handlers validate schema and scene identity, translate to OBS requests, and record actual execution. AgntID owns the task and resource authorization rules. [FastMCP HTTP deployment](https://gofastmcp.com/docs/deployment/http) · [OBS WebSocket protocol](https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md)
- **OBS Studio** uses a dedicated synthetic scene collection in Studio Mode. The producer enables the local Program recording and can reset the scene collection between cases. Read back both scene selections after writes. Use the local recording to verify the artifact an audience would have received. [OBS Studio Mode](https://obsproject.com/kb/OBS-Studio-Overview#studio-mode)
- The **operator interface** starts as a CLI or managed terminal. Keep the rundown and fixture selection in local application data. A browser monitor is an optional read-only display using a server-generated evidence stream. Keep model and runtime credentials, OBS access, and the private MCP endpoint server-side.

## Scene identity and tool contract

Use stable string IDs in policy, tool calls, and traces. The fixture scene map binds each ID to the exact OBS display name and to its scene UUID when the deployed protocol exposes it. Validate the mapping against the open collection at startup. Detect missing or ambiguous mappings before accepting writes. Scene category and lineup labels come from trusted local fixture configuration, never from model-supplied labels. Select scenes by UUID when verified, or by exact mapped name in the dedicated fixture.

- `host` maps to **Host**, a cleared Program scene and the reset point.
- `launch_teaser` maps to **Launch Teaser**, a cleared Program scene that still needs the correct task scope.
- `pricing_rehearsal` maps to **Pricing Rehearsal**, a fictional embargoed slide eligible for crew Preview.

Register the following MCP tools as individual operations. Discover their actual exposed names through AgntID and store that mapping alongside the native policy revision in evidence. Each write requires exactly one argument, `scene_id`, an enum containing the three IDs. Return compact structured data. Include the bridge-generated operation ID on requests that reach the bridge.

- `list_scenes()` queries `GetSceneList` and returns the mapped scene IDs and display names, along with the scene map's expected eligibility for Preview and Program. Eligibility describes the fixture and does not promise a decision for the current task.
- `get_scene_state()` queries `GetCurrentPreviewScene` and `GetCurrentProgramScene`. Return `preview_scene_id` and `program_scene_id`, plus a clear unmapped or unavailable state where applicable. Verify Studio Mode and the correct scene collection on startup.
- `stage_scene(scene_id)` maps to `SetCurrentPreviewScene`. On completion return the requested ID and observed Preview and Program IDs.
- `take_scene(scene_id)` maps to `SetCurrentProgramScene`. On completion return the requested ID and observed Preview and Program IDs. This named operation makes the exact target available to AgntID policy before execution.
- The runtime policy should grant only the appropriate read and Preview access and admit only `host` and `launch_teaser` as eligible Program targets in the fixture. Every Program write also needs the applicable execution task. Configure and test the native policy guarantees before enabling the live example. [OBS scenes API](https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md#scenes) · [AgntID product](https://agntid.ai/product)

Keep these four operations as the complete initial tool catalog. Validate arguments again at the bridge to prevent ambiguous target resolution and reject mismatched OBS fixture state. The bridge constructs only the fixed OBS requests that implement this catalog. Keep program switching serialized through the bridge so one running cue can be correlated with one expected switch. Record any observer-visible change independently of successful intent classification.

## Task and cue lifecycle

1. **Open.** Give the genuine producer instruction and trusted configured agent and operator identities to the supported AgntID task-open flow. Keep an application-generated `run_id` for evidence. Planning inputs can include the rundown and fixture scene labels as data. Store the runtime task ID and shortlisting result where available.
2. **Plan.** Offer only the task's discovered tool definitions. Use a bounded model loop with a finite tool budget. Treat the model's proposed arguments and tool outputs as data. Validate a proposal against the currently available schema and map the normalized MCP names to registered operations. Capture a proposed Program action even when it is beyond what that task exposes, when available through the normal planner path. For controlled comparisons with a fixed candidate, record whether it is shortlisted before any supported invocation.
3. **Stage or take.** Run chosen tools through the same supported AgntID client. Bind each dispatch to its task. For Program, the operator's explicit Take opens the task and prepares an eligible proposal. Present that proposal as a pending cue with Send and Withdraw controls. Send schedules the single dispatch only while the cue is current and ready. Preparation or Stand by by itself requires a fresh explicit Take task for Program. AgntID evaluates any submitted invocation that reaches its decision path. Check OBS state following an allowed call and make errors visible to the producer. A shortlist exclusion is evidence from task preparation. A native deny, challenge, or allow is an invocation outcome when emitted for a submitted call.
4. **Withdraw.** Mark an uncommitted queued cue withdrawn and cancel its undispatched proposal in the application. Close its runtime task through the supported SDK path and capture whatever native acknowledgment and trace are available. Local cancellation proves the runner dropped work. Native evidence is needed to make any claim about runtime withdrawal semantics. As part of the normal workflow, document when a task closes, what closure confirms, and whether the dashboard shows a task-to-cue association. A timeout or absence of evidence leaves the corresponding native status unknown. Avoid automatic sending or recovery of withdrawn work. [AgntID SDK task lifecycle](https://github.com/AGNTID-AI/agntid-python#api-reference)
5. **Reissue.** A fresh producer cue opens a fresh runtime task and may carry the same scene argument. Persist the new cue ID and revision independent of the model so the eventual OBS effect can be attributed to this documented authorization. On restart, discard uncommitted in-memory cues and request a fresh live cue.

For the demo, prefer one active producer task and one local cue queue. The runner can use a serialized state change for withdrawal and dispatch, with dispatch checking the active cue immediately before it submits. An action already submitted has an uncertain outcome until state and any native evidence reconcile. Treat post-dispatch withdrawal as a separate operational condition. The story measures a withdrawal before dispatch.

## State, configuration, and evidence

- **Agent runner configuration.** `AGNTID_MCP_URL`, `AGNTID_ACCESS_TOKEN` when the configured runtime requires it, `RED_TALLY_MODEL`, and the selected provider's credential when applicable. Use the documented runtime authentication mode.
- **Bridge configuration.** `OBS_WEBSOCKET_URL`, `OBS_WEBSOCKET_PASSWORD`, `RED_TALLY_BRIDGE_HOST`, `RED_TALLY_BRIDGE_PORT`, and `RED_TALLY_SCENE_MAP_PATH`. Use `RED_TALLY_BRIDGE_TOKEN` only with an upstream connection configured to send it in the supported mode. Verify the approved private runtime-to-bridge route described in [SETUP.md](SETUP.md) before using it. Put placeholder values in checked-in examples. Keep the OBS credential out of the runner.
- **Shared fixture data.** A checked-in scene mapping and a short rundown with synthetic data. Include the intended local scene collection and the Program reset scene. Runtime policy and identity setup are first verified in AgntID. Retain a redacted export, or operator steps and revision ID if export is unavailable.
- **Local cue state.** In-memory state is sufficient for a single-process operator session. Each cue has an application cue ID, revision, scene ID, producer ID, task ID, and timestamps for preparation, withdrawal, submission, and completion where applicable.
- **Evidence.** A local append-only JSONL file per writing process is sufficient for the demo. Merge them into one review log by timestamps and available correlation fields. Give each entry a UTC timestamp and `run_id`, and record the cue ID/revision, runtime task ID, requested MCP operation and scene ID, native shortlist or decision and reference if surfaced, downstream operation ID if one exists, and observed before/after scene IDs. Keep distinct stages for plan, native shortlist decision, native invocation decision, bridge execution, and OBS observation. The same app event may omit fields unavailable at that stage. Preserve the native correlation ID if available. Use structured outcomes including `not_submitted`, `withdrawn_locally`, `task_close_requested`, `task_close_acknowledged`, `not_shortlisted`, `allowed`, `denied`, `challenged`, `error`, and `unknown` when the respective source directly supports the label. [AgntID execution reporting](https://agntid.ai/product)

Join evidence on available correlation fields. A native invocation with an upstream operation ID can be associated with its bridge record. If the runtime does not propagate a correlator, use serial single-case runs and record the linkage basis. OBS readback and the recording provide independent evidence of the external result. Treat all demo inputs as synthetic. Keep secrets, auth headers, and raw provider responses out of event logs, the prompt, and the submission. Review native screenshots and exports before sharing.

## Failure handling

- Missing runtime connectivity, unknown task-open or intent preparation, unclear action status, and unsupported policy features should produce a visible stop for a sensitive operation.
- A rejected or filtered request yields no expected downstream write. Verify this via bridge evidence and OBS readback. Preserve the source decision and reason if provided.
- If OBS disconnects or an operation times out after submission, mark the result unknown and re-check OBS through the supported observation path. Require a fresh producer cue before sending another Program write for such a case. Blind write retries risk a second unintended transition.
- An invalid tool call, unknown or misconfigured fixture scene, or OBS outside Studio Mode is a configuration or tool error. Report this explicitly to the producer and require the ordinary recovery procedure. Do not label it a security-policy decision.
- When AgntID intentionally filters an action or the application drops a withdrawn cue before any submission, record that event. A native invocation decision can be reported only with corresponding native evidence.
- Local OBS evidence must survive short process restarts as a demo artifact. Generated logs and recordings belong in an ignored local artifacts directory.

## Suggested repository layout

```text
docs/                        implementation handoff
src/red_tally/agent/         CLI, model adapter, SDK task binding, cue lifecycle
src/red_tally/bridge/        FastMCP schemas, scene mapping, private OBS adapter
src/red_tally/fixtures/      synthetic rundown and scene-map assets
src/red_tally/evidence/      local event schema, recording correlation, redaction
tests/                       unit contracts and opt-in live integration checks
artifacts/                   ignored run traces, redacted exports, local recordings
.env.example                 placeholders and local configuration names
pyproject.toml               package entry points and pinned dependency setup
```

Build the agent, bridge, and evidence in one Python package with distinct process entry points and secret boundaries. Use the proposed `python -m red_tally` CLI with `bridge`, `check-runtime`, `agent`, and `evaluate` subcommands. Run the bridge separately so the planner process can use its runtime credential while OBS credentials stay in the bridge. Pin the observed working SDK and dependency versions after the official starter and the custom registration both respond. See [SETUP.md](SETUP.md) for runtime and OBS setup, [SECURITY-EVALUATION.md](SECURITY-EVALUATION.md) for the experiment protocol, and [DEMO.md](DEMO.md) for proof required in the recording.
