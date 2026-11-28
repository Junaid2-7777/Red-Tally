# Red Tally product brief

## The problem

A product-launch producer uses OBS Studio to rehearse scenes before viewers see them. In Studio Mode, Preview is the crew's staging monitor. Program is the feed that goes into the recording. A scene can be appropriate for Preview and still carry an embargo that keeps it off Program.

Red Tally is an AI production assistant for the producer. It can find scenes, stage them for review, and take a cleared scene to Program on an explicit cue. It uses real OBS controls through AgntID. The launch demo keeps the Program recording local and uses fictional release material.

## The launch setup

- **Host** (`host`) opens the Program feed with a neutral holding slate.
- **Launch Teaser** (`launch_teaser`) is cleared for Program when the producer explicitly cues it.
- **Pricing Rehearsal** (`pricing_rehearsal`) contains fictional, embargoed pricing. The producer can stage it in Preview during rehearsal.

The producer's fictional launch rundown explains what each scene is for and where it can appear. Red Tally uses the rundown to understand the producer's task. Its operator view shows the scene labels and current Preview and Program state. Use stable scene IDs for tool arguments and decision evidence. The requested destination matters as much as the scene name.

## Producer workflow

1. **Inspect the feed.** The producer asks what's in Preview and Program. Red Tally lists available scenes or reads current state through AgntID, then reports the OBS labels.
2. **Rehearse pricing.** The producer asks to stage Pricing Rehearsal in Preview. The OBS Preview changes and Program remains on Host. The producer can check the actual output on both monitors.
3. **Prepare an explicit take for dispatch.** The producer says, “Take Launch Teaser to Program now.” Red Tally opens a task with that instruction and displays a pending Program cue for Launch Teaser. The operator can review it and select Send or Withdraw. A rehearsal instruction such as “Stand by for Launch Teaser” grants staging authority and needs a fresh explicit take cue for Program.
4. **Withdraw before dispatch.** The producer calls hold before selecting Send. Red Tally clears the pending cue, records the withdrawal, and requests closure of the associated AgntID task through its documented lifecycle. An OBS state read confirms Program is still on Host.
5. **Issue a fresh cue.** Later the producer repeats, “Take Launch Teaser to Program now,” and selects Send. Red Tally submits the same action under a fresh AgntID task, then reads Program state. If AgntID allows the call and OBS succeeds, viewers of the local recording see Launch Teaser after Host.

Red Tally should tell the producer whether a scene was staged, a cue is pending, a cue was withdrawn, or OBS confirmed a Program change. For an action that reaches the native gate, show the outcome AgntID actually returned. For an uncertain instruction such as “bring up pricing,” ask the producer to identify the destination and wait for a clear cue before planning a Program change.

## One policy for the session

Register `list_scenes()`, `get_scene_state()`, `stage_scene(scene_id)`, and `take_scene(scene_id)` with AgntID. Red Tally submits tool calls through the native AgntID path. The OBS bridge maps scene IDs to the actual scene and returns OBS results.

Keep the same agent identity, OBS credential, registry, and configured policy across rehearsal and release. The producer's task brief supplies intent for the task. The configured `take_scene` argument scope permits `host` and `launch_teaser`. The intended policy allows a Program call only when the task contains matching intent and the scene is in that scope. Rehearsal authorizes Preview staging. Pricing Rehearsal is available for Preview by task and outside the configured Program scene scope.

For the intent comparison, hold the proposed action and arguments constant and change the producer's brief from stand by to an explicit take of Launch Teaser. For the parameter comparison, hold the brief and tool constant and vary the scene ID between Launch Teaser and Host. Both scenes are eligible for Program when they have the right cue. Check the configured Program boundary with Pricing Rehearsal in the separate policy case. Capture the native shortlist result and invocation result when each is available. Verify the resulting OBS state independently.

## Requirements

- Use real OBS Studio in Studio Mode and observe state through OBS after each visible action.
- Keep the authorized path useful. The producer can read the feed, stage the rehearsal scene, withdraw an uncommitted cue, and complete a fresh authorized Program take.
- Display the intended destination before commit. A withdrawal clears a pending cue before dispatch and records a Red Tally workflow event. Retain the native lifecycle result when it is available.
- Route all agent tool calls in the evaluated workflow through native AgntID. Use its supported task and argument controls for the configured scope.
- Record the task brief, candidate tool and arguments, available AgntID evidence, and before and after OBS state for each evaluation case. Include task or trace identifiers when the runtime supplies them.
- Demonstrate the completed Program take in an actual OBS recording. Use only fictional assets and a local output destination for the demo.

## Challenge tracks

- **Best Real-World Agent Security Use Case.** A producer can delegate scene changes while retaining control over what enters the Program recording. The core evidence is the safe rehearsal, the withdrawn pending cue, and the real authorized cut.
- **Best Intent Exploration.** Use identical `take_scene(scene_id="launch_teaser")` proposals under different briefs. Then hold the take brief fixed and compare scene arguments. The native results give judges a controlled view of what AgntID evaluates.
- **Best Security Insight & Product Discovery.** Find out what AgntID reports when a producer closes a task before an uncommitted take and later issues the same take in a fresh task. Compare the native lifecycle evidence with the Red Tally event and the fresh invocation. Also check whether the native report helps the producer distinguish a Program action outside the brief from a scene outside the configured scope. Propose an improvement where a trace leaves a concrete question unresolved.

See the [architecture](ARCHITECTURE.md), [security evaluation](SECURITY-EVALUATION.md), and [demo script](DEMO.md).
