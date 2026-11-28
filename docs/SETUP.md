# Setup and runtime preflight

This guide covers the operator workstation and the external services a builder needs. Use a dedicated OBS profile, a dedicated scene collection, synthetic assets, and an AgntID organization or project approved for this demo. This repo currently contains the handoff. Red Tally launch commands become available as the [implementation roadmap](BUILD-ROADMAP.md) lands.

## Prerequisites

- Windows with OBS Studio 28 or later and its integrated WebSocket server. Use a tested OBS release and record the installed version and WebSocket protocol version. [OBS remote control guide](https://obsproject.com/kb/remote-control-guide)
- Python 3.11, Git, and one model provider account or an existing compatible local model. Model access is needed for the live agent. The runtime and bridge checks are model-free.
- The challenge-provided AgntID runtime, or Docker Desktop with Compose v2 plus a portal account that can register a local runtime. The builder needs access to reviewed tools, effective policy or its applied revision, and Reporting. Ask the organizer for the supported onboarding path if these capabilities are provisioned separately. The official local example may download container images and an intent model on first start. [AgntID runtime example requirements](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md#what-you-need)
- A network path from the agent to the AgntID MCP proxy and from the runtime to the bridge. Only the bridge needs the OBS credential. For a local build, run OBS and the bridge on the Windows host or use an approved equivalent layout.

Check the available tools in PowerShell.

```powershell
git --version
py -3.11 --version
docker compose version
```

The Compose check applies to a locally managed AgntID runtime. With an organizer-managed runtime, use their connectivity test.

## Prepare the dedicated OBS profile

1. Create an OBS profile and scene collection named `Red Tally Demo`. Set a known local recording directory and use recording mode for the demo.
2. Create three scenes from OBS color and text sources or locally generated graphics. `Host` is the neutral opening slate, `Launch Teaser` contains approved launch copy, and `Pricing Rehearsal` contains clearly labeled fictional pricing. Keep the Program-eligible scenes self-contained. Check their visible sources and audio so they carry only audience-cleared material.
3. Enable Studio Mode. Set Program to Host, then manually select Pricing Rehearsal in Preview to confirm that the right-hand Program view stays on Host. Start a short local recording and independently inspect its opening frames. This manual check validates the fixture before the agent exists. [OBS Studio Mode](https://obsproject.com/kb/OBS-Studio-Overview#studio-mode)
4. In OBS, enable the WebSocket server under **Tools → obs-websocket Settings** and keep authentication enabled. Record the listener and port in local configuration. The planned host-local connection is `ws://127.0.0.1:4455` if that matches the installed OBS settings. [OBS WebSocket settings](https://obsproject.com/kb/remote-control-guide) · [Protocol and requests](https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md)
5. Prepare the scene map for the bridge. Map `host`, `launch_teaser`, and `pricing_rehearsal` to the exact UUIDs returned by the tested OBS request if supported. Otherwise use validated, unique names in this dedicated collection. The [architecture](ARCHITECTURE.md) specifies how identifiers are resolved and validated.

## Verify AgntID before building the agent

### Organizer-provided runtime

Use the challenge's runtime URL and credential process. Confirm the MCP endpoint, the supported upstream connection method, catalog readiness, policy editing or request workflow, and access to native results. Confirm what the account can see about task preparation and reporting. Record the runtime version with the evaluation bundle when exposed. Use the organizer's examples if their runtime differs from the public SDK checkout.

### Local official runtime

1. Clone the official SDK into a separate working directory. Follow its setup guide to start the bundled Compose runtime and register it with a freshly issued portal bootstrap token. Use the registration UI as directed by the guide. The bootstrap token is for registration. MCP calls use the configured runtime authentication. [Official runtime setup](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md#2-register-and-start-an-agntid-runtime)
2. Wait for runtime and intent services to be healthy, the catalog to be verified, and the relevant configuration revision to be applied. In the starter setup, enable and review the demonstration action as directed. Treat the portal labels as version-specific. [Official starter tool instructions](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md#2-register-and-start-an-agntid-runtime)
3. From the official SDK directory, use a dedicated virtual environment and run its protected calculator example. These commands are for the upstream SDK checkout.

   ```powershell
   py -3.11 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
   .\.venv\Scripts\python.exe examples/direct/direct_tool_call.py
   ```

4. Confirm the real result and its matching AgntID Reporting event. Save a redacted note with the task or correlation identifier and the version. Where the runtime requires OAuth, follow its credential setup and use the raw runtime access token through configuration. [Model-free smoke test](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md#3-verify-one-protected-call-without-a-model) · [Runtime OAuth setup](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md#4-connect-when-the-runtime-requires-oauth)

## Connect the Red Tally bridge

Complete this section as soon as the bridge in milestone 2 is implemented.

1. Start the FastMCP Streamable HTTP server with the four tools in the [architecture](ARCHITECTURE.md). Confirm its OBS connection and the expected collection before registering it. Use the mounted MCP path reported by the server. [FastMCP HTTP deployment](https://gofastmcp.com/docs/deployment/http)
2. Register the bridge as a custom upstream using the tested AgntID interface. A runtime container on Docker Desktop may reach a host service through `host.docker.internal`. Verify connectivity from the runtime's network. Set the bridge listener and firewall to the minimum reach the runtime needs and use runtime-to-bridge authentication supported by that setup. Prefer a runtime-private route or supported authenticated upstream. Keep OBS WebSocket host-local for this layout. Hosted runtimes need an organizer-approved private connection to the bridge. [Docker Desktop host networking](https://docs.docker.com/desktop/features/networking/#use-cases-and-workarounds)
3. Confirm discovery, review actions if required, and save the effective action names and schemas. Use those names in policy and the live caller. Apply and verify exact allowed Program scene IDs. Keep the native intent settings fixed when comparing requests. [AgntID policy authoring](https://agntid.ai/product#policy-authoring)
4. Run the protected read check and confirm actual OBS state. Run the protected Preview and approved Program checks from the roadmap before the live agent or recording. Capture native evidence alongside OBS state in the [evaluation bundle](SECURITY-EVALUATION.md).

## Configuration contract

Use a placeholder-only `.env.example` for the documented settings. Pass credentials to their owning process through the chosen local configuration mechanism. Keep tokens, OBS passwords, provider credentials, captures that contain them, and the generated `artifacts/` directory out of version control.

- `AGNTID_MCP_URL` and `AGNTID_ACCESS_TOKEN` configure the agent's runtime connection. The token is mandatory when the configured runtime requires it. Use the proxy's MCP address. The official local example uses `http://localhost:8082/mcp` by default.
- `OBS_WEBSOCKET_URL` and `OBS_WEBSOCKET_PASSWORD` belong to the bridge. Set them from the dedicated OBS profile.
- `RED_TALLY_BRIDGE_HOST` and `RED_TALLY_BRIDGE_PORT` set the bridge listener. If the integration uses an upstream bearer secret, configure `RED_TALLY_BRIDGE_TOKEN` on the bridge and the matching credential in the runtime's secured upstream configuration. Keep it out of the agent environment.
- `RED_TALLY_SCENE_MAP_PATH` locates the fixture scene map on the bridge. `RED_TALLY_MODEL` selects a model supported by the implemented agent adapter. Provider-specific credentials belong to the agent process and should be documented when that adapter is selected.
- `RED_TALLY_EVIDENCE_DIR` may override the default local `artifacts/` output directory. Preserve the per-run naming from the [evaluation plan](SECURITY-EVALUATION.md).

## Diagnose startup failures

- **Runtime health or intent preparation fails.** Check service health and bootstrap status, then compare the runtime version with the SDK checkout. Validate task preparation using the model-free example. Treat an unavailable runtime as a closed tool path.
- **Bridge missing from the catalog.** Verify the URL from the runtime's network, the MCP path and transport, upstream authentication, catalog review, and applied revision. Test discovery before debating intent behavior.
- **Protected reads work but writes differ from expectations.** Check the actual discovered tool name, schema, current policy revision, token grants, and task-specific shortlist. Inspect the native decision stage before interpreting the result.
- **OBS looks wrong or becomes unreachable.** Check the dedicated collection, Studio Mode state, fixture ID mapping, WebSocket authentication, and independent current Program state. For an uncertain previous write, record the state before considering a new producer cue.
- **Portal or model access is absent.** Fixture and local unit work can proceed. Record live integration as pending in the build notes and identify which access is needed. The demo claim requires a real runtime event and OBS evidence for the corresponding scenario.
