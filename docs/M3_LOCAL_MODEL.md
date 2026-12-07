# Local model evaluation

Run `python -m tools.m3_eval` from the repository root for the offline fixture evaluation. It creates a temporary data directory, seeds one explicit memory and a small scoped graph, and makes six calls to an in-process deterministic provider. The checks cover exact instruction following, a JSON answer grounded in a retrieved claim, a conflict, an unknown fact, memory recall and candidate extraction. Failure to produce the expected answer or accepted schema causes a failing exit code. The output reports request estimates, selected reference characters, full turn times and adapter times.

All six controlled cases passed during M3. The fixture measures wiring and deterministic scoring. It supplies no real token throughput. A live backend may report prompt and generation rates in its response timings. The harness prints those fields only when present and finite. Token counts from the compatible API can be zero when a backend omits usage.

## Future operator-run local test

The primary general-purpose model now targets **at least 6 billion parameters**. The reported workstation has an NVIDIA GTX 1660 with approximately 6 GB VRAM and 16 GB system RAM. Start with an approved quantized candidate and record CPU/GPU offload and actual usable context. Treat 4,096 tokens as a starting test point. The earlier 4–5B candidate is historical. Workstation measurements and the staged procedure are in the [pre-M5 acceptance plan](PRE_M5_ACCEPTANCE.md).

When the owner has a running, authorized llama.cpp or Ollama OpenAI-compatible local server, set the port and exact served model identifier in a dedicated evaluation TOML file. Use a local loopback base URL and configure both roles. Example:

```toml
[providers.local]
base_url = "http://127.0.0.1:11434/v1"
keyless = true
request_timeout = 60

[roles]
chat = [{provider = "local", model = "your-served-model", context_limit = 4096}]
extract = [{provider = "local", model = "your-served-model", context_limit = 4096}]
```

Run `python -m tools.m3_eval --local-config evaluation.toml`. This explicitly sends only the synthetic fixtures to the selected local backend. The harness rejects remote, keyed or declared-paid endpoints. Quasar applies the normal loopback proxy bypass, bounded responses and request accounting. Record backend/version, quantization, actual context window, GPU offload settings and OS memory observations alongside the JSON result. Compare repeated runs under the same configuration. Answer checks measure these fixtures only; new use cases need their own evidence and evaluation.

## Connect a local model from PowerShell

Run from the Quasar checkout with an existing Ollama service and an already installed model. Replace the sample model name with the exact identifier shown by discovery.

```powershell
python -m cassini models discover
python -m cassini models connect --model 'your-model:tag'
python -m cassini models status
python -m cassini models test 'Reply with the word ready.'
python -m cassini ask 'Hello, Quasar.'
python -m cassini models select 'another-installed-model:tag'
python -m cassini models disconnect
```

`connect` selects the only listed model when there is exactly one. Otherwise it lists the choices and you can repeat the command with `--model`. Default Ollama discovery uses `127.0.0.1:11434`. When you explicitly use a different port, supply a local HTTP address with `--url`. Use the same global `--data-dir` for all commands if you use an alternate profile directory. No provider file edits are needed.

The managed selection applies to the chat role of newly opened CLI sessions. Running requests and already open interactive sessions retain their configuration. Managed chat uses only the selected target. Other roles continue to use their configured providers, and disconnect restores the original chat routes. The manager commits changes to `usage.db` and leaves the legacy TOML intact. Status checks availability without generating a reply. Test prints a response and elapsed time and keeps only outcome metadata in model settings. The normal usage ledger still records the request.

### Register an existing GGUF file

```powershell
python -m cassini models register 'D:\Models\example.gguf' --checksum
python -m cassini models status
python -m cassini models discover llama.cpp
python -m cassini models connect llama.cpp --model 'served-model-id' --gguf 'registry-id-from-status'
python -m cassini models test 'Reply with the word ready.'
python -m cassini models disconnect
python -m cassini models remove 'registry-id-from-status'
```

`--checksum` streams the file and can take time. Registration stores the original path and reads basic GGUF metadata. Moving or replacing the file changes its diagnostic state. Removal deletes only the registration. The optional association records which file the operator expects the server to serve. The server must already be running with a compatible OpenAI-style `/v1/models` and `/v1/chat/completions` API. Quasar cannot establish that the server loaded the exact file bytes. The default llama.cpp port is 8080. Automatic launch would require separately authorized, fixed executable and argument handling and workstation isolation validation. This workflow performs no installation, download or direct GGUF execution.

### Profiles and supported residency controls

```powershell
python -m cassini models profile fast
python -m cassini models profile standard
python -m cassini models profile deep --context 4096 --max-tokens 512 --temperature 0.4
python -m cassini models loading 10
python -m cassini models warm
python -m cassini models unload
```

Fast, Standard and Deep default to context/output budgets of 2048/128, 4096/256 and 4096/512. The context budget guides Quasar request assembly. Set any server context limit separately through the approved runtime. Deep supplies a larger output budget. Loading preferences govern explicit Ollama warm requests only. Set `loading 0` for on-demand use and let the server manage residency. Warm and unload check Ollama's reported resident models before reporting success. Residency is unknown for the llama.cpp integration.

If discovery fails, check that the existing service is running and listening on the intended loopback port. If the saved model is unavailable, run discovery and select an identifier that is listed. If the runtime lists the model but the explicit prompt fails, check the runtime configuration, available memory and compatibility. Windows production worker and privacy acceptance and live 6B+ evaluation remain separate.

### Record live acceptance on the target workstation

Use an existing approved model with independently documented parameter count of at least 6B. Record the model identifier, quantization, runtime build, configured context, OS, CPU, RAM and any verified GPU/offload settings. Run the explicit prompt and save the measured latency. Then resume a disposable conversation across a Quasar restart and run the existing six-case live evaluator with a dedicated loopback evaluation configuration. Record the individual correctness checks, latency, available prompt and generation timings, and the runtime's measured memory pressure. Mark any unavailable measurements as unknown.

With the disposable profile, stop the approved runtime through its own controls, verify that Quasar reports the failure without changing the selection, and repeat the same smoke prompt once the runtime is back. A successful CLI test is evidence of a usable response from the configured endpoint. Model size and quality require the separate model identity and evaluation evidence.
