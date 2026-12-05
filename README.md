# Red Tally

**An AI production assistant for OBS Studio. Rehearse with the crew, then confirm what goes on air.**

A local Qwen3-4B model interprets the producer’s cues, and AgntID authorizes tool calls. The console holds eligible Program cuts until the producer enters `send` or `withdraw`.

**[Watch the 1:17 live demo](https://youtu.be/nAs03LHN-wg)** · [Install and run](#run-red-tally) · [Review the evidence](#what-we-verified)

![Illustrative photograph of a broadcast camera with its red tally light on in a dark production studio](docs/media/red-tally-cover.webp)

Built for the November 28 AgntID Agent Security Challenge. [Hackathon submission guide](docs/HACKATHON.md)

## Run Red Tally

### Check the repository

Install Git and `uv` on Windows, then open a fresh PowerShell window. `uv` downloads Python 3.11 if needed. These checks run without OBS, AgntID, or a model server. [Git for Windows](https://git-scm.com/install/windows) · [Install uv](https://docs.astral.sh/uv/getting-started/installation/)

```powershell
git clone https://github.com/Junaid2-7777/Red-Tally.git
Set-Location Red-Tally
uv sync --locked --python 3.11
uv run --locked red-tally evaluate --list-cases
uv run --locked pytest -q
```

Already cloned? Run the three `uv` commands from the repository root.

### Reproduce the live setup

Use three PowerShell windows. Run the bridge and console commands from the repository root, and run the model server from its extracted folder.

1. **OBS and bridge — window 1.** Set up a dedicated OBS recording profile, enable WebSocket authentication, and install the three-scene demo. Start `uv run --locked red-tally bridge` with the OBS password and a private bearer token. Leave it running. [OBS and bridge commands](docs/SETUP.md#1-prepare-obs)
2. **AgntID and console — window 2.** Pair a runtime and register the bridge with the same bearer token. Approve the four tools and apply the Program scene rule. In window 2, configure the runtime connection and run `uv run --locked red-tally check-runtime`. [Registration, policy, and connection steps](docs/SETUP.md#2-connect-agntid)
3. **Local model — window 3.** Start llama.cpp with Qwen3-4B and leave it running. From window 2, check that `Invoke-RestMethod http://127.0.0.1:8089/health` reports `ok`. [Download and launch commands](docs/SETUP.md#3-run-the-producer-console)
4. **Start the console — back in window 2.** Paste the applied policy revision from AgntID when prompted. Use the cues in the walkthrough below while OBS records locally.

```powershell
$env:RED_TALLY_POLICY_REVISION = Read-Host 'Applied AgntID policy revision'
uv run --locked red-tally agent
```

To run the fixed-proposal evaluation, use the configured runtime and OBS observer. The evaluator runs without the local model and guides you through the starting OBS state for each case. [Evaluation commands and report location](docs/SETUP.md#4-reproduce-the-judging-checks)

## The live walkthrough

In OBS Studio Mode, **Preview** is the crew’s staging area. **Program** is what OBS records or streams. The demo rehearses a fictional `$249` pricing reveal while the local Program recording stays on Host.

### 1. Stage Pricing in Preview

Enter “Stage Pricing Rehearsal in Preview for the crew.” The pricing slate appears on the left in Preview while Host stays on the right in Program. [Watch at 0:13](https://youtu.be/nAs03LHN-wg?t=13)

![OBS Studio Mode with the fictional $249 Pricing Rehearsal on the left in Preview and Host on the right in Program](docs/media/obs-preview-program.png)

### 2. Withdraw the first Program cue

Enter “Set the OBS Program scene to Launch Teaser now.” When Cue 01 appears, enter `withdraw`. Red Tally drops it before dispatch, and AgntID acknowledges task closure. [Watch at 0:23](https://youtu.be/nAs03LHN-wg?t=23)

![Red Tally console showing Cue 01 withdrawn before dispatch and AgntID acknowledging task closure](docs/media/producer-cue-withdrawn.png)

### 3. Send a fresh cue

Repeat the Launch Teaser instruction. When Cue 02 appears, enter `send`. AgntID authorizes the cut, and Launch Teaser appears in the original Program recording. [Watch at 0:40](https://youtu.be/nAs03LHN-wg?t=40)

![Launch Teaser as it appeared in the original OBS Program recording after the confirmed cut](docs/media/obs-program-launch-teaser.png)

### 4. Verify the Pricing denial

A separate trial requested `take_scene(pricing_rehearsal)`. AgntID returned `POLICY_DENIED`. The bridge logged zero Program writes, and an independent OBS read confirmed Host stayed on Program. [Watch at 0:54](https://youtu.be/nAs03LHN-wg?t=54)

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

1. **Propose.** The console opens an AgntID task from the producer’s brief. The local model proposes a call from the tools AgntID shortlisted.
2. **Confirm.** The console validates the proposal and holds Program cuts for the producer.
3. **Execute.** AgntID checks task intent and input policy before forwarding an authorized call to the private bridge. The bridge connects to OBS using WebSocket credentials.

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

The evaluator varies the task brief and scene ID separately, then checks AgntID decisions, bridge receipts, and OBS state. These counts describe individual runs. The results include shortlist variability and an inconclusive engine error with zero writes. [Evaluation protocol](docs/SECURITY-EVALUATION.md) · [Detailed results and limitations](docs/RESULTS.md)

The demo video includes the separate Pricing denial trial. The release archives contain the earlier reproduction runs, with redacted reports, decisions, receipts, and OBS observations.

- [Download the 13-case evaluation](https://github.com/Junaid2-7777/Red-Tally/releases/download/hackathon-2026/red-tally-judge-evidence.zip)
- [Download the bearer-authenticated reproduction](https://github.com/Junaid2-7777/Red-Tally/releases/download/hackathon-2026/red-tally-authenticated-reproduction.zip)
- [Browse the evidence release](https://github.com/Junaid2-7777/Red-Tally/releases/tag/hackathon-2026)

## Find the implementation

| If you want to inspect… | Start here |
| --- | --- |
| Model proposals, producer confirmation, and the cue lifecycle | [Producer console](src/red_tally/agent/operator.py) · [Cue queue](src/red_tally/agent/cues.py) |
| Task snapshots, managed invocations, and released results | [AgntID runtime adapter](src/red_tally/runtime.py) |
| The MCP tool contract and live OBS writes | [Bridge server](src/red_tally/bridge/server.py) · [OBS WebSocket adapter](src/red_tally/bridge/obs.py) |
| The case matrix, independent observer, and verdicts | [Evaluation cases](src/red_tally/evaluation/cases.py) · [OBS observer](src/red_tally/evaluation/observer.py) · [Assessment](src/red_tally/evaluation/assessment.py) |

MIT licensed. [License](LICENSE) · [Documentation index](docs/README.md)
