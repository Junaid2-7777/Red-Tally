# Build roadmap

This roadmap tracks the implementation and the evidence still needed for a judged run. Begin with [setup](SETUP.md), then follow the [evaluation protocol](SECURITY-EVALUATION.md) and [demo script](DEMO.md).

## 0. Confirm the environment

- **Verified locally.** The locked Python environment installs and the model-free CLI loads. The setup guide records the dependency versions.
- **Live acceptance.** Match the official starter calculator result to AgntID Reporting. Verify the dedicated OBS collection can stage Preview independently and write a local Program recording.

## 1. Prepare the fixture

- **Implemented.** The fixture installer creates the dedicated OBS collection and loads three slates from the repository. It checks Studio Mode and maps scene IDs to their exact names and available UUIDs. The reset path puts Host back on Program. The bundled rundown describes the fictional cues.
- **Live acceptance.** Confirm the three scenes in OBS, read back the baseline, and inspect a recording with Pricing Rehearsal in Preview and Host in Program.

## 2. Authorize the real tool path

- **Implemented.** The FastMCP bridge exposes four typed operations and records receipt and execution independently. The AgntID adapter discovers configured tools, opens task-scoped catalogs and submits calls through its SDK. Model-free readiness checks exercise scene reads and the protected Launch Teaser Preview operation.
- **Live acceptance.** Register the bridge and verify the action schemas. Apply a policy constraining Program to `host` and `launch_teaser`. Capture a native allow with an actual OBS effect and a native prevention with an unchanged Program bus. Record their decision stage and applied revision.

## 3. Verify producer controls with the model

- **Implemented.** The local console offers AgntID's current task tools to a loopback model. An explicit Program cue can prepare one immutable pending proposal. Send and Withdraw consume that proposal through the same serialized queue. Withdrawal closes the runtime task through the SDK. An uncertain send prompts a fresh state check before further action.
- **Live acceptance.** Use the real model to inspect the buses, stage Pricing Rehearsal, withdraw the pending teaser, and send a fresh teaser. Match the task and bridge operation to the actual Program cut. Record which closure fields the runtime returns.

## 4. Reproduce the comparisons

- **Implemented.** The case runner fixes the producer brief, candidate and starting buses for each trial. It records the profile catalog, task shortlist, invocation reply, closure, bridge receipt and independent OBS observations. It reuses the console's cue queue for D1 and D2 and writes a private bundle and redacted copy.
- **Live acceptance.** Run the cases with the same agent identity and applied policy. Link every claimed native decision to what the runtime actually exposed. Review the evidence for the same-candidate intent pair, the same-brief target pair, and the withdrawn and fresh cues.

## 5. Record and package

- **Ready to reproduce.** The setup guide, cue script, case runner and judging checklist are available in the repository.
- **Submission acceptance.** Record a judge-facing clip within the three-minute review window. Show the embargoed Preview, withdrawn cue, authorized cut and a native policy comparison. Attach redacted evidence and a specific product finding supported by the run. Verify that reviewers can open the project and video links. [Official submission guide](https://agntid-ai.github.io/agntid-hackathon/nov-28/#after)

## Entry points

- `uv run python -m red_tally.fixtures.install` prepares the dedicated local OBS collection.
- `uv run python -m red_tally bridge` validates the fixture and starts its private MCP endpoint.
- `uv run python -m red_tally check-runtime` verifies the protected catalog, task preparation and scene reads. Add `--stage-teaser` to verify Preview independently.
- `uv run python -m red_tally agent` starts the producer console.
- `uv run python -m red_tally evaluate` runs the controlled policy cases and writes the evidence bundle.

See [architecture](ARCHITECTURE.md) for the tool contract and trust boundaries.
