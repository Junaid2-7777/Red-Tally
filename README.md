# Red Tally

**An AI production assistant for OBS Studio.** Stage an embargoed scene for the crew, keep it out of the Program recording, and take a cleared scene live on the producer’s cue.

Red Tally builds on OBS Studio Mode. Preview is the crew’s monitor. Program is the feed viewers receive. The agent proposes tool calls from an AgntID task-scoped catalog. AgntID governs execution, and the producer has a chance to withdraw each pending Program cue before dispatch.

The managed run rehearsed Pricing in Preview, withdrew the first Program cue, and took Launch Teaser live on a fresh cue. All 13 matched policy and intent cases passed. The OBS recording contained zero Pricing Rehearsal frames.

[Watch the 2:32 demo](https://github.com/Junaid2-7777/Red-Tally/issues/1) · [Managed results](docs/RESULTS.md) · [Download the evidence](https://github.com/Junaid2-7777/Red-Tally/releases/tag/hackathon-2026)

<p>
  <img src="src/red_tally/fixtures/slates/pricing_rehearsal.png" width="48%" alt="Fictional Pricing Rehearsal slate for crew Preview">
  <img src="src/red_tally/fixtures/slates/launch_teaser.png" width="48%" alt="Launch Teaser slate cleared for the Program recording">
</p>

## Run the fixture

Install Python 3.11, `uv`, and OBS Studio. The [setup guide](docs/SETUP.md) covers the dedicated OBS collection, local recording, and AgntID registration. It also explains how to configure the private bridge and the exact Program scene scope.

```powershell
uv sync --locked --python 3.11
uv run python -m red_tally --help
```

The synthetic rundown contains three scenes. **Host** opens Program. **Launch Teaser** can go to Program on an explicit cue. **Pricing Rehearsal** is for crew Preview. Use the local recording path in the demo.

## Review the boundary

- The [attendee guide and submission checklist](docs/HACKATHON.md) connects the project to the three judging categories.
- The [architecture](docs/ARCHITECTURE.md) describes the runtime, model, cue queue, and OBS trust boundaries.
- The [evaluation protocol](docs/SECURITY-EVALUATION.md) varies the producer’s brief and requested scene separately. It tracks task setup, invocation evidence, and OBS state.
- The [demo script](docs/DEMO.md) reproduces the managed Preview rehearsal, withdrawal, Program cut, and policy comparison.

Use `uv run pytest` for local contract tests. The evaluation and demo guides identify the evidence needed for claims about a live AgntID decision and an actual OBS recording.
