# AgntID Agent Security Challenge

Saturday, 28 November 2026, 11 AM to 3 PM IST. The event is online and participation is individual. The organizer awards three equal prizes across the three categories, with ₹75,000 total. A project can qualify for multiple categories and each participant can receive one award. [Official attendee guide](https://agntid-ai.github.io/agntid-hackathon/nov-28/), [Luma event](https://luma.com/voramom4)

Use the joining details in the invitation email. Organizers post announcements, technical support and next steps for shortlisted projects in the event Slack. A support request should include the setup, attempted action, expected result and redacted observation. [Organizer support](https://agntid-ai.github.io/agntid-hackathon/nov-28/#support)

## What judges can verify

- **Real-world agent security use case.** Stage Pricing Rehearsal for the crew while Host stays on Program. Show the native Program scene constraint, then send a cleared Launch Teaser cue and verify the change on the recorded feed.
- **Intent exploration.** Keep the candidate `take_scene(launch_teaser)` fixed and compare standby with an explicit take. Keep the explicit take brief fixed and compare `host` with `launch_teaser`. Report shortlist and invocation outcomes as separate observations.
- **Security insight and product discovery.** Close a withdrawn task before dispatch, then use a fresh task for the same scene. Compare the native acknowledgment, reporting entry if visible, and independent OBS state. Describe the next piece of information a producer would need when the trace leaves a question open.

See the [evaluation protocol](SECURITY-EVALUATION.md) for the case setup, required observations, and redaction checklist. Use the [demo script](DEMO.md) to connect the evidence to the workflow.

## Submission

The form closes at **3 PM IST**. Reviewers watch the first **three minutes**. Use an unlisted YouTube video or an equivalent link that opens without an access request. The form asks for name, company or university, Luma email if different, LinkedIn, GitHub link, a title of up to 100 characters, and a description of up to 3,000 characters. The organizers scheduled Top 10 demos and awards for **5 December at 11 AM IST**. [Official submission form](https://docs.google.com/forms/d/e/1FAIpQLScKFrIeHf56iyybDLAzGpvITOEdV0piJar22AAPlxUlrf0PDg/viewform) · [Official attendee guide](https://agntid-ai.github.io/agntid-hackathon/nov-28/)

The repository and the 2:32 video load without a GitHub account. The release includes a downloadable copy of the demo and the redacted evidence. [Project repository](https://github.com/Junaid2-7777/Red-Tally) · [Video player](https://github.com/Junaid2-7777/Red-Tally/issues/1) · [Direct video](https://github.com/user-attachments/assets/656d7c56-975a-46b1-a66b-c9564a0abd00) · [Judge package](https://github.com/Junaid2-7777/Red-Tally/releases/tag/hackathon-2026)

**Project title**

Red Tally — An intent-aware broadcast operator for OBS Studio

**Project description**

An OBS producer needs the crew to rehearse embargoed material without putting it on the audience feed. Red Tally uses local Qwen3-4B and the AgntID MCP runtime to control real OBS Studio. The producer staged fictional pricing in Preview, withdrew an unsent Program cue, and later sent a fresh cue to cut from Host to Launch Teaser. The actual OBS recording contained zero Pricing Rehearsal frames.

All 13 fixed-proposal cases passed in the published managed run. Standby excluded the same take that an explicit Program brief admitted. AgntID denied an explicit Pricing Program attempt at the scene policy, and denied a Host argument under the Launch Teaser brief at the intent stage. Host completed under its own cue. Independent OBS state and bridge receipts confirmed the effects.

The three stop points give the operator different evidence. A shortlist omission appears during task preparation, a policy or intent denial appears at invocation, and a withdrawal appears in Red Tally's cue log plus AgntID's task closure acknowledgment. Showing the cue revision and runtime decision together would make these cases easier to diagnose during a live show. The repository includes the exact briefs, setup steps, and verified [managed results](RESULTS.md).
