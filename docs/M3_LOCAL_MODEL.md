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
