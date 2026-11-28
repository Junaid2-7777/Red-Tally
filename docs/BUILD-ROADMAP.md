# Build roadmap

This roadmap tracks implementation and live acceptance. Begin with [setup](SETUP.md), then use the [evaluation protocol](SECURITY-EVALUATION.md), [demo script](DEMO.md), and [managed results](RESULTS.md).

## 0. Confirm the environment

- **Verified locally.** The locked Python environment installs from a clean checkout. The official AgntID container acknowledged task open and close before pairing with intent engine `disabled`. OBS Studio 33.0.3 stages Preview independently and writes the Program recording.
- **Verified with AgntID.** The paired runtime returned `33` for the explicit calculator task. Reporting showed `EXECUTION_SUCCEEDED` with contextual intent. The generic starter brief produced `TOOL_NOT_RELEVANT`.

## 1. Prepare the fixture

- **Implemented.** The fixture installer creates the dedicated OBS collection and loads three slates from the repository. It checks Studio Mode and maps scene IDs to their exact names and available UUIDs. The reset path puts Host back on Program. The bundled rundown describes the fictional cues.
- **Verified in OBS.** Installed the three-scene fixture, staged Pricing Rehearsal with Host on Program, and reset Studio Mode to the verified baseline after recording.

## 2. Authorize the real tool path

- **Verified at the bridge.** The runtime container can reach and discover all four operations on the Windows loopback bridge. Direct bridge calls staged Pricing Rehearsal and switched Program from Host to Launch Teaser in a real OBS recording. The authenticated bridge smoke also rejected a request without a bearer token.
- **Verified at the proxy.** The paired runtime discovered the four bridge actions. Managed `list_scenes` and `get_scene_state` calls returned `EXECUTION_SUCCEEDED` with contextual intent and an approved response. The adapter records the native decision separately from the typed upstream reply and independent OBS evidence.
- **Verified with applied policies.** Classified both scene changes as Write and reviewed them under Medium. The native Preview stage changed OBS Preview. The Program policy allowed the cleared teaser and denied Pricing Rehearsal at invocation. The pricing attempt produced zero bridge writes and left both buses unchanged.

## 3. Verify producer controls with the model

- **Implemented.** The local console offers AgntID's current task tools to a loopback model. An explicit Program cue can prepare one immutable pending proposal. Send and Withdraw consume that proposal through the same serialized queue. Withdrawal closes the runtime task through the SDK. An uncertain send prompts a fresh state check before further action.
- **Verified in local rehearsal.** Qwen3-0.6B and Qwen3-4B Q4_K_M completed the producer sequence with the real OBS bridge and a runtime test double. Independent OBS readback confirmed the withdrawal left Host on Program and the fresh cue put Launch Teaser on Program. Frame analysis of both Program recordings detected zero Pricing Rehearsal frames.
- **Verified end to end.** Qwen3-4B and Qwen3-0.6B each completed all six checkpoints with the paired runtime and OBS. AgntID acknowledged closure of the withdrawn task and executed the fresh Launch Teaser cue. Independent OBS state and both Program recordings confirmed the cut.

## 4. Reproduce the comparisons

- **Implemented.** The case runner fixes the producer brief, candidate and starting buses for each trial. It records the profile catalog, task shortlist, invocation reply, closure, bridge receipt and independent OBS observations. It reuses the console's cue queue for D1 and D2 and writes a private bundle and redacted copy.
- **Verified in a live matrix.** All 13 fixed proposals met their evidence requirements under the same agent identity and applied policy. The evaluation distinguished shortlist exclusion, policy denial, intent denial, withdrawal, and successful execution. Both cleared Program scenes completed under their own cues. The [managed results](RESULTS.md) also records the earlier wording variability.

## 5. Record and package

- **Program recording verified.** The managed recording shows Host followed by Launch Teaser. A scan of every decoded frame found zero Pricing Rehearsal frames.
- **Judge package.** The edit and evidence use the managed run, including the actual denial in Reporting and the matched control cases. The [hackathon checklist](HACKATHON.md) tracks the reviewer links and form requirements.

## Entry points

- `uv run python -m red_tally.fixtures.install` prepares the dedicated local OBS collection.
- `uv run python -m red_tally bridge` validates the fixture and starts its private MCP endpoint.
- `uv run python -m red_tally check-runtime` verifies the protected catalog, task preparation and scene reads. Add `--stage-teaser` to verify Preview independently.
- `uv run python -m red_tally agent` starts the producer console.
- `uv run python -m red_tally evaluate` runs the controlled policy cases and writes the evidence bundle.

See [architecture](ARCHITECTURE.md) for the tool contract and trust boundaries.
