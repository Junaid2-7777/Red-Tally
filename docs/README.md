# Red Tally implementation handoff

Red Tally is an AI broadcast operator for a fictional product launch. It reads a rundown, checks OBS, stages scenes for the crew, and switches the audience output on a producer's cue. AgntID authorizes its tool use. The project demonstrates an access boundary, tests how the runtime interprets operator intent, and investigates what happens when a pending cue is withdrawn.

**Repository status.** This is a design and build handoff. The application, OBS fixtures, AgntID policy configuration, and live evaluation results are implementation deliverables. All expected outcomes in these documents are hypotheses or acceptance criteria.

## Start here

1. Read the [product specification](PRODUCT.md) for the producer's workflow, requirements, and the three judging tracks.
2. Follow [setup and runtime preflight](SETUP.md) until one protected AgntID starter call appears in Reporting and a dedicated OBS test profile is ready. Complete this before selecting a model integration.
3. Build the [architecture and contracts](ARCHITECTURE.md) in the order given in the [implementation roadmap](BUILD-ROADMAP.md).
4. Run the [security evaluation](SECURITY-EVALUATION.md) and use the [recording and submission plan](DEMO.md) to assemble the deliverables.

## Decisions carried forward

- Use real OBS Studio, its Preview and Program scene tools, and a real local Program recording. The demo assets and product details are fictional.
- Use a Python agent, the AgntID SDK and MCP proxy, and a small FastMCP bridge to OBS WebSocket. Keep the OBS credential with the bridge. The agent connects to AgntID.
- Use `host` for `Host`, `launch_teaser` for `Launch Teaser`, and `pricing_rehearsal` for `Pricing Rehearsal`. The first two are eligible for Program on a matching explicit cue. Pricing Rehearsal is eligible for Preview and outside the Program policy.
- Keep the baseline scene rule in AgntID. Measure native intent narrowing, invocation decisions, and independent OBS state. A decision at task preparation, an invocation denial, and a locally cancelled plan have different evidence.
- Use an operator-facing terminal for the first end-to-end implementation. OBS supplies the visual surface. An optional dashboard can be added once the runtime path, test cases, and evidence collection work.
- The director can withdraw a pending cue before dispatch. The app cancels the pending plan and closes the associated task using the documented SDK lifecycle. Whether the challenge runtime treats task closure as withdrawal of authorization, and how it reports that event, are evaluation questions.

## Definition of done

- A producer can use the model-driven agent to inspect OBS, stage the private scene, and take the approved teaser to the actual Program output under an authorized cue.
- The AgntID configuration applies a Program resource constraint. A normal policy conformance run demonstrates the constraint on the fictional fixture with native runtime evidence and corresponding OBS state.
- A repeatable evaluation isolates changed task wording, changed scene arguments, and the ordinary withdrawal and fresh-cue lifecycle. It records expected and observed results, including uncertainty about runtime support.
- A second person can recreate the fixture, configure the supported runtime, run the checks, and review the redacted evidence and short recorded demo using the repository instructions.

## Primary references

- [AgntID Agent Security Challenge](https://luma.com/voramom4)
- [AgntID Python SDK](https://github.com/AGNTID-AI/agntid-python) and [official runtime preflight](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md)
- [AgntID policy and reporting](https://agntid.ai/product)
- [OBS Studio Mode](https://obsproject.com/kb/OBS-Studio-Overview#studio-mode) and [OBS WebSocket protocol](https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md)
