# Red Tally

**An AI production assistant for OBS Studio that gives the producer the final say over what goes on air.**

Rehearse the `$249` pricing reveal where the crew can see it. Keep Host on the audience feed. Cut to Launch Teaser only after the producer sends a fresh cue and AgntID authorizes the take.

**[Watch the 1:17 live demo](https://youtu.be/nAs03LHN-wg)** · [Run it locally](#run-red-tally) · [Review the evidence](#what-we-verified)

![Illustrative photograph of a broadcast camera with its red tally light on in a dark production studio](docs/media/red-tally-cover.webp)

OBS Studio Mode has two buses. **Preview** is where the crew rehearses and stages scenes. **Program** is the output OBS records or streams. Red Tally uses a local Qwen3-4B model to interpret the producer’s instructions, AgntID to authorize tool use, and an explicit `send` or `withdraw` decision before any Program take initiated through the console.

Built for the November 28 AgntID Agent Security Challenge. The walkthrough below uses the real OBS Studio interface, Red Tally console, and AgntID Reporting. [Hackathon submission guide](docs/HACKATHON.md)

## The live walkthrough

### 1. Rehearse Pricing while Host stays on Program

The producer asks, “Stage Pricing Rehearsal in Preview for the crew.” The console runs a managed Preview action. The embargoed slate appears on the left. Host stays on the right, on the feed OBS records. [Watch this moment](https://youtu.be/nAs03LHN-wg?t=13)

![OBS Studio Mode with the fictional $249 Pricing Rehearsal on the left in Preview and Host on the right in Program](docs/media/obs-preview-program.png)

### 2. Withdraw the first Program cue

“Set the OBS Program scene to Launch Teaser now.” Red Tally prepares Cue 01 and waits. The producer enters `withdraw`. Red Tally drops the queued take before dispatch, AgntID acknowledges task closure, and Program stays on Host. [Watch the withdrawal](https://youtu.be/nAs03LHN-wg?t=23)

![Red Tally console showing Cue 01 withdrawn before dispatch and AgntID acknowledging task closure](docs/media/producer-cue-withdrawn.png)

### 3. Send a fresh cue and verify the cut

The producer repeats the instruction under a new AgntID task and enters `send` on Cue 02. AgntID allows the action. The private bridge changes Program to Launch Teaser, and the original OBS Program recording shows the cut. [Watch the Program recording](https://youtu.be/nAs03LHN-wg?t=40)

![Launch Teaser as it appeared in the original OBS Program recording after the confirmed cut](docs/media/obs-program-launch-teaser.png)

### 4. Check the separate Pricing denial

A separate controlled evaluation asked for `take_scene(pricing_rehearsal)`. AgntID recorded `POLICY_DENIED` at the policy stage. The bridge logged zero Program write receipts, and an independent OBS read confirmed Program stayed on Host. [Watch the policy check](https://youtu.be/nAs03LHN-wg?t=54)

![AgntID Reporting showing POLICY_DENIED for the Pricing Rehearsal Program take and the allowed Host and Launch Teaser scene IDs](docs/media/agntid-policy-denial.png)

## How the controls fit together

```mermaid
flowchart TD
    P["Producer"] -->|"Plain-language cue, send or withdraw"| C["Red Tally console and cue queue"]
    C <-->|"Proposals from the shortlisted tools"| M["Local Qwen3-4B"]
    C <-->|"Task preparation and managed invocation"| A["AgntID runtime"]
    A -->|"Authorized calls over bearer-authenticated MCP"| B["Private Red Tally bridge"]
    B -->|"OBS WebSocket action"| O["OBS Studio Mode"]
    O --> V["Preview for the crew"]
    O --> R["Program recording"]
    O -.->|"Independent OBS state and events"| E["Evaluation evidence"]
    A -.->|"Intent and policy decisions"| E
    B -.->|"Execution receipts"| E
```

The console opens an AgntID task from the producer’s brief and gives the local model the task’s shortlisted operations. The model proposes an action. The console validates the proposal and holds a Program take for confirmation. On dispatch, AgntID checks the task intent and input policy before forwarding an authorized action to the bearer-authenticated MCP bridge. The bridge has OBS WebSocket credentials. The producer console and model use the managed tool path.

| Operation | OBS effect | Scope in the demo |
| --- | --- | --- |
| `list_scenes()` | Read the fixture scene catalog | Returns the shared scene IDs |
| `get_scene_state()` | Read Preview and Program | Observes both buses |
| `stage_scene(scene_id)` | Set Preview | `host`, `launch_teaser`, `pricing_rehearsal` under matching intent |
| `take_scene(scene_id)` | Set Program | Console confirmation, matching intent, and AgntID’s `host` or `launch_teaser` allowlist |

The four operations use `red_tally_`-prefixed names by default in the AgntID catalog. The reproduced workflow uses an isolated, three-scene OBS collection with local recording. [Architecture](docs/ARCHITECTURE.md) · [Fixture scene map](src/red_tally/fixtures/scene-map.json)

### Why the second cue is a new task

```mermaid
sequenceDiagram
    participant P as Producer
    participant C as Red Tally console
    participant A as AgntID
    participant B as Private bridge
    participant O as OBS Program
    P->>C: Request Launch Teaser on Program
    C->>A: Prepare task for the brief
    A-->>C: Return the task shortlist
    C-->>P: Hold Cue 01 for review
    P->>C: withdraw
    C->>A: Close the prepared task
    A-->>C: Acknowledge closure
    Note over C,O: Cue 01 is never dispatched. Host stays on Program.
    P->>C: Repeat the Launch Teaser cue
    C->>A: Prepare a new task
    A-->>C: Return the fresh shortlist
    C-->>P: Hold Cue 02 for review
    P->>C: send
    C->>A: Invoke take_scene under the fresh task
    A->>B: Forward the allowed action
    B->>O: Set Program to Launch Teaser
```

Red Tally holds one pending Program cue per console. Withdrawal applies while the action is still queued. If a dispatched take returns an uncertain result, inspect OBS before issuing another cue. [Cue implementation](src/red_tally/agent/cues.py)

## What we verified

| Check | Observed result |
| --- | --- |
| Fresh Qwen3-4B demo | Pricing staged on Preview, Cue 01 withdrawn, Cue 02 sent, and Program cut from Host to Launch Teaser |
| Original Program recording from that demo | **0 Pricing Rehearsal frames across 1,627 decoded frames**. The count was 1,307 Host, 316 Launch Teaser, and 4 transition frames |
| Published fixed-proposal evaluation | **13 of 13** cases passed in the initial loopback-bridge run |
| Bearer-authenticated reproduction | **6 of 6** focused cases passed. The bridge returned HTTP 401 on an unauthenticated request |

Program can stay unchanged after a cue withdrawal, a decision about task intent, or a policy denial based on the scene ID. The evaluator distinguishes these outcomes by varying the task brief and scene argument independently, then checking bridge receipts and OBS state. The 13-case and six-case counts refer to specific runs. The results also record shortlist variability and an inconclusive engine error that produced zero writes. [Evaluation protocol](docs/SECURITY-EVALUATION.md) · [Managed results and limitations](docs/RESULTS.md)

The 1:17 video is an edit of the fresh walkthrough and a separate native denial trial. The published ZIPs contain the earlier reproduction artifacts, including redacted reports, request outcomes, bridge receipts, and OBS observations. [Download the original evidence](https://github.com/Junaid2-7777/Red-Tally/releases/download/hackathon-2026/red-tally-judge-evidence.zip) · [Download the authenticated reproduction](https://github.com/Junaid2-7777/Red-Tally/releases/download/hackathon-2026/red-tally-authenticated-reproduction.zip) · [Browse the evidence release](https://github.com/Junaid2-7777/Red-Tally/releases/tag/hackathon-2026)

## Run Red Tally

### Check the repository

From a PowerShell session at the repository root, install the locked Python 3.11 dependencies, list the evaluation cases, and run the contract tests. The commands require no running OBS, model, or AgntID services.

```powershell
uv sync --locked --python 3.11
uv run --locked python -m red_tally evaluate --list-cases
uv run --locked pytest -q
```

### Reproduce the live setup

Use Windows, OBS Studio in Studio Mode, a paired AgntID runtime, and a tool-capable local llama.cpp server. The setup guide walks through the dedicated OBS collection, bearer-authenticated bridge, tool registration, exact Program scene constraint, and Qwen model. [Full setup guide](docs/SETUP.md) · [Environment settings](.env.example)

1. With the OBS WebSocket settings configured, install the fixture with `uv run --locked python -m red_tally.fixtures.install`. Confirm Pricing is on Preview and Host is on Program.
2. Start `uv run --locked python -m red_tally bridge` in the bridge shell. Register that private upstream in AgntID and apply the tool policies.
3. In the runtime shell, run `uv run --locked python -m red_tally check-runtime` to verify the protected reads. Start the local model and start the console with the applied policy revision.

```powershell
$env:RED_TALLY_POLICY_REVISION = Read-Host 'Applied AgntID policy revision'
uv run --locked python -m red_tally agent
```

With local OBS recording enabled, stage Pricing on Preview, ask for the Launch Teaser Program cue, enter `withdraw`, then reissue the cue and enter `send`. For the fixed-proposal comparison, use the same configured runtime and the guided evaluator. It runs without the local model.

```powershell
uv run --locked python -m red_tally evaluate --policy-revision $env:RED_TALLY_POLICY_REVISION
```

Open `artifacts/evaluation/<run-id>/redacted/report.md` and match the decision to AgntID Reporting, bridge receipts, and independent OBS observations. [Full walkthrough](docs/DEMO.md) · [Case setup and evidence format](docs/SECURITY-EVALUATION.md)

## Find the implementation

| If you want to inspect… | Start here |
| --- | --- |
| Model proposals, producer confirmation, and the cue lifecycle | [Producer console](src/red_tally/agent/operator.py) · [Cue queue](src/red_tally/agent/cues.py) |
| Task snapshots, managed invocations, and released results | [AgntID runtime adapter](src/red_tally/runtime.py) |
| The MCP tool contract and live OBS writes | [Bridge server](src/red_tally/bridge/server.py) · [OBS WebSocket adapter](src/red_tally/bridge/obs.py) |
| The case matrix, independent observer, and verdicts | [Evaluation cases](src/red_tally/evaluation/cases.py) · [OBS observer](src/red_tally/evaluation/observer.py) · [Assessment](src/red_tally/evaluation/assessment.py) |

MIT licensed. [License](LICENSE) · [Documentation index](docs/README.md)
