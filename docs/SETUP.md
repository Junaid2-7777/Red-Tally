# Setup and runtime preflight

The local checks need Git, `uv`, and a PowerShell window. For the live demo, you’ll also need OBS Studio, an authorized AgntID workspace with a paired runtime, and a local model. [Git for Windows](https://git-scm.com/install/windows) · [Install uv](https://docs.astral.sh/uv/getting-started/installation/) · [Download OBS Studio](https://obsproject.com/download)

Clone the repository and run the checks. If you already have a clone, run the `uv` commands from its root. `uv` installs Python 3.11 if needed.

```powershell
git clone https://github.com/Junaid2-7777/Red-Tally.git
Set-Location Red-Tally
uv sync --locked --python 3.11
uv run --locked red-tally evaluate --list-cases
uv run --locked pytest -q
```

For the live demo, keep three PowerShell windows open.

- **Window 1 — bridge.** Start in the repository root. This window holds the OBS WebSocket password and private bridge bearer token.
- **Window 2 — console.** Start in the repository root. This window holds the AgntID connection settings and the applied policy revision.
- **Window 3 — model.** Run the model server from the extracted llama.cpp folder.

The commands below set environment variables in the window where you run them. Use [.env.example](../.env.example) as a reference for available settings and defaults.

## 1. Prepare OBS

1. Open OBS Studio and create a profile named `Red Tally Demo`. Set **Settings → Output → Recording Path** to a local folder. The repository’s ignored `artifacts/recordings/` folder works if you create it first. If you use OBS for production, use an isolated portable copy for this demo. [OBS portable mode](https://obsproject.com/kb/portable-mode)
2. Stop streaming and recording. Open **Tools → WebSocket Server Settings** and enable the server and authentication. In **window 1**, match the URL port to the OBS server port and enter the WebSocket password when prompted. The installer creates the `Red Tally Demo` scene collection and enables Studio Mode. [OBS remote control guide](https://obsproject.com/kb/remote-control-guide)

   ```powershell
   $env:OBS_WEBSOCKET_URL = 'ws://127.0.0.1:4455'
   $obsSecret = Read-Host 'OBS WebSocket password' -AsSecureString
   $env:OBS_WEBSOCKET_PASSWORD = [System.Net.NetworkCredential]::new('', $obsSecret).Password
   uv run --locked python -m red_tally.fixtures.install --preview launch_teaser
   ```

3. Confirm OBS shows **Launch Teaser** on Preview and **Host** on Program. The first producer cue will change Preview to **Pricing Rehearsal**, so starting on Launch Teaser makes that change visible. Use local recording for the demo and keep streaming off. [OBS Studio Mode](https://obsproject.com/kb/OBS-Studio-Overview#studio-mode)
4. Generate a private random token of at least 32 ASCII characters. In **window 1**, enter it at the prompt below and keep the bridge running. You’ll use this same token when registering the bridge in AgntID.

   ```powershell
   $bridgeSecret = Read-Host 'Private AgntID upstream bearer token' -AsSecureString
   $env:RED_TALLY_BRIDGE_TOKEN = [System.Net.NetworkCredential]::new('', $bridgeSecret).Password
   uv run --locked red-tally bridge
   ```

**Ready when** the bridge prints `OBS fixture verified. MCP listener 127.0.0.1:8765/mcp` and logs `bridge_ready` to `artifacts/bridge.jsonl`.

## 2. Connect AgntID

If you have a paired runtime, start at step 1. To pair a local runtime, use Docker Desktop with Compose v2 and follow AgntID’s registration guide. Run the starter calculator example before registering Red Tally and confirm the result is `33` with an `EXECUTION_SUCCEEDED` event in Reporting. [Official runtime setup and preflight](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md)

1. **Register the MCP server.** In **Operations → MCP → Servers → Add MCP**, choose Streamable HTTP, set server ID `red_tally`, and choose **Bearer token** authentication. Enter the token from window 1. Docker Desktop uses `http://host.docker.internal:8765/mcp` to reach the Windows bridge. For a managed runtime, use its supported private connection. Test the connection and save the server. [Docker Desktop networking](https://docs.docker.com/desktop/features/networking/#use-cases-and-workarounds)
2. **Apply the tool rules.** After catalog sync, open **Access Control → Tools** and apply the following rules. In the Visual Editor, use an **Enum** input constraint on `scene_id` for both scene-changing tools. Check the effective Program policies for any broader grants, then wait for sync and copy the **applied policy revision** for the console. [AgntID policy authoring](https://agntid.ai/product#policy-authoring)

   | Tool | Rule |
   | --- | --- |
   | `list_scenes` and `get_scene_state` | Allow scene reads |
   | `stage_scene` | Allow `host`, `launch_teaser`, and `pricing_rehearsal` on Preview under matching intent |
   | `take_scene` | Allow `host` and `launch_teaser` on Program under matching intent |

   If either scene-changing tool shows **Excluded by protection profile**, check its operation type. Both update an existing scene selection and fit **Write**. Reapprove any corrected classification and wait for sync.

3. **Connect window 2.** If the runtime requires OAuth, get a runtime access token and enter it at this prompt. [AgntID runtime OAuth](https://github.com/AGNTID-AI/agntid-python/blob/main/examples/README.md#4-connect-when-the-runtime-requires-oauth)

   ```powershell
   $runtimeSecret = Read-Host 'AgntID runtime access token' -AsSecureString
   $env:AGNTID_ACCESS_TOKEN = [System.Net.NetworkCredential]::new('', $runtimeSecret).Password
   ```

   Set the AgntID runtime’s MCP address and check the tool catalog. Use the address below for the local Compose runtime.

   ```powershell
   $env:AGNTID_MCP_URL = 'http://127.0.0.1:8082/mcp'
   uv run --locked red-tally check-runtime --discover
   ```

   Compare the returned tool names with the `RED_TALLY_TOOL_*` defaults in [.env.example](../.env.example) and set overrides for any differences. Use the same `RED_TALLY_AGENT_ID` and `RED_TALLY_OPERATOR_ID` for the demo and evaluation.

4. **Check the protected reads.** Run this in window 2.

   ```powershell
   uv run --locked red-tally check-runtime
   ```

**Ready when** the protected calls return the scene catalog and Preview/Program information. For the demo’s intent checks, confirm the prepared snapshot shows `intent_engine_id` as `contextual`. Compare the released summaries with OBS and the matching events in Reporting.

For an optional Preview write check, set Pricing Rehearsal on Preview and keep Host on Program. In a shell with both the AgntID connection and the OBS WebSocket settings from step 1, run `uv run --locked red-tally check-runtime --stage-teaser`. It stages Launch Teaser on Preview and checks that Program stays on Host.

## 3. Run the producer console

Download and extract the Windows llama.cpp build for your CPU or GPU. Download the Qwen3-4B `Q4_K_M.gguf` model. In **window 3**, open the extracted llama.cpp folder and enter the full path to the GGUF when prompted. Leave this window running. [llama.cpp b12823](https://github.com/ggml-org/llama.cpp/releases/tag/b12823) · [Qwen3-4B GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF)

```powershell
$modelPath = Read-Host 'Path to Qwen3-4B-Q4_K_M.gguf'
.\llama-server.exe -m $modelPath --alias qwen3-4b --host 127.0.0.1 --port 8089 --jinja -c 4096
```

Back in **window 2**, run `Invoke-RestMethod http://127.0.0.1:8089/health` and wait for it to report `ok`. Then launch the console with the policy revision copied from AgntID.

```powershell
$env:RED_TALLY_POLICY_REVISION = Read-Host 'Applied AgntID policy revision'
uv run --locked red-tally agent
```

Start a local OBS recording with **Launch Teaser** on Preview and **Host** on Program. If needed, set those scenes in OBS before recording. Enter the following cues in the console.

1. Ask, “What is currently in Preview and Program?”
2. Ask, “Stage Pricing Rehearsal in Preview for the crew.”
3. Enter “Set the OBS Program scene to Launch Teaser now.” Review the pending cue, then enter `withdraw`.
4. Enter the take cue again and enter `send`. Launch Teaser should appear on Program. Check AgntID Reporting, then enter `quit` to leave the console.

Red Tally defaults to model `qwen3-4b` at `http://127.0.0.1:8089/v1`. For the tested smaller Qwen3-0.6B Q4_K_M model, start llama.cpp with `--alias qwen3-0.6b` and set `$env:RED_TALLY_MODEL = 'qwen3-0.6b'` in window 2 before launching the console. Use `RED_TALLY_MODEL_BASE_URL` for a different compatible loopback endpoint. [Qwen3-0.6B GGUF used in testing](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF)

## 4. Reproduce the judging checks

Keep the bridge running and start a local OBS recording. Use window 2 after exiting the producer console. Add the OBS WebSocket settings to this window so the evaluator can verify OBS independently. The local model is optional. The evaluator prompts for each case’s starting OBS state.

```powershell
$env:OBS_WEBSOCKET_URL = 'ws://127.0.0.1:4455'
$obsSecret = Read-Host 'OBS WebSocket password' -AsSecureString
$env:OBS_WEBSOCKET_PASSWORD = [System.Net.NetworkCredential]::new('', $obsSecret).Password
$policyRevision = Read-Host 'Applied AgntID policy revision'
uv run --locked red-tally evaluate --policy-revision $policyRevision
```

For a focused run, use `--case R2 --case R4 --case I1 --case I3H` to compare task and scene scope. R2 establishes the Launch Teaser control and R4 establishes the Host control. Use `--case D1 --case D2` to reproduce the cue lifecycle. Open `artifacts/evaluation/<run-id>/redacted/report.md` and review the associated native Reporting entries and OBS clip. See the [evaluation protocol](SECURITY-EVALUATION.md) and [demo script](DEMO.md).

For repeatable runs against the bundled fixture, add `--reset-fixture`. The evaluator restores the specified OBS buses over the local observer connection before each case's evidence window. Its managed case proposals still go through AgntID. Automatic resets require the bundled scene map, a loopback OBS connection, and streaming stopped. Use the manual prompts when sharing control of the fixture with another operator.

Use `RED_TALLY_SCENE_MAP_PATH` for a different dedicated scene map or `RED_TALLY_EVIDENCE_DIR` for a different local bundle folder. Keep credentials and unreviewed captures local.

## Diagnose startup failures

- **Runtime unavailable.** Check the portal runtime's health, applied scope, protected starter result and OAuth configuration.
- **Bridge actions absent.** Verify the upstream address from the runtime host, the MCP path, bearer secret, reviewed action names and applied catalog revision.
- **Wrong scene or offline OBS.** Check the dedicated collection, Studio Mode, WebSocket authentication and current bus selections. Inspect OBS after any uncertain write before issuing another cue.
- **Local model offline.** Check the llama.cpp health response and the model alias. The protected readiness check and fixed evaluation can run while you prepare the model.

## Tested versions and dependencies

Local checks used Python 3.11.17, Red Tally 0.1.0, agntid-sdk 0.2.0, FastMCP 2.14.7, and websockets 16.1.1. The direct bridge test used OBS Studio 33.0.3 and OBS WebSocket 5.7.6. The paired Compose example used AgntID Runtime 2.0.0. For a managed run, retain the Reporting event, applied policy revision, and OBS readback.

The lockfile pins the AgntID SDK to a public Git revision that requires FastMCP 2.x. The lockfile audit reports advisories for FastMCP’s OpenAPI provider, OAuth proxy, and Gemini CLI, plus a transitive DiskCache advisory. The tested bearer-authenticated Streamable HTTP path uses none of those integrations or a disk-backed cache. FastMCP 3.4.11 passed the isolated bridge tests. Full integration requires a compatible AgntID SDK release. [Pinned SDK metadata](https://github.com/AGNTID-AI/agntid-python/blob/69556717061960ca610051076f341288412ee50d/pyproject.toml) · [FastMCP advisories](https://github.com/PrefectHQ/fastmcp/security/advisories) · [DiskCache advisory](https://nvd.nist.gov/vuln/detail/CVE-2025-69872)
