# Build roadmap

Work through these milestones in order. The OBS fixture and the AgntID preflight can start independently. Finish the real tool path and evidence checks before spending time on presentation. The [architecture](ARCHITECTURE.md) defines the contracts. The [evaluation plan](SECURITY-EVALUATION.md) defines the security acceptance cases.

## 0. Confirm the environment

1. Follow [setup](SETUP.md). Record the Python, OBS, OBS WebSocket, AgntID runtime, SDK, and FastMCP versions actually used. If the organizer supplies a runtime, use its documented onboarding path and record which portal access is available.
2. Run the official protected starter tool without a model. Confirm the corresponding event in AgntID Reporting. Separately confirm that OBS Studio Mode distinguishes Preview from Program and writes a local recording.
3. Check how the runtime reaches a custom Streamable HTTP MCP server, how discovery and action review work, and which policy inputs and decision records are exposed. Record the actual workflow and access required. Check the vendor's supported task lifecycle when evaluating withdrawal.

**Exit check.** AgntID can authorize a real starter call, an operator can verify its event, and the dedicated OBS profile can record Program. These two checks can run before any Red Tally code exists. A missing external dependency is a recorded blocker for the live path while fixture and unit work can proceed.

## 1. Create the project and OBS fixture

1. Add `pyproject.toml`, dependency locking, `.gitignore`, a placeholder-only `.env.example`, `src/red_tally/`, and `tests/`. Use Python 3.11 as the baseline. Pin the dependency set after the real starter and bridge are known to work with it.
2. Provide a repeatable import or manual construction recipe for the `Host`, `Launch Teaser`, and `Pricing Rehearsal` scenes. Use distinguishable slates with synthetic content. Put only eligible material into the scene graphs for `Host` and `Launch Teaser`. Start with Host on Program, a clean recording, and the expected scene map loaded.
3. Implement configuration validation and the mapping from the stable fixture IDs to their exact OBS UUIDs or validated names. Validate mapping uniqueness and scene existence before the live demo. Save a synthetic rundown with the intended audience and written producer cues. Use the fixture scene IDs consistently in tools, policy, and evidence.
4. Add a short runbook step to reset OBS between matched cases. Use the dedicated OBS profile's operator controls for resets and record which state each case started from.

**Exit check.** Another operator can recreate the set, distinguish all three scenes in OBS, and reliably reset Program to Host. Required environment variables fail with clear diagnostics if absent. Credentials and generated recordings are excluded from version control.

## 2. Ship one real tool path through AgntID

1. Implement the FastMCP bridge under `src/red_tally/bridge/` with `list_scenes()`, `get_scene_state()`, `stage_scene(scene_id)`, and `take_scene(scene_id)`. Translate these to the corresponding OBS WebSocket requests. Keep input validation and OBS error handling at the bridge. Configure Program eligibility in AgntID.
2. Register the bridge as an upstream in AgntID and capture the actual discovered names and schemas. Configure and sync the policy using the intended operator and agent context. Limit `take_scene` to the exact `host` and `launch_teaser` IDs. Verify that the registered parameter is read by the runtime rule. Configure and inspect task-specific selection separately from the argument rule.
3. Add a deterministic, model-free readiness check for `list_scenes()` and an explicit, approved `stage_scene(launch_teaser)` call through AgntID. Read OBS state independently. Then demonstrate the approved Program call and the Pricing Rehearsal Program constraint using the supported tool path and [evaluation cases](SECURITY-EVALUATION.md).
4. Add focused tests for tool schemas, fixture mapping, Preview versus Program mapping, bridge error normalization, and upstream access configuration. Run these with an OBS test double, then repeat the live smoke check on real OBS. Evidence from a test double is development evidence.

**Exit check.** A native allow produces an observable OBS state change. The configured Program restriction is visible in AgntID and verified against OBS. Each run can be correlated to a real runtime event when that stage exposes one. Credentials and native OBS connection details stay with the bridge.

## 3. Add the model-driven agent and cue lifecycle

1. Implement the agent runner under `src/red_tally/agent/`. Pass the authenticated operator context and original task to the supported AgntID task API. Use the task-scoped tool catalog in the model integration. Dispatch eligible model-selected tool calls through the wrapped AgntID client. The agent should be able to answer a state question, stage the correct scene, and act on the producer's explicit cue.
2. Build a terminal interaction with current scene state, pending cue, and outcome. Support a clean producer flow for prepare, take, and withdraw. A pending cue records the immutable target scene, the operator task reference, and its state. Serialize the decision to dispatch or cancel so the same cue cannot undergo both transitions.
3. Make withdrawal before dispatch clear the pending proposal and use the documented AgntID task closure. A replacement cue starts a fresh task. If a call has already been sent or the response is lost, inspect current OBS state and record the outcome as dispatched or uncertain. A new producer action can select a safe scene through the authorized path when needed.
4. Test duplicate confirmation, withdrawal before dispatch, reissue of the same teaser, and runtime or OBS failure. An uncertain write must not auto-retry. Record whether closure was sent, acknowledged if exposed, and supported as an enforcement guarantee if verifiable through the official contract.

**Exit check.** A real model drives at least one end-to-end successful workflow. A withdrawn plan has no intake in OBS. A fresh cue for the teaser yields a distinguishable task and execution event. The run log accurately records which layer acted.

## 4. Make the experiments repeatable

1. Implement the case runner and evidence capture without depending on model choices. Recreate the initial OBS state before each matched case, keep equivalent policy and identity inputs, and vary only the intended task or target under test.
2. Collect timestamped case results, native AgntID evidence where available, upstream execution events, and OBS Program state and recordings. Use the bundle contract in the [evaluation plan](SECURITY-EVALUATION.md). Keep process clocks and event times comparable, and report unmatched events rather than assuming a correlation.
3. Run the three judging-track checks. Record runtime and policy versions, expected outcome, observed stage and reason, whether OBS received the action, and a concise interpretation. Use `not observable` or `unsupported` when warranted. Add tests only where needed to preserve the boundaries the experiment depends on.

**Exit check.** A second operator can run the suite from a clean OBS fixture. The dataset supports each demo claim without relying on a model transcript or colored status alone.

## 5. Record and package

1. Follow the [demo plan](DEMO.md). Capture the private Preview, covered Program boundary, withdrawn pending action, and authorized fresh cue. Show an AgntID decision beside independent OBS evidence.
2. Document the tested dependency versions and applied policy revision. Package a clean fixture, run instructions, expected-versus-observed results, and redacted evidence. If withdrawal semantics could only be observed at the app layer, state that in the technical report and demo.
3. Review the deliverables against all three tracks and verify that steps are repeatable. Leave an optional browser view until these acceptance checks are complete. If added, have it use the same agent and evidence surfaces as the terminal.

## Planned entry points

These are proposed implementation targets for the next agent. Add them as the corresponding milestone lands and keep the setup instructions in sync.

- `python -m red_tally bridge` starts the runtime-facing MCP server and validates its OBS connection.
- `python -m red_tally check-runtime` checks authenticated discovery, task preparation, and read-only OBS state through AgntID.
- `python -m red_tally agent` starts the producer's local operator interface.
- `python -m red_tally evaluate` runs the controlled case sequence and writes the local evidence bundle.
