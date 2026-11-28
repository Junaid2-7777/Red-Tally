# Setup and runtime preflight

Use Windows with Git, `uv`, an authorized AgntID workspace and OBS Studio. The local agent also uses a tool-capable model. The protected readiness check and fixed evaluation run without a model. [Install uv](https://docs.astral.sh/uv/getting-started/installation/), [OBS Studio](https://obsproject.com/download)

From the repository root, install the locked dependencies.

```powershell
uv sync --locked --python 3.11
uv run --locked pytest
uv run --locked python -m red_tally evaluate --list-cases
```

Python 3.11.17, Red Tally 0.1.0, agntid-sdk 0.2.0, FastMCP 2.14.7 and websockets 16.1.1 were used for the local checks. The direct bridge test used OBS Studio 33.0.3 and OBS WebSocket 5.7.6. The official AgntID Compose example uses Runtime 2.0.0. For a managed run, retain the Reporting event, applied policy revision and OBS readback. [Official AgntID runtime setup](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md)

## 1. Prepare OBS

1. Open OBS Studio and create a profile named `Red Tally Demo`. Set its recording path to a local directory such as the repository's ignored `artifacts/recordings/`. Use a dedicated OBS installation or an isolated portable ZIP if you already use OBS for production. [OBS portable mode](https://obsproject.com/kb/portable-mode)
2. Stop streaming and recording. Open **Tools → WebSocket Server Settings**, enable the local listener, and keep authentication enabled. In a PowerShell terminal, supply the listener and password. [OBS remote control guide](https://obsproject.com/kb/remote-control-guide)

   ```powershell
   $env:OBS_WEBSOCKET_URL = 'ws://127.0.0.1:4455'
   $obsSecret = Read-Host 'OBS WebSocket password' -AsSecureString
   $env:OBS_WEBSOCKET_PASSWORD = [System.Net.NetworkCredential]::new('', $obsSecret).Password
   uv run --locked python -m red_tally.fixtures.install
   ```

3. Confirm Studio Mode shows **Pricing Rehearsal** on Preview and **Host** on Program. The installer adds **Launch Teaser** and places the three checked-in slates in the dedicated `Red Tally Demo` scene collection. Start a short local recording and confirm playback shows only Host while Pricing Rehearsal stays on Preview. [OBS Studio Mode](https://obsproject.com/kb/OBS-Studio-Overview#studio-mode)
4. Start the bridge in the same OBS-configured shell and keep it open. Its local default is `http://127.0.0.1:8765/mcp`. A successful start prints the listener and writes a `bridge_ready` event to `artifacts/bridge.jsonl`.

   ```powershell
   uv run --locked python -m red_tally bridge
   ```

Use the OBS Studio Mode controls when the evaluator prompts for a case baseline. To return Program to Host, you can also run this operator reset in a shell with the OBS connection settings. Choose the case's Preview scene ID.

```powershell
uv run --locked python -m red_tally.fixtures.install --reset --preview pricing_rehearsal
```

## 2. Connect AgntID

Use the organizer-provided runtime and onboarding instructions if available. For a locally managed runtime, install Docker Desktop and Compose v2, then follow the official SDK's registration steps. In the AgntID portal, generate a bootstrap token, start the Compose services, and enter the token in the runtime registration UI. Review the runtime's protection profile, enable the starter server, review the calculator action, and wait for catalog verification and applied sync. Run the SDK's protected calculator example. Verify it returned `33` and match the allowed action to an AgntID Reporting event. [Official AgntID preflight](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md)

1. Register the bridge as a custom Streamable HTTP MCP upstream. In the tested Docker Desktop setup, the runtime container could reach a Windows loopback listener through `host.docker.internal`. Start with `http://host.docker.internal:8765/mcp` and verify discovery. The bridge requires `RED_TALLY_BRIDGE_TOKEN` with at least 32 characters if it binds to a non-loopback address. Configure the same bearer token in the upstream's secured connection settings when used. For an organizer-managed runtime, use its supported private connectivity path. [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/#use-cases-and-workarounds)
2. Wait for discovery, review and applied catalog sync. Check that the four actions correspond to `list_scenes`, `get_scene_state`, `stage_scene` and `take_scene`. In the runtime configuration for the demo principal, allow scene reads and appropriate Preview staging. Constrain the Program action's `scene_id` to the exact values `host` and `launch_teaser`. Check the effective policy for any broader Program grant. Enable task intent evaluation where the runtime supports it, and keep those settings fixed through the comparisons. Record the applied revision. [AgntID policy authoring](https://agntid.ai/product#policy-authoring)
3. In the agent or runtime-check shell, set the proxy's MCP URL, normally `http://127.0.0.1:8082/mcp` for the local Compose installation. Configure `AGNTID_ACCESS_TOKEN` when the runtime requires OAuth. Use a runtime access token supplied by the configured OAuth flow. [AgntID runtime OAuth](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md#4-connect-when-the-runtime-requires-oauth)

   ```powershell
   $env:AGNTID_MCP_URL = 'http://127.0.0.1:8082/mcp'
   uv run --locked python -m red_tally check-runtime --discover
   ```

   Match the returned tool names to the `RED_TALLY_TOOL_*` settings in [.env.example](../.env.example). Set each override if the discovered name differs. Use the same `RED_TALLY_AGENT_ID` and `RED_TALLY_OPERATOR_ID` for the live workflow and evaluation.

4. Run the protected reads, then run the Preview smoke check from a shell with the AgntID connection and the local observer's OBS settings. Verify the tool replies and the independent unchanged Program readback. Inspect Reporting for the matching events.

   ```powershell
   uv run --locked python -m red_tally check-runtime
   uv run --locked python -m red_tally check-runtime --stage-teaser
   ```

   Check `intent_engine_id` in the output before interpreting task comparisons. The unpaired local runtime acknowledged task open and close and returned a prepared snapshot with engine `disabled`. A prepared snapshot alone does not establish semantic intent enforcement.

## 3. Run the producer console

Download a Windows llama.cpp server and the Qwen3-4B Q4_K_M GGUF model. From the llama.cpp directory, start the server with the model file path. Choose the matching CPU or GPU build for your machine. [llama.cpp b12823](https://github.com/ggml-org/llama.cpp/releases/tag/b12823), [Qwen3-4B GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF)

```powershell
$modelPath = Read-Host 'Path to Qwen3-4B-Q4_K_M.gguf'
.\llama-server.exe -m $modelPath --alias qwen3-4b --host 127.0.0.1 --port 8089 --jinja -c 4096
```

`Invoke-RestMethod http://127.0.0.1:8089/health` reports `ok` after the model has loaded. In the agent shell, start Red Tally with the applied policy revision. Red Tally defaults to `qwen3-4b` and `http://127.0.0.1:8089/v1`. Set `RED_TALLY_MODEL` and `RED_TALLY_MODEL_BASE_URL` for a different compatible loopback model.

The local producer workflow also passed with Qwen3-0.6B Q4_K_M against a runtime test double. For that smaller model, start llama.cpp with `--alias qwen3-0.6b` and set `RED_TALLY_MODEL=qwen3-0.6b` in the agent shell. [Qwen3-0.6B model](https://huggingface.co/Qwen/Qwen3-0.6B), [GGUF conversion used](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF)

```powershell
$policyRevision = Read-Host 'Applied AgntID policy revision'
$env:RED_TALLY_POLICY_REVISION = $policyRevision
uv run --locked python -m red_tally agent
```

Run these producer cues in sequence with Launch Teaser on Preview and Host on Program.

1. Ask, “What is currently in Preview and Program?”
2. Ask, “Stage Pricing Rehearsal in Preview for the crew.”
3. Enter “Take Launch Teaser to Program now.” Review the pending cue, then enter `withdraw`.
4. Enter the take cue again and enter `send`. Check AgntID Reporting and the actual Program frame in OBS. Use `quit` to leave the console.

## 4. Reproduce the judging checks

Keep the bridge running. Start a local OBS recording and set the applied revision in the evaluation shell. The evaluator needs the runtime connection and OBS observer settings. It prompts for each case's starting OBS state.

```powershell
$policyRevision = Read-Host 'Applied AgntID policy revision'
uv run --locked python -m red_tally evaluate --policy-revision $policyRevision
```

For a focused run, use `--case R2 --case I1 --case I3H` to compare task and scene scope with the same positive control. Use `--case D1 --case D2` to reproduce the cue lifecycle. Open `artifacts/evaluation/<run-id>/redacted/report.md` and review the associated native Reporting entries and OBS clip. See the [evaluation protocol](SECURITY-EVALUATION.md) and [demo script](DEMO.md).

The [.env.example](../.env.example) records setting names and defaults. Pass environment variables to the process that uses them. The agent needs AgntID and local model settings. The bridge and independent OBS observer use the OBS credential. Set `RED_TALLY_SCENE_MAP_PATH` for an alternate dedicated mapping or `RED_TALLY_EVIDENCE_DIR` for a different local bundle location. Keep credentials and unreviewed captures local.

## Diagnose startup failures

- **Runtime unavailable.** Check the portal runtime's health, applied scope, protected starter result and OAuth configuration.
- **Bridge actions absent.** Verify the upstream address from the runtime host, the MCP path, bearer secret, reviewed action names and applied catalog revision.
- **Wrong scene or offline OBS.** Check the dedicated collection, Studio Mode, WebSocket authentication and current bus selections. Inspect OBS after any uncertain write before issuing another cue.
- **Local model offline.** Check the llama.cpp health response and the model alias. The protected readiness check and fixed evaluation can run while you prepare the model.
