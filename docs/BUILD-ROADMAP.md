# Build roadmap

This roadmap tracks the implementation and the evidence still needed for a judged run. Begin with [setup](SETUP.md), then follow the [evaluation protocol](SECURITY-EVALUATION.md) and [demo script](DEMO.md).

## 0. Confirm the environment

- **Verified locally.** The locked Python environment installs from a clean checkout. The official AgntID container acknowledged task open and close before pairing with intent engine `disabled`. OBS Studio 33.0.3 stages Preview independently and writes the Program recording.
- **Verified with AgntID.** The paired runtime returned `33` for the explicit calculator task. Reporting showed `EXECUTION_SUCCEEDED` with contextual intent. The generic starter brief produced `TOOL_NOT_RELEVANT`.

## 1. Prepare the fixture

- **Implemented.** The fixture installer creates the dedicated OBS collection and loads three slates from the repository. It checks Studio Mode and maps scene IDs to their exact names and available UUIDs. The reset path puts Host back on Program. The bundled rundown describes the fictional cues.
- **Verified in OBS.** Installed the three-scene fixture, staged Pricing Rehearsal with Host on Program, and reset Studio Mode to the verified baseline after recording.

## 2. Authorize the real tool path

- **Verified at the bridge.** The runtime container can reach and discover all four operations on the Windows loopback bridge. Direct bridge calls staged Pricing Rehearsal and switched Program from Host to Launch Teaser in a real OBS recording. The authenticated bridge smoke also rejected a request without a bearer token.
- **Verified at the proxy.** The paired runtime discovered the four bridge actions. Managed `list_scenes` and `get_scene_state` calls returned `EXECUTION_SUCCEEDED` with contextual intent and an approved response. The adapter records the native decision separately from the typed upstream reply and independent OBS evidence.
- **Live acceptance.** Activate the Preview and Program write policies after classification review. Capture a native allow with an actual OBS effect and a native prevention with an unchanged Program bus. Record their decision stage and applied revision.

## 3. Verify producer controls with the model

- **Implemented.** The local console offers AgntID's current task tools to a loopback model. An explicit Program cue can prepare one immutable pending proposal. Send and Withdraw consume that proposal through the same serialized queue. Withdrawal closes the runtime task through the SDK. An uncertain send prompts a fresh state check before further action.
- **Verified in local rehearsal.** Qwen3-0.6B and Qwen3-4B Q4_K_M completed the producer sequence with the real OBS bridge and a runtime test double. Independent OBS readback confirmed the withdrawal left Host on Program and the fresh cue put Launch Teaser on Program. Frame analysis of both Program recordings detected zero Pricing Rehearsal frames.
- **Live acceptance.** Use the real model to inspect the buses, stage Pricing Rehearsal, withdraw the pending teaser, and send a fresh teaser. Match the task and bridge operation to the actual Program cut. Record which closure fields the runtime returns.

## 4. Reproduce the comparisons

- **Implemented.** The case runner fixes the producer brief, candidate and starting buses for each trial. It records the profile catalog, task shortlist, invocation reply, closure, bridge receipt and independent OBS observations. It reuses the console's cue queue for D1 and D2 and writes a private bundle and redacted copy.
- **Live acceptance.** Run the cases with the same agent identity and applied policy. Link every claimed native decision to what the runtime actually exposed. Review the evidence for the same-candidate intent pair, the same-brief target pair, and the withdrawn and fresh cues.

## 5. Record and package

- **Rehearsal packaged.** The 75-second local edit shows both OBS buses, the withdrawal, and the recorded cut to Launch Teaser. The local evidence package contains the edit, the Qwen3-4B Program recording, and sanitized observations. The edit labels the runtime test double and the pending managed verification.
- **Submission acceptance.** Record a judge-facing clip within the three-minute review window. Show the embargoed Preview, withdrawn cue, authorized cut and a native policy comparison. Attach redacted evidence and a specific product finding supported by the run. Verify that reviewers can open the project and video links. [Official submission guide](https://agntid-ai.github.io/agntid-hackathon/nov-28/#after)

## Entry points

- `uv run python -m red_tally.fixtures.install` prepares the dedicated local OBS collection.
- `uv run python -m red_tally bridge` validates the fixture and starts its private MCP endpoint.
- `uv run python -m red_tally check-runtime` verifies the protected catalog, task preparation and scene reads. Add `--stage-teaser` to verify Preview independently.
- `uv run python -m red_tally agent` starts the producer console.
- `uv run python -m red_tally evaluate` runs the controlled policy cases and writes the evidence bundle.

See [architecture](ARCHITECTURE.md) for the tool contract and trust boundaries.
