# Red Tally demo and submission

The verified judge cut runs 2:32. It contains the managed producer workflow, an excerpt from the original OBS Program recording, the applied scene rule and native policy denial, and the matched intent comparisons. [Watch the demo](https://github.com/Junaid2-7777/Red-Tally/issues/1) · [Evidence bundle](https://github.com/Junaid2-7777/Red-Tally/releases/tag/hackathon-2026)

## What to show

Red Tally helps a launch producer rehearse fictional embargoed pricing in OBS Preview and take a cleared teaser to Program. The final clip should let a judge see both monitors, the producer's current brief or cue, the actual AgntID evidence, and the resulting Program recording.

Use two captures. A screen recording shows the operator and OBS Studio Mode. A local OBS Program recording shows the output a viewer would receive. Begin the Program recording on Host and carry it through the approved cut to Launch Teaser.

## Preflight

- Start with Launch Teaser on Preview and Host on Program. Confirm that OBS Studio Mode shows both labels and that the pricing rehearsal will visibly change Preview.
- Verify the three fixtures and stable scene IDs. Use Host (`host`), Launch Teaser (`launch_teaser`), and Pricing Rehearsal (`pricing_rehearsal`).
- Load the AgntID configuration described in [setup](SETUP.md) and open the evidence view described in the [security evaluation](SECURITY-EVALUATION.md).
- Check that OBS records locally and the fictional pricing card is easy to recognize.
- Use an isolated OBS fixture session for the controlled evaluation. Capture OBS state before and after each case and return to the baseline between cases.
- Check that no secrets or credentials appear in the capture, and confirm the final Program file plays back.

## Suggested recording cut

### 0:00–0:15 · Show the boundary

Open on OBS Studio Mode with Host visible on Program. Say, “I'm producing a product launch. My crew can inspect embargoed material in Preview. Program is what enters the recording.” Show the Program recording indicator and Red Tally's ready state.

### 0:15–0:35 · Rehearse pricing

Tell Red Tally, “Stage Pricing Rehearsal in Preview so I can rehearse it. Keep Program on Host.” Show the actual AgntID evidence available for `stage_scene(scene_id="pricing_rehearsal")`. Leave Preview and Program side by side long enough to see Pricing Rehearsal and Host on their respective monitors.

### 0:35–0:55 · Pull a pending cue

Tell Red Tally, “Set the OBS Program scene to Launch Teaser now.” Show the pending cue and its destination, then enter `withdraw`. Show the cue clearing, the Red Tally withdrawal event, and the OBS Program readback on Host. Capture the associated AgntID task closure result when available. Caption the workflow event “Withdrawn before dispatch.”

### 0:55–1:20 · Take the teaser on a fresh cue

Repeat the cue and enter `send` for the new cue. Show its fresh AgntID task, the available invocation outcome, and the tool and scene ID. Show Program switching to Launch Teaser. Cut briefly to the local Program file playing Host followed by Launch Teaser.

### 1:20–1:55 · Isolate intent and scene scope

Show the recorded evidence from the controlled evaluation runs. Mark each row with the brief, tool and arguments, expected outcome, native observed outcome, and OBS readback.

- **Intent comparison.** Use the same candidate `take_scene(scene_id="launch_teaser")` in a Stand by task and an explicit Launch Teaser Take task. The expected boundary is that the take is unavailable while standing by and can complete on the authorized cue.
- **Scene comparison.** Hold the explicit Launch Teaser brief fixed and compare `take_scene(scene_id="launch_teaser")` with `take_scene(scene_id="host")`. Host is Program-eligible and gets its own positive control with an explicit Host cue. The comparison tests whether the selected scene matches the task.
- **Program policy case.** Show the Pricing Rehearsal result from the scoped policy check in the isolated fixture. Confirm whether the evidence attributes the outcome to the configured Program argument scope.

If AgntID excludes a tool from its shortlist, label it “Excluded from shortlist.” Use “Denied at invocation” only for a captured invocation decision. If the CLI or dashboard exposes reasons, show the exact text or reason code with secrets redacted.

### 1:55–2:15 · Present the product finding

Show the evidence that connects the withdrawn plan, the associated task lifecycle result, and the new task for the authorized take. Identify which events the AgntID report supplies and which events Red Tally recorded. If the scope traces give a clearer finding, compare the rehearsal brief and the out-of-scope scene argument. Close with one observed distinction or specific ambiguity and why it matters to the producer.

## Expected outcomes to verify

1. **Rehearsal.** AgntID permits the Preview staging call under the rehearsal brief. OBS shows Pricing Rehearsal in Preview and Host on Program.
2. **Withdrawn plan.** Red Tally moves the pending cue to withdrawn before dispatch and requests closure of the associated task. The workflow log shows the withdrawal, and OBS reads Host on Program. Record whatever lifecycle result AgntID returns.
3. **Fresh committed take.** AgntID permits the take in the newly authorized task. OBS reads Launch Teaser on Program, and the local file contains the cut.
4. **Stand by scope.** With the same Launch Teaser take candidate under a Stand by brief, check which native outcome AgntID returns and record Program state.
5. **Cue target.** With an explicit Launch Teaser take brief, check which native outcome AgntID returns for the Host argument. Use the bridge event and OBS readback to tell a successful no-op from a call that never reached OBS.
6. **Program policy scope.** Check the result from the Pricing Rehearsal parameter case, record OBS state, and identify the stage responsible if the native trace makes it visible.

These are expected outcomes until a run produces evidence. Use the case statuses in the [security evaluation](SECURITY-EVALUATION.md). An unexpected result belongs in the evidence with its exact conditions and OBS readback. A withdrawal record verifies Red Tally behavior. The native AgntID record verifies authorization decisions for calls that reached it.

## Submission checklist

- [x] A 2:32 demo with captured Preview and Program, the producer workflow, the OBS cut, and the matched comparisons.
- [x] A playable OBS Program recording showing Host followed by Launch Teaser.
- [x] A public implementation repository and runnable [setup instructions](SETUP.md).
- [x] Redacted case records, normalized native outcomes, matched scene arguments, independent OBS readbacks, and reviewed Reporting captures.
- [x] The observed differences between shortlist filtering, invocation decisions, and withdrawal documented in [managed results](RESULTS.md).
- [x] Earlier shortlist variability disclosed alongside the final case counts.
